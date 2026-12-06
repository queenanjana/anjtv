"""[REQ-028][SPEC-001] Content categories."""
import uuid

import pytest

pytestmark = [pytest.mark.spec("SPEC-001")]



@pytest.fixture
def category(admin):
    name = f"acceptance-{uuid.uuid4().hex[:6]}"
    assert admin("POST", "/v1/admin/categories", json={"category_name": name}).status_code == 201
    yield name
    admin("DELETE", f"/v1/admin/categories/{name}")


def _items(admin, **params):
    return admin("GET", "/v1/admin/media-items", params=params).json()["media_items"]


@pytest.mark.req("REQ-028")
def test_req028_bulk_assign_and_remove(admin, category):
    """[REQ-028][SPEC-001] Assign several items to a category at once, then remove them."""
    ids = [i["media_item_id"] for i in _items(admin)[:3]]
    body = {"media_item_ids": ids, "add": [category], "remove": []}
    assert admin("POST", "/v1/admin/category-assignments", json=body).status_code == 200
    assert {i["media_item_id"] for i in _items(admin, category=category)} == set(ids)
    body = {"media_item_ids": ids, "add": [], "remove": [category]}
    admin("POST", "/v1/admin/category-assignments", json=body)
    assert _items(admin, category=category) == []


@pytest.mark.req("REQ-028")
def test_req028_channel_selects_and_excludes_by_category(admin, api, category):
    """[REQ-028][SPEC-001] A channel picks up category items and drops excluded ones."""
    item = _items(admin)[0]
    admin("POST", "/v1/admin/category-assignments",
          json={"media_item_ids": [item["media_item_id"]], "add": [category], "remove": []})
    admin("POST", "/v1/admin/channels", json={"channel_number": 96, "name": "Acceptance Category",
                                              "categories": [category], "commercials": False})
    try:
        admin("POST", "/v1/admin/rebuilds", json={"wait": True})
        playing = api("GET", "/v1/channels/96/now-playing").json()
        titles = {s["program_title"] for s in [playing["segment"], *playing["upcoming"]]}
        # the category's item is the channel's only content; FS42 titles episodes by show or episode
        assert titles & {item["title"], item["show_title"]}
        admin("PATCH", "/v1/admin/channels/96", json={"exclude_categories": [category]})
        admin("POST", "/v1/admin/rebuilds", json={"wait": True})
        channels = {c["channel_number"]: c for c in api("GET", "/v1/channels").json()["channels"]}
        assert channels[96]["is_on_air"] is False
    finally:
        admin("DELETE", "/v1/admin/channels/96")


@pytest.mark.req("REQ-028")
def test_req028_delete_reports_channels_using_it(admin, category):
    """[REQ-028][SPEC-001] Deleting a category reports channels that used it."""
    admin("POST", "/v1/admin/channels", json={"channel_number": 97, "name": "Acceptance Uses Category",
                                              "categories": [category], "commercials": False})
    try:
        response = admin("DELETE", f"/v1/admin/categories/{category}")
        assert response.status_code == 200
        assert 97 in response.json()["affected_channel_numbers"]
    finally:
        admin("DELETE", "/v1/admin/channels/97")
