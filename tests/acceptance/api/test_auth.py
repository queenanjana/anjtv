"""[REQ-004][SPEC-001] API authentication: device tokens, admin key, webhook secret."""
import requests

import pytest

pytestmark = [pytest.mark.spec("SPEC-001")]

# endpoints from later phases stay pending until those phases enable them
PHASE_05 = pytest.mark.pending(reason="SPEC-001-PHASE-05")
PHASE_06 = pytest.mark.pending(reason="SPEC-001-PHASE-06")
CLIENT_ENDPOINTS = [("GET", "/v1/channels"), pytest.param("GET", "/v1/guide", marks=PHASE_05),
                    ("GET", "/v1/channels/2/now-playing"), ("GET", "/v1/media/x")]
ADMIN_ENDPOINTS = [("GET", "/v1/devices"), ("GET", "/v1/sync-runs/latest"),
                   pytest.param("GET", "/v1/admin/channels", marks=PHASE_06),
                   pytest.param("GET", "/v1/admin/media-items", marks=PHASE_06),
                   pytest.param("GET", "/v1/admin/categories", marks=PHASE_06)]


def _is_problem(response, status):
    return (response.status_code == status
            and response.headers["Content-Type"].startswith("application/problem+json"))


@pytest.mark.req("REQ-004")
@pytest.mark.parametrize("method, path", CLIENT_ENDPOINTS)
def test_req004_client_endpoints_need_device_token(base_url, method, path):
    """[REQ-004][SPEC-001] Client endpoints refuse missing or invalid device tokens."""
    for headers in ({}, {"Authorization": "Bearer not-a-real-token"}):
        response = requests.request(method, base_url + path, headers=headers, timeout=(5, 30))
        assert _is_problem(response, 401)


@pytest.mark.req("REQ-004")
@pytest.mark.parametrize("method, path", ADMIN_ENDPOINTS)
def test_req004_admin_endpoints_need_admin_key(api, anon, admin, method, path):
    """[REQ-004][SPEC-001] Admin endpoints need the admin key; a device token isn't enough."""
    assert _is_problem(anon(method, path), 401)
    assert _is_problem(api(method, path), 401)
    assert admin(method, path).status_code == 200


@pytest.mark.req("REQ-004")
def test_req004_webhook_uses_its_own_secret(base_url, webhook_secret):
    """[REQ-004][SPEC-001] Webhook needs the webhook secret in the query, not other keys."""
    payload = {"payload": '{"event": "media.play"}'}
    bad = requests.post(f"{base_url}/v1/plex/webhooks?key=wrong", data=payload, timeout=(5, 30))
    assert bad.status_code == 401
    good = requests.post(f"{base_url}/v1/plex/webhooks?key={webhook_secret}", data=payload, timeout=(5, 30))
    assert good.status_code == 204


@pytest.mark.req("REQ-004")
def test_req004_tokens_stored_hashed(cli):
    """[REQ-004][SPEC-001] The database holds token hashes, never the test device's token."""
    import os
    token = os.environ["ACCEPTANCE_DEVICE_TOKEN"]
    db = cli("sh", "-c", '. /etc/anjtv/anjtv.env && printf %s "${ANJTV_DB_PATH:-/var/lib/anjtv/anjtv.db}"').stdout
    dump = cli("sqlite3", db, ".dump anjtv_devices").stdout
    assert "anjtv_devices" in dump and token not in dump
