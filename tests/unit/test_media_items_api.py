"""[REQ-029][REQ-028] GET /v1/admin/media-items: search, filters, channel rules, paging."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from anjtv import api, db
from anjtv.categories import store as categories
from anjtv.channels import store
from anjtv.channels.schema import Channel
from anjtv.plex.media_items import MediaItem, replace_all

KEY = "unit-admin-key-e41f"


def _item(key, title, show=None, year=1990, collections=(), genres=()):
    return MediaItem(
        rating_key=key,
        media_type="episode" if show else "movie",
        library="TV" if show else "Movies",
        title=title,
        show_title=show,
        season_number=1 if show else None,
        episode_number=int(key[1:]) if show else None,
        year=year,
        summary="",
        duration_ms=1,
        local_path=f"/m/{key}.mp4",
        collections=collections,
        genres=genres,
    )


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ANJTV_DB_PATH", str(tmp_path / "anjtv.db"))
    monkeypatch.setenv("ANJTV_API_KEY", KEY)
    monkeypatch.delenv("ANJTV_COMMERCIALS_DIR", raising=False)
    db.migrate()
    with db.connect() as connection:
        replace_all(
            connection,
            [
                _item("e1", "Pilot", "Star Trek", 1966, genres=("Sci-Fi",)),
                _item("e2", "Naked Time", "Star Trek", 1966, genres=("Sci-Fi",)),
                _item("m3", "Elf", year=2003, collections=("anjtv: Xmas",)),
                _item("m4", "Heat", year=1995),
            ],
        )
        categories.create(connection, "xmas")
        elf = connection.execute(
            "SELECT media_item_id FROM anjtv_media_items WHERE title = 'Elf'"
        ).fetchone()[0]
        categories.assign(connection, [elf], ["xmas"], [])
        store.replace_lineup(
            connection,
            [
                Channel(
                    3, "Trek", plex={"library": "TV"}, title_patterns=("star trek*",)
                )
            ],
        )
    app = FastAPI()
    api.install(app)
    return TestClient(app, headers={"X-API-Key": KEY})


def _titles(client, **params):
    return [
        i["title"]
        for i in client.get("/v1/admin/media-items", params=params).json()[
            "media_items"
        ]
    ]


@pytest.mark.req("REQ-029")
def test_filters(client):
    assert _titles(client, query="TREK") == ["Pilot", "Naked Time"]
    assert _titles(client, query="el") == ["Elf"]
    assert _titles(client, show="star trek", year=1966) == ["Pilot", "Naked Time"]
    assert _titles(client, collection="anjtv: xmas") == ["Elf"]
    assert _titles(client, genre="sci-fi") == ["Pilot", "Naked Time"]
    assert _titles(client, category="xmas") == ["Elf"]
    assert _titles(client, channel_number=3) == ["Pilot", "Naked Time"]


@pytest.mark.req("REQ-029", "REQ-028")
def test_items_carry_ids_metadata_and_categories(client):
    elf = client.get("/v1/admin/media-items", params={"query": "elf"}).json()[
        "media_items"
    ][0]
    assert isinstance(elf["media_item_id"], int) and elf["categories"] == ["xmas"]
    assert (
        elf["collections"] == ["anjtv: Xmas"]
        and elf["year"] == 2003
        and elf["media_type"] == "movie"
    )


@pytest.mark.req("REQ-029")
def test_paging_and_limits(client):
    first = client.get("/v1/admin/media-items", params={"page_size": 3}).json()
    second = client.get(
        "/v1/admin/media-items", params={"page_size": 3, "page": 2}
    ).json()
    assert (len(first["media_items"]), first["total"], first["has_more"]) == (
        3,
        4,
        True,
    )
    assert (len(second["media_items"]), second["has_more"]) == (1, False)
    assert (
        client.get("/v1/admin/media-items", params={"page_size": 500}).status_code
        == 400
    )
    assert (
        client.get("/v1/admin/media-items", params={"channel_number": 99}).status_code
        == 404
    )


def _cue(client, title, source):
    from anjtv.cues import store as cues

    with db.connect() as connection:
        (item_id,) = connection.execute(
            "SELECT media_item_id FROM anjtv_media_items WHERE title = ?", (title,)
        ).fetchone()
        cues.save_scan(
            connection,
            item_id,
            source,
            [300_000] if source != "none" else [],
            cues.FileStamp(1, "2026-12-14T17:00:00.000Z"),
        )


@pytest.mark.req("REQ-038")
def test_items_carry_their_cue_source(client):
    _cue(client, "Pilot", "chapters")
    _cue(client, "Elf", "none")
    items = client.get("/v1/admin/media-items").json()["media_items"]
    sources = {i["title"]: i["cue_source"] for i in items}
    assert sources == {
        "Pilot": "chapters",
        "Naked Time": "not_scanned",
        "Elf": "none",
        "Heat": "not_scanned",
    }


@pytest.mark.req("REQ-038", "REQ-039")
def test_filter_by_cue_source(client):
    _cue(client, "Pilot", "black_silence")
    _cue(client, "Elf", "none")
    assert _titles(client, cue_source="black_silence") == ["Pilot"]
    assert set(_titles(client, cue_source="none,not_scanned")) == {
        "Naked Time",
        "Elf",
        "Heat",
    }


@pytest.mark.req("REQ-038")
def test_unknown_cue_source_is_rejected(client):
    response = client.get("/v1/admin/media-items", params={"cue_source": "guess"})
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")


@pytest.mark.req("REQ-038", "REQ-039")
def test_scan_status_shown_and_filtered(client):
    """SPEC-003 revision 4: scan_status per item and its filter; old rows count as not scanned."""
    _cue(client, "Pilot", "chapters")
    _cue(client, "Elf", "none")
    with db.connect() as connection:
        connection.execute(
            "UPDATE anjtv_cue_points SET fade_times_ms = NULL WHERE media_item_id ="
            " (SELECT media_item_id FROM anjtv_media_items WHERE title = 'Elf')"
        )
    items = client.get("/v1/admin/media-items").json()["media_items"]
    status = {i["title"]: (i["scan_status"], i["cue_source"]) for i in items}
    assert status["Pilot"] == ("scanned", "chapters")
    assert status["Elf"] == ("not_scanned", "not_scanned")
    assert _titles(client, scan_status="scanned") == ["Pilot"]
    assert set(_titles(client, scan_status="not_scanned")) == {
        "Naked Time",
        "Elf",
        "Heat",
    }
    response = client.get("/v1/admin/media-items", params={"scan_status": "maybe"})
    assert response.status_code == 422
