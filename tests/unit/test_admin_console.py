"""[REQ-029] Admin console: login with the admin key, 12-hour session, device tokens refused."""

import pytest
from fastapi import APIRouter, Depends, FastAPI
from fastapi.testclient import TestClient

from anjtv import api, db
from anjtv.admin import session
from anjtv.api import auth

KEY = "admin-key-for-tests"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ANJTV_DB_PATH", str(tmp_path / "anjtv.db"))
    monkeypatch.setenv("ANJTV_API_KEY", KEY)
    db.migrate()
    probe = APIRouter()

    @probe.get("/v1/admin-probe", dependencies=[Depends(auth.require_admin_key)])
    def admin_probe():
        return {}

    monkeypatch.setattr(api, "ROUTERS", api.ROUTERS + [probe])
    from fs42.fs42_server import auth as fs42_auth

    fs42_auth._login_failures.clear()
    app = FastAPI()
    api.install(app)
    return TestClient(app, follow_redirects=False)


@pytest.mark.req("REQ-029")
def test_console_redirects_to_login_without_session(client):
    response = client.get("/admin/devices")
    assert (
        response.status_code == 302
        and response.headers["location"] == "/admin/login?next=%2Fadmin%2Fdevices"
    )
    assert "Admin key" in client.get("/admin/login").text


@pytest.mark.req("REQ-029")
def test_device_token_does_not_open_console(client):
    response = client.get(
        "/admin/channels", headers={"Authorization": "Bearer some-device-token"}
    )
    assert response.status_code == 302


@pytest.mark.req("REQ-029")
def test_login_sets_strict_httponly_12_hour_cookie(client):
    assert client.post("/admin/session", json={"admin_key": "wrong"}).status_code == 401
    response = client.post(
        "/admin/session",
        json={"admin_key": KEY},
        headers={"X-Forwarded-Proto": "https"},
    )
    cookie = response.headers["set-cookie"]
    assert response.status_code == 204
    for flag in ("HttpOnly", "SameSite=strict", "Secure", "Max-Age=43200", "Path=/"):
        assert flag.lower() in cookie.lower()
    client.cookies.clear()
    client.post(
        "/admin/session", json={"admin_key": KEY}
    )  # plain HTTP: the test client drops Secure cookies
    assert client.get("/admin/channels").status_code == 200
    assert (
        client.get("/v1/admin-probe").status_code == 200
    )  # the console's API calls use the cookie


@pytest.mark.req("REQ-029")
def test_cookie_not_secure_over_plain_http(client):
    response = client.post("/admin/session", json={"admin_key": KEY})
    assert "secure" not in response.headers["set-cookie"].lower()


@pytest.mark.req("REQ-029")
def test_logout_ends_session(client):
    client.post("/admin/session", json={"admin_key": KEY})
    client.delete("/admin/session")
    assert client.get("/admin/channels").status_code == 302


@pytest.mark.req("REQ-029")
def test_failed_logins_are_limited(client):
    for _ in range(10):
        client.post("/admin/session", json={"admin_key": "wrong"})
    assert client.post("/admin/session", json={"admin_key": KEY}).status_code == 429


@pytest.mark.req("REQ-029")
def test_sessions_expire_and_cannot_be_forged(monkeypatch):
    monkeypatch.setenv("ANJTV_API_KEY", KEY)
    cookie = session.new_session(now=1000)
    assert session.is_valid(cookie, now=1000 + 12 * 3600 - 1)
    assert not session.is_valid(cookie, now=1000 + 12 * 3600)
    expires, _, signature = cookie.partition(".")
    assert not session.is_valid(f"{int(expires) + 3600}.{signature}", now=1000)
    monkeypatch.setenv("ANJTV_API_KEY", "a-new-key")
    assert not session.is_valid(cookie, now=1000)


@pytest.mark.req("REQ-029")
def test_only_known_static_files_served(client):
    assert client.get("/admin/static/admin.js").status_code == 200
    assert client.get("/admin/static/console.html").status_code == 404


@pytest.mark.req("REQ-021")
@pytest.mark.req("REQ-022")
def test_devices_page_served_to_a_session(client):
    client.post("/admin/session", json={"admin_key": KEY})
    assert client.get("/admin/devices").status_code == 200
    script = client.get("/admin/static/admin.js").text
    assert (
        "pages.devices" in script
        and "/v1/device-pairings" in script
        and "/v1/devices" in script
    )


@pytest.mark.req("REQ-032")
def test_sync_page_offers_refresh_breaks(client):
    client.post("/admin/session", json={"admin_key": KEY})
    assert client.get("/admin/sync").status_code == 200
    script = client.get("/admin/static/sync.js").text
    assert '"Refresh breaks"' in script and '{ mode: "breaks" }' in script


@pytest.mark.req("REQ-022", "REQ-021")
def test_devices_page_shows_users_search_and_pages(client):
    client.post("/admin/session", json={"admin_key": KEY})
    script = client.get("/admin/static/admin.js").text
    assert '"Search by user"' in script and '"User"' in script
    assert '"Previous"' in script and '"Next"' in script and "page_size" in script
    assert "user_id" in script  # the approval form's user picker


@pytest.mark.req("REQ-035", "REQ-036")
def test_users_page_and_menu_link(client):
    client.post("/admin/session", json={"admin_key": KEY})
    page = client.get("/admin/users")
    assert page.status_code == 200 and 'href="/admin/users"' in page.text
    assert "/admin/static/users.js" in page.text
    script = client.get("/admin/static/users.js").text
    assert "pages.users" in script and '"Add user"' in script
    assert '"Asked for on a TV"' in client.get("/admin/static/invites.js").text


@pytest.mark.req("REQ-039", "REQ-038")
def test_content_page_shows_and_filters_cue_sources(client):
    client.post("/admin/session", json={"admin_key": KEY})
    script = client.get("/admin/static/content.js").text
    assert '"Cue points"' in script and "cue_source" in script
    assert '"None or not scanned (breaks at end)"' in script
    assert '"none,not_scanned"' in script
    for label in ('"Chapters"', '"Black + silence"', '"Manual"', '"Not scanned"'):
        assert label in script


@pytest.mark.req("REQ-038")
def test_sync_page_sets_the_cue_scan_budget(client):
    client.post("/admin/session", json={"admin_key": KEY})
    script = client.get("/admin/static/sync.js").text
    assert '"Cue-point scan"' in script and '"Nightly budget (minutes)"' in script
    assert '"Save budget"' in script and "/v1/admin/cue-scan-settings" in script
    assert '"Not scanned"' in script


@pytest.mark.req("REQ-031")
def test_sync_page_moves_breaks_to_cue_points(client):
    client.post("/admin/session", json={"admin_key": KEY})
    script = client.get("/admin/static/sync.js").text
    assert '"Move breaks to cue points"' in script and '{ mode: "cues" }' in script


@pytest.mark.req("REQ-039")
def test_cue_points_page_edits_and_rescans(client):
    client.post("/admin/session", json={"admin_key": KEY})
    assert "/admin/static/cue-points.js" in client.get("/admin/cue-points").text
    script = client.get("/admin/static/cue-points.js").text
    for text in (
        '"Cue points"',
        '"Save as override"',
        '"Remove override and rescan"',
        '"Admin override"',
        '"File changed since override"',
        "/cue-points",
        "/cue-scans",
        "H:MM:SS.mmm",
    ):
        assert text in script
    assert (
        "/admin/cue-points?media_item_id="
        in client.get("/admin/static/content.js").text
    )


@pytest.mark.req("REQ-039", "REQ-038")
def test_content_page_shows_and_filters_scan_status(client):
    """SPEC-003 revision 4: Scanned / Unscanned badge and the Scan filter."""
    client.post("/admin/session", json={"admin_key": KEY})
    script = client.get("/admin/static/content.js").text
    assert "scan_status" in script and '"Scan"' in script
    for label in ('"All"', '"Scanned"', '"Unscanned"', '"not_scanned"'):
        assert label in script


@pytest.mark.req("REQ-039")
def test_cue_points_page_lists_fades_and_chapters_or_not_scanned(client):
    """SPEC-003 revision 4: found fades and chapters, or Not scanned with Scan now."""
    client.post("/admin/session", json={"admin_key": KEY})
    script = client.get("/admin/static/cue-points.js").text
    for text in (
        '"Fades"',
        '"Chapters"',
        "fade_times_ms",
        "chapter_times_ms",
        '"Not scanned"',
        '"Scan now"',
    ):
        assert text in script
