"""[REQ-013] Guide data: programs per channel for a window, breaks folded in."""

import datetime as dt
import json
from types import SimpleNamespace as NS
from typing import Any

import pytest

from anjtv.channels import guide

T0 = dt.datetime(2026, 12, 6, 20, 0)


def _block(start, title, path, minutes=30):
    plan = [
        NS(path=path, duration=600, skip=0, content_type="feature"),
        NS(path="/c/ad.mp4", duration=120, skip=0, content_type="commercial"),
        NS(path=path, duration=minutes * 60 - 720, skip=600, content_type="feature"),
    ]
    return NS(
        start_time=start,
        end_time=start + dt.timedelta(minutes=minutes),
        title=title,
        plan=plan,
        content=NS(path=path),
    )


def _no_plex(path):
    return None


@pytest.mark.req("REQ-013")
def test_one_entry_per_block_with_breaks_folded_in():
    blocks = [
        _block(T0, "Ep A", "/m/Show S01E02.mkv"),
        _block(T0 + dt.timedelta(minutes=30), "Ep B", "/m/b.mkv"),
    ]
    programs = guide.programs(blocks, _no_plex)
    assert [p["title"] for p in programs] == ["Ep A", "Ep B"]
    assert programs[0]["end_time"] == programs[1]["start_time"]
    assert set(guide.FIELDS) | {"start_time", "end_time"} == set(programs[0])
    assert (programs[0]["season_number"], programs[0]["episode_number"]) == (1, 2)
    assert programs[1]["season_number"] is None and programs[0]["start_time"].endswith(
        "Z"
    )


@pytest.mark.req("REQ-013")
def test_a_program_continued_over_adjacent_blocks_is_joined():
    blocks = [
        _block(T0, "Movie", "/m/movie.mkv"),
        _block(T0 + dt.timedelta(minutes=30), "Movie", "/m/movie.mkv"),
        _block(T0 + dt.timedelta(minutes=60), "Other", "/m/other.mkv"),
    ]
    programs = guide.programs(blocks, _no_plex)
    assert len(programs) == 2
    assert programs[0]["end_time"] == guide._stamp(T0 + dt.timedelta(minutes=60))


@pytest.mark.req("REQ-013")
def test_plex_metadata_wins_over_the_file_name():
    meta = {
        "title": "Pilot",
        "show_title": "Show",
        "season_number": 1,
        "episode_number": 1,
        "year": 1990,
        "summary": "It begins.",
    }
    programs = guide.programs(
        [_block(T0, "Show S09E09", "/m/x.mkv")], lambda path: meta
    )
    assert programs[0]["title"] == "Pilot" and programs[0]["year"] == 1990


@pytest.mark.req("REQ-013")
def test_media_item_lookup_matches_the_real_path(tmp_path, monkeypatch):
    from anjtv import db

    monkeypatch.setenv("ANJTV_DB_PATH", str(tmp_path / "anjtv.db"))
    db.migrate()
    real = tmp_path / "ep.mkv"
    real.write_bytes(b"")
    link = tmp_path / "link.mkv"
    link.symlink_to(real)
    with db.connect() as connection:
        connection.execute(
            "INSERT INTO anjtv_media_items (plex_rating_key, title, show_title, season_number, "
            "episode_number, year, summary, duration_ms, local_path, updated_at) "
            "VALUES ('1', 'Pilot', 'Show', 1, 1, 1990, 'S', 1, ?, 'x')",
            (str(real),),
        )
        lookup = guide.media_item_lookup(connection)
        item = lookup(str(link))
        assert item is not None and item["show_title"] == "Show"
        assert lookup(str(tmp_path / "none.mkv")) is None


@pytest.fixture
def client(tmp_path, monkeypatch):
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
        json.dumps(
            [
                {"channel_number": 3, "name": "Star Trek", "is_on_air": False},
                {"channel_number": 2, "name": "Sitcom Gold", "is_on_air": True},
                {
                    "channel_number": 5,
                    "name": "Hidden",
                    "is_on_air": False,
                    "hidden": True,
                },
            ]
        )
    )
    stations = {2: {"network_name": "anjtv_ch002"}}
    fake = type(
        "FakeStations", (), {"station_by_channel": lambda self, n: stations.get(n)}
    )
    monkeypatch.setattr(fs42.station_manager, "StationManager", fake)
    seen: dict[str, Any] = {}

    def load(name, start, end):
        seen.update(name=name, start=start, end=end)
        return [_block(T0, "Ep A", "/m/a.mkv")]

    monkeypatch.setattr(guide, "load_blocks", load)
    app = FastAPI()
    api.install(app)
    test_client = TestClient(app, headers={"Authorization": "Bearer t"})
    test_client.seen = seen  # type: ignore[attr-defined]  # read by the tests
    return test_client


@pytest.mark.req("REQ-013")
def test_api_lists_visible_channels_with_programs(client):
    body = client.get(
        "/v1/guide", params={"start_time": "2026-12-06T20:00:00.000Z", "hours": 2}
    ).json()
    assert [c["channel_number"] for c in body["channels"]] == [2, 3]
    assert (
        body["channels"][0]["programs"][0]["title"] == "Ep A"
        and body["channels"][1]["programs"] == []
    )
    assert (body["start_time"], body["end_time"]) == (
        "2026-12-06T20:00:00.000Z",
        "2026-12-06T22:00:00.000Z",
    )
    assert client.seen["end"] - client.seen["start"] == dt.timedelta(hours=2)


@pytest.mark.req("REQ-013")
def test_api_defaults_to_now_for_three_hours(client):
    body = client.get("/v1/guide").json()
    start = dt.datetime.fromisoformat(body["start_time"])
    assert abs(dt.datetime.now(dt.UTC) - start) < dt.timedelta(minutes=1)
    assert dt.datetime.fromisoformat(body["end_time"]) - start == dt.timedelta(hours=3)


@pytest.mark.req("REQ-013")
@pytest.mark.parametrize(
    "params",
    [
        {"hours": 0},
        {"hours": 25},
        {"hours": "x"},
        {"start_time": "2026-12-05T10:00:00"},
        {"start_time": "soon"},
    ],
)
def test_api_bad_params_are_400_problem(client, params):
    response = client.get("/v1/guide", params=params)
    assert response.status_code == 400
    assert response.headers["content-type"].startswith("application/problem+json")


@pytest.mark.req("REQ-013")
def test_api_needs_device_token(client):
    assert client.get("/v1/guide", headers={"Authorization": ""}).status_code == 401
