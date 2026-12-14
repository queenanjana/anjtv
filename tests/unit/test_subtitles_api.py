"""[REQ-041][SPEC-006] Serving Plex subtitles to devices, and listing them in now-playing."""

import datetime as dt
from types import SimpleNamespace as NS

import pytest
import requests
from fastapi import FastAPI
from fastapi.testclient import TestClient

from anjtv import api, db
from anjtv.access.tokens import hash_token
from anjtv.api import subtitles as subtitles_api
from anjtv.channels import now_playing
from anjtv.plex import media_items, subtitles
from anjtv.plex.client import PlexClient, PlexError
from anjtv.plex.subtitles import SubtitleStream

pytestmark = [pytest.mark.req("REQ-041"), pytest.mark.spec("SPEC-006")]

SRT = b"1\n00:00:01,000 --> 00:00:02,000\nHello\n\n"


class FakePlex:
    def __init__(self, error=None):
        self.error, self.asked = error, []

    def stream(self, stream_id):
        self.asked.append(stream_id)
        if self.error:
            raise self.error
        return SRT


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ANJTV_DB_PATH", str(tmp_path / "anjtv.db"))
    db.migrate()
    with db.connect() as connection:
        connection.execute(
            "INSERT INTO anjtv_devices (device_id, name, token_hash, created_at) "
            "VALUES ('d', 'TV', ?, '2026-12-14T00:00:00.000Z')",
            (hash_token("t"),),
        )
        item = media_items.MediaItem(
            rating_key="10",
            media_type="episode",
            library="TV",
            title="Pilot",
            show_title="Show",
            season_number=1,
            episode_number=1,
            year=None,
            summary="",
            duration_ms=1000,
            local_path=str(tmp_path / "pilot.mp4"),
        )
        media_items.replace_all(connection, [item])
        subtitles.replace_all(connection, {"10": (SubtitleStream("55", "srt"),)})
        (subtitle_id,) = connection.execute(
            "SELECT subtitle_id FROM anjtv_subtitle_streams"
        ).fetchone()
    plex = FakePlex()
    monkeypatch.setattr(subtitles_api, "plex_client", lambda: plex)
    app = FastAPI()
    api.install(app)
    return TestClient(app, headers={"Authorization": "Bearer t"}), subtitle_id, plex


def _is_problem(response, status):
    return response.status_code == status and response.headers[
        "content-type"
    ].startswith("application/problem+json")


def test_serves_the_plex_subtitle(setup):
    client, subtitle_id, plex = setup
    response = client.get(f"/v1/subtitles/{subtitle_id}")
    assert response.status_code == 200 and response.content == SRT
    assert response.headers["content-type"].startswith("application/x-subrip")
    assert response.headers["cache-control"] == "private, max-age=3600"
    assert plex.asked == ["55"]


@pytest.mark.parametrize(
    "bad", ["999999", "0", "abc", "-1", "1e3", "..%2Fetc%2Fpasswd"]
)
def test_unknown_id_is_404_problem(setup, bad):
    client, _, plex = setup
    assert _is_problem(client.get(f"/v1/subtitles/{bad}"), 404)
    assert plex.asked == []


def test_needs_a_device_token(setup):
    client, subtitle_id, _ = setup
    for headers in ({"Authorization": ""}, {"Authorization": "Bearer wrong"}):
        assert _is_problem(
            client.get(f"/v1/subtitles/{subtitle_id}", headers=headers), 401
        )


def test_plex_unreachable_is_502_problem(setup, monkeypatch):
    client, subtitle_id, _ = setup
    monkeypatch.setattr(
        subtitles_api, "plex_client", lambda: FakePlex(PlexError("cannot reach Plex"))
    )
    assert _is_problem(client.get(f"/v1/subtitles/{subtitle_id}"), 502)


def test_plex_not_configured_is_502_problem(setup, monkeypatch):
    client, subtitle_id, _ = setup
    monkeypatch.setattr(subtitles_api, "plex_client", lambda: None)
    assert _is_problem(client.get(f"/v1/subtitles/{subtitle_id}"), 502)


def test_client_fetch_uses_timeouts_and_token_header(monkeypatch):
    seen: dict[str, object] = {}

    def get(url, **kwargs):
        seen.update(url=url, **kwargs)
        return NS(status_code=200, content=SRT)

    session = requests.Session()
    monkeypatch.setattr(session, "get", get)
    client = PlexClient("http://plex:32400/", "secret", session=session)
    assert client.stream("55") == SRT
    assert seen["url"] == "http://plex:32400/library/streams/55"
    assert seen["timeout"] == (5, 30)
    assert session.headers["X-Plex-Token"] == "secret"
    assert "secret" not in str(seen["url"])


def test_client_fetch_errors_are_plex_errors(monkeypatch):
    def get(url, **kwargs):
        raise requests.ConnectionError("down")

    session = requests.Session()
    monkeypatch.setattr(session, "get", get)
    with pytest.raises(PlexError):
        PlexClient("http://plex", "t", session=session).stream("1")


def test_now_playing_lists_each_segments_subtitles():
    t0 = dt.datetime(2026, 12, 14, 20, 0)
    plan = [
        NS(path="/m/ep.mp4", duration=600, skip=0, content_type="feature"),
        NS(path="/c/ad.mp4", duration=120, skip=0, content_type="commercial"),
    ]
    blocks = [
        NS(
            start_time=t0,
            end_time=t0 + dt.timedelta(minutes=30),
            title="Show",
            plan=plan,
        )
    ]
    listed = [{"language": "en", "format": "srt", "url": "/v1/subtitles/1"}]
    result = now_playing.now_playing(
        blocks, t0, lambda path: listed if path == "/m/ep.mp4" else []
    )
    assert result is not None
    assert result["segment"]["subtitles"] == listed
    assert result["upcoming"][0]["subtitles"] == []  # the commercial has none
