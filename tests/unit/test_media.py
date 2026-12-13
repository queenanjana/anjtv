"""[REQ-015] Media streaming: catalogued files only, with HTTP range support."""

import os

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from anjtv import api, db, media_library
from anjtv.access.tokens import hash_token
from anjtv.media_ids import media_id

CONTENT = bytes(range(256)) * 16  # 4 KiB


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ANJTV_DB_PATH", str(tmp_path / "anjtv.db"))
    db.migrate()
    with db.connect() as connection:
        connection.execute(
            "INSERT INTO anjtv_devices (device_id, name, token_hash, created_at) "
            "VALUES ('d', 'TV', ?, '2026-12-06T00:00:00.000Z')",
            (hash_token("t"),),
        )
    media = tmp_path / "media"
    media.mkdir()
    (media / "ep1.mp4").write_bytes(CONTENT)
    (media / "not-catalogued.mp4").write_bytes(b"secret")
    content = tmp_path / "catalog" / "ch002" / "content"
    content.mkdir(parents=True)
    (content / "ep1.mp4").symlink_to(media / "ep1.mp4")
    monkeypatch.setattr(media_library, "library", media_library.MediaLibrary())
    app = FastAPI()
    api.install(app)
    return TestClient(app, headers={"Authorization": "Bearer t"}), tmp_path


@pytest.mark.req("REQ-015")
def test_catalogued_file_streams_with_ranges(setup):
    client, _root = setup
    url = f"/v1/media/{media_id('catalog/ch002/content/ep1.mp4')}"
    head = client.head(url)
    assert head.status_code == 200 and head.headers["accept-ranges"] == "bytes"
    part = client.get(url, headers={"Range": "bytes=0-1023"})
    assert part.status_code == 206 and part.content == CONTENT[:1024]
    assert client.get(url).content == CONTENT


@pytest.mark.req("REQ-015")
def test_link_target_id_also_served(setup):
    client, root = setup
    target = os.path.realpath(root / "media" / "ep1.mp4")
    assert client.get(f"/v1/media/{media_id(target)}").content == CONTENT


@pytest.mark.req("REQ-015")
@pytest.mark.parametrize(
    "bad", ["does-not-exist", "..%2F..%2Fetc%2Fpasswd", "%2Fetc%2Fpasswd", "0" * 24]
)
def test_unknown_or_traversal_is_404(setup, bad):
    client, _ = setup
    response = client.get(f"/v1/media/{bad}")
    assert response.status_code == 404 and b"root:" not in response.content


@pytest.mark.req("REQ-015")
def test_uncatalogued_file_never_served(setup):
    client, root = setup
    response = client.get(
        f"/v1/media/{media_id(str(root / 'media' / 'not-catalogued.mp4'))}"
    )
    assert response.status_code == 404


@pytest.mark.req("REQ-015")
def test_off_air_and_slot_filler_videos_served(setup):
    client, root = setup
    (root / "runtime").mkdir()
    names = (
        "off_air_pattern.mp4",
        "commercial_placeholder_long.mp4",
        "commercial_placeholder.mp4",
        "static_long.mp4",
        "static.mp4",
    )
    for name in names:
        (root / "runtime" / name).write_bytes(b"video")
    for name in names:
        assert (
            client.get(f"/v1/media/{media_id('runtime/' + name)}").status_code == 200
        ), name


@pytest.mark.req("REQ-015")
def test_rescan_is_throttled(tmp_path):
    library = media_library.MediaLibrary(tmp_path / "catalog", ())
    (tmp_path / "catalog").mkdir()
    assert library.path_for("a" * 24, now=0) is None
    new = tmp_path / "catalog" / "new.mp4"
    new.write_bytes(b"x")
    assert library.path_for(media_id(str(new)), now=1) is None
    assert library.path_for(media_id(str(new)), now=10) == str(new)


@pytest.mark.req("REQ-015")
def test_needs_device_token(setup):
    client, _ = setup
    assert (
        client.get(f"/v1/media/{'a' * 24}", headers={"Authorization": ""}).status_code
        == 401
    )


@pytest.mark.req("REQ-015")
def test_catalogue_entries_found_through_a_symlinked_catalog(tmp_path):
    """In a release, catalog/ links into the state folder; schedules use the resolved path."""
    state = tmp_path / "state" / "catalog" / "ch002" / "content"
    state.mkdir(parents=True)
    (state / "show.mp4").write_bytes(b"x")
    release = tmp_path / "release"
    release.mkdir()
    (release / "catalog").symlink_to(tmp_path / "state" / "catalog")
    library = media_library.MediaLibrary(release / "catalog", ())
    resolved = (
        tmp_path / "state" / "catalog" / "ch002" / "content" / "show.mp4"
    ).resolve()
    assert library.path_for(media_id(str(resolved)), now=0) == str(resolved)
    assert library.path_for(
        media_id(str(release / "catalog" / "ch002" / "content" / "show.mp4")), now=0
    )


@pytest.mark.req("REQ-011")
@pytest.mark.req("REQ-015")
def test_replaced_static_filler_link_still_served(tmp_path, monkeypatch):
    # Breaks scheduled before the placeholder card name the old filler link, which
    # anjtv-build has since replaced: they must keep playing, not show No Signal.
    monkeypatch.chdir(tmp_path)
    (tmp_path / "runtime").mkdir()
    (tmp_path / "runtime" / "static.mp4").write_bytes(b"static")
    filler = tmp_path / "catalog" / "ch002" / "filler"
    filler.mkdir(parents=True)
    old = filler / "static.mp4"  # gone: ensure_filler now links the placeholder instead
    library = media_library.MediaLibrary(tmp_path / "catalog", ())
    assert library.path_for(media_id(str(old)), now=0) == str(
        tmp_path / "runtime" / "static.mp4"
    )
    assert library.path_for(media_id(str(filler / "other.mp4")), now=10) is None
