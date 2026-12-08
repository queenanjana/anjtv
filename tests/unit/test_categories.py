"""[REQ-028] Content categories: store, bulk assignment and the admin API."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from anjtv import api, db
from anjtv.categories import store
from anjtv.channels import store as channel_store
from anjtv.channels.schema import Channel
from anjtv.plex import media_items

KEY = "unit-admin-key-5a1c"


def _item(key, title):
    return media_items.MediaItem(
        rating_key=key,
        media_type="movie",
        library="Movies",
        title=title,
        show_title=None,
        season_number=None,
        episode_number=None,
        year=1994,
        summary="",
        duration_ms=1000,
        local_path=f"/m/{key}.mp4",
    )


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ANJTV_DB_PATH", str(tmp_path / "anjtv.db"))
    monkeypatch.setenv("ANJTV_API_KEY", KEY)
    monkeypatch.delenv("ANJTV_COMMERCIALS_DIR", raising=False)
    db.migrate()
    with db.connect() as connection:
        media_items.replace_all(
            connection, [_item("k1", "Elf"), _item("k2", "Jingle"), _item("k3", "Heat")]
        )
    app = FastAPI()
    api.install(app)
    return TestClient(app, headers={"X-API-Key": KEY})


def _ids():
    with db.connect() as connection:
        return [
            r[0]
            for r in connection.execute(
                "SELECT media_item_id FROM anjtv_media_items ORDER BY title"
            )
        ]


@pytest.mark.req("REQ-028")
def test_create_list_and_reject_bad_or_duplicate_names(client):
    response = client.post(
        "/v1/admin/categories", json={"category_name": "christmas-movie"}
    )
    assert (
        response.status_code == 201
        and response.headers["location"] == "/v1/admin/categories/christmas-movie"
    )
    duplicate = client.post(
        "/v1/admin/categories", json={"category_name": "christmas-movie"}
    )
    assert duplicate.status_code == 409 and duplicate.headers[
        "content-type"
    ].startswith("application/problem+json")
    bad = client.post("/v1/admin/categories", json={"category_name": "Has Spaces"})
    assert (
        bad.status_code == 422 and bad.json()["errors"][0]["field"] == "category_name"
    )
    listed = client.get("/v1/admin/categories").json()["categories"]
    assert [(c["category_name"], c["media_item_count"]) for c in listed] == [
        ("christmas-movie", 0)
    ]


@pytest.mark.req("REQ-028")
def test_bulk_assign_and_remove_is_stored_in_anjtv_only(client):
    client.post("/v1/admin/categories", json={"category_name": "xmas"})
    elf, _heat, jingle = _ids()
    body = {"media_item_ids": [elf, jingle], "add": ["xmas"], "remove": []}
    assert (
        client.post("/v1/admin/category-assignments", json=body).json()[
            "media_item_count"
        ]
        == 2
    )
    with db.connect() as connection:
        assert store.by_rating_key(connection) == {"k1": ("xmas",), "k2": ("xmas",)}
    client.post(
        "/v1/admin/category-assignments",
        json={"media_item_ids": [elf], "add": [], "remove": ["xmas"]},
    )
    with db.connect() as connection:
        assert store.by_rating_key(connection) == {"k2": ("xmas",)}
    assert (
        client.get("/v1/admin/categories").json()["categories"][0]["media_item_count"]
        == 1
    )


@pytest.mark.req("REQ-028")
def test_assignment_refuses_unknown_items_or_categories_and_changes_nothing(client):
    client.post("/v1/admin/categories", json={"category_name": "xmas"})
    elf = _ids()[0]
    unknown_item = client.post(
        "/v1/admin/category-assignments",
        json={"media_item_ids": [elf, 999], "add": ["xmas"]},
    )
    assert (
        unknown_item.status_code == 422
        and unknown_item.json()["errors"][0]["field"] == "media_item_ids"
    )
    unknown_category = client.post(
        "/v1/admin/category-assignments",
        json={"media_item_ids": [elf], "add": ["nope"]},
    )
    assert (
        unknown_category.status_code == 422
        and "nope" in unknown_category.json()["detail"]
    )
    with db.connect() as connection:
        assert store.by_rating_key(connection) == {}


@pytest.mark.req("REQ-028")
def test_assignments_survive_an_item_dropping_out_of_a_sync(client):
    client.post("/v1/admin/categories", json={"category_name": "xmas"})
    client.post(
        "/v1/admin/category-assignments",
        json={"media_item_ids": [_ids()[0]], "add": ["xmas"]},
    )
    with db.connect() as connection:
        media_items.replace_all(connection, [_item("k2", "Jingle")])
        media_items.replace_all(connection, [_item("k1", "Elf"), _item("k2", "Jingle")])
        assert store.by_rating_key(connection) == {"k1": ("xmas",)}


@pytest.mark.req("REQ-028")
def test_delete_removes_assignments_and_reports_channels(client):
    client.post("/v1/admin/categories", json={"category_name": "xmas"})
    client.post(
        "/v1/admin/category-assignments",
        json={"media_item_ids": _ids(), "add": ["xmas"]},
    )
    with db.connect() as connection:
        channel_store.replace_lineup(
            connection,
            [
                Channel(4, "Xmas", categories=("xmas",)),
                Channel(5, "Not xmas", exclude_categories=("xmas",)),
                Channel(6, "Other"),
            ],
        )
    response = client.delete("/v1/admin/categories/xmas")
    assert response.status_code == 200 and response.json()[
        "affected_channel_numbers"
    ] == [4, 5]
    with db.connect() as connection:
        assert store.by_rating_key(connection) == {}
    assert client.delete("/v1/admin/categories/xmas").status_code == 404


@pytest.mark.req("REQ-028")
def test_category_endpoints_need_the_admin_key(client):
    for method, path in (
        ("GET", "/v1/admin/categories"),
        ("POST", "/v1/admin/category-assignments"),
    ):
        assert (
            client.request(method, path, headers={"X-API-Key": "wrong"}).status_code
            == 401
        )
