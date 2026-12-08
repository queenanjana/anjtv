"""[REQ-014] Now playing: the live segment, its offset into the file and the next 10."""

import datetime as dt
from types import SimpleNamespace as NS

import pytest

from anjtv.channels import now_playing
from anjtv.media_ids import media_id

T0 = dt.datetime(2026, 12, 6, 20, 0)


def _block(start, title, entries, minutes=30):
    plan = [NS(path=p, duration=d, skip=s, content_type=t) for p, d, s, t in entries]
    return NS(
        start_time=start,
        end_time=start + dt.timedelta(minutes=minutes),
        title=title,
        plan=plan,
    )


def _episode(start, title, path):
    # 22-minute episode split by two breaks, then filler, like FS42 plans a 30-minute slot
    return _block(
        start,
        title,
        [
            (path, 600, 0, "feature"),
            ("/c/ad1.mp4", 120, 0, "commercial"),
            (path, 720, 600, "feature"),
            ("/c/ad2.mp4", 240, 0, "commercial"),
            ("/f/bump.mp4", 120, 0, "bump"),
        ],
    )


BLOCKS = [
    _episode(T0 + dt.timedelta(minutes=30 * i), f"Show {i}", f"/m/ep{i}.mp4")
    for i in range(4)
]


@pytest.mark.req("REQ-014")
def test_current_segment_with_offset_into_the_file():
    now = T0 + dt.timedelta(minutes=13)  # 60 s into the second part of episode 0
    result = now_playing.now_playing(BLOCKS, now)
    assert result is not None
    segment = result["segment"]
    assert (
        segment["kind"] == "program"
        and segment["media_url"] == f"/v1/media/{media_id('/m/ep0.mp4')}"
    )
    assert segment["offset_ms"] == (600 + 60) * 1000
    assert segment["segment_end_time"] == now_playing._stamp(
        T0 + dt.timedelta(minutes=24)
    )
    assert segment["segment_end_time"].endswith("Z")
    assert result["program"]["title"] == "Show 0"


@pytest.mark.req("REQ-014")
def test_next_ten_segments_cross_into_later_blocks():
    result = now_playing.now_playing(BLOCKS, T0 + dt.timedelta(minutes=13))
    assert result is not None
    upcoming = result["upcoming"]
    assert len(upcoming) == 10
    assert [u["kind"] for u in upcoming[:3]] == ["commercial", "bump", "program"]
    assert upcoming[2]["program_title"] == "Show 1" and upcoming[2]["offset_ms"] == 0
    assert (
        upcoming[4]["offset_ms"] == 600_000
    )  # second part of episode 1 starts 10 min into the file
    starts = [u["segment_start_time"] for u in upcoming]
    assert (
        starts == sorted(starts)
        and upcoming[0]["segment_start_time"] == result["segment"]["segment_end_time"]
    )


@pytest.mark.req("REQ-014")
def test_commercials_and_bumps_are_kinds():
    ad = now_playing.now_playing(BLOCKS, T0 + dt.timedelta(minutes=11))
    bump = now_playing.now_playing(BLOCKS, T0 + dt.timedelta(minutes=29))
    assert ad is not None and ad["segment"]["kind"] == "commercial"
    assert bump is not None and bump["segment"]["kind"] == "bump"


@pytest.mark.req("REQ-014")
def test_plan_entries_never_run_past_their_block():
    long = [_block(T0, "Movie", [("/m/movie.mp4", 7200, 0, "feature")], minutes=90)]
    result = now_playing.now_playing(long, T0 + dt.timedelta(minutes=89))
    assert result is not None
    segment = result["segment"]
    assert segment["segment_end_time"] == now_playing._stamp(
        T0 + dt.timedelta(minutes=90)
    )


@pytest.mark.req("REQ-014")
def test_nothing_scheduled_returns_none():
    assert now_playing.now_playing(BLOCKS, T0 - dt.timedelta(minutes=1)) is None
    assert now_playing.now_playing([], T0) is None


@pytest.mark.req("REQ-015")
def test_media_ids_are_stable_and_hide_paths():
    assert (
        media_id("/m/ep0.mp4") == media_id("/m/../m/ep0.mp4")
        and len(media_id("/m/ep0.mp4")) == 24
    )
    assert "ep0" not in media_id("/m/ep0.mp4")


@pytest.fixture
def client(tmp_path, monkeypatch):
    import json

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    import fs42.station_manager
    from anjtv import api, db
    from anjtv.access.tokens import hash_token
    from anjtv.channels import status

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ANJTV_DB_PATH", str(tmp_path / "anjtv.db"))
    db.migrate()
    with db.connect() as connection:
        connection.execute(
            "INSERT INTO anjtv_devices (device_id, name, token_hash, created_at) "
            "VALUES ('d', 'TV', ?, '2026-12-06T00:00:00.000Z')",
            (hash_token("t"),),
        )
    status.status_file().write_text(
        json.dumps([{"channel_number": 2, "name": "Sitcom Gold", "is_on_air": True}])
    )
    stations = {2: {"network_name": "anjtv_ch002"}}
    fake = type(
        "FakeStations", (), {"station_by_channel": lambda self, n: stations.get(n)}
    )
    monkeypatch.setattr(fs42.station_manager, "StationManager", fake)
    monkeypatch.setattr(
        now_playing,
        "load_blocks",
        lambda name, now: [
            _episode(
                now.replace(second=0, microsecond=0) - dt.timedelta(minutes=1),
                "Show",
                "/m/ep.mp4",
            )
        ],
    )
    app = FastAPI()
    api.install(app)
    return TestClient(app, headers={"Authorization": "Bearer t"})


@pytest.mark.req("REQ-014")
def test_api_returns_now_playing(client):
    body = client.get("/v1/channels/2/now-playing").json()
    assert (
        body["channel_number"] == 2
        and body["segment"]["kind"] == "program"
        and len(body["upcoming"]) == 4
    )


@pytest.mark.req("REQ-014")
def test_unknown_channel_is_404_problem(client):
    response = client.get("/v1/channels/999/now-playing")
    assert response.status_code == 404 and response.headers["content-type"].startswith(
        "application/problem+json"
    )
