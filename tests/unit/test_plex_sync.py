"""[REQ-005][REQ-026][REQ-025][REQ-003] anjtv-sync: path map, skips, stored items, catalogue."""

import json
import threading
from pathlib import Path

import pytest

from anjtv import db, fs42_runner
from anjtv.channels import catalog
from anjtv.cues import background
from anjtv.plex import media_items, sync
from tests.acceptance.fixtures.fake_plex import server as fake

TOKEN = "unit-sync-token-31b9"
LINEUP = """
[[channels]]
number = 2
name = "Sitcoms"
plex = {{ collection = "anjtv: Sitcoms" }}
folders = ["{media}/sitcoms"]

[[channels]]
number = 90
name = "Acceptance"
plex = {{ collection = "anjtv: Acceptance" }}

[[channels]]
number = 91
name = "Trek"
plex = {{ library = "TV Shows" }}
title_patterns = ["acceptance trek*"]
exclude_title_patterns = ["*origins*"]
"""


@pytest.fixture
def env(tmp_path, monkeypatch):
    media = tmp_path / "media"
    (media / "sitcoms").mkdir(parents=True)
    for name in ("a.mp4", "b.mp4"):
        (media / "sitcoms" / name).write_text("x")
    seed = json.loads(Path("tests/acceptance/fixtures/fake_plex/seed.json").read_text())
    shows = seed["libraries"][0]["items"]
    # the cue-point clips are generated on the backend host for acceptance runs only
    shows[:] = [s for s in shows if s["title"] != "Acceptance Cue Points"]
    for show in shows:
        if "episodes_from" in show:
            show["episodes_from"].update(
                glob=f"{media}/sitcoms/*", local_prefix=str(media)
            )
    httpd = fake.serve(seed, TOKEN)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    config = tmp_path / "config" / "anjtv.toml"
    config.parent.mkdir()
    config.write_text(LINEUP.format(media=media))
    (tmp_path / "runtime").mkdir()
    (tmp_path / "runtime" / "static.mp4").write_text("x")
    monkeypatch.chdir(tmp_path)
    for name, value in {
        "ANJTV_PLEX_URL": f"http://127.0.0.1:{httpd.server_port}",
        "ANJTV_PLEX_TOKEN": TOKEN,
        "ANJTV_MEDIA_DIRS": str(media),
        "ANJTV_PLEX_PATH_MAP": f"/data/media={media}",
        "ANJTV_DB_PATH": str(tmp_path / "anjtv.db"),
    }.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv("ANJTV_COMMERCIALS_DIR", raising=False)
    monkeypatch.setattr(
        fs42_runner, "build_stations", lambda numbers, days, reset=True: {}
    )
    monkeypatch.setattr(background, "start_cue_scan", lambda trigger: None)
    yield tmp_path
    httpd.shutdown()


def run(capsys, *args):
    code = sync.main(["--no-env-file", "--json", *args])
    out = capsys.readouterr()
    return code, (json.loads(out.out) if code == 0 else None), out.err


def channel(summary, number):
    return next(c for c in summary["channels"] if c["channel_number"] == number)


@pytest.mark.req("REQ-005")
def test_path_map_uses_longest_prefix():
    mapping = sync.path_map("/data=/a;/data/tv=/b;bad;")
    assert sync.local_path("/data/tv/x.mkv", mapping) == "/b/x.mkv"
    assert sync.local_path("/data/movies/y.mkv", mapping) == "/a/movies/y.mkv"
    assert sync.local_path("/other/z.mkv", mapping) == "/other/z.mkv"


@pytest.mark.req("REQ-005", "REQ-025")
def test_sync_catalogues_matching_items_with_metadata_and_nfo(env, capsys):
    code, summary, _ = run(capsys)
    assert code == 0
    acceptance = channel(summary, 90)
    assert acceptance["items_added"] == 2 and acceptance["is_on_air"]
    assert {i["show_title"] for i in acceptance["items"]} == {"Acceptance Sitcom"}
    content = env / "catalog" / "ch090" / "content"
    nfo = content / "Acceptance Sitcom - S01E01 - Acceptance Sitcom 1 [1001].nfo"
    assert (content / nfo.name.replace(".nfo", ".mp4")).is_symlink()
    assert "<showtitle>Acceptance Sitcom</showtitle>" in nfo.read_text()
    with db.connect() as connection:
        assert len(media_items.load_all(connection)) == 6


@pytest.mark.req("REQ-005")
def test_title_patterns_include_and_exclude(env, capsys):
    _, summary, _ = run(capsys)
    assert {i["show_title"] for i in channel(summary, 91)["items"]} == {
        "Acceptance Trek: Voyages"
    }


@pytest.mark.req("REQ-005")
def test_folder_files_and_plex_items_share_one_catalogue(env, capsys):
    _, summary, _ = run(capsys)
    sitcoms = channel(summary, 2)
    assert (
        len(sitcoms["items"]) == 6
    )  # every fake Plex episode lives under the channel's folder
    assert (
        sitcoms["file_count"] == 6
    )  # the two folder files are linked once, as Plex items


@pytest.mark.req("REQ-005")
def test_unreadable_items_are_skipped_and_reported(env, capsys, caplog):
    _, summary, _ = run(capsys)
    err = caplog.text
    (skipped,) = summary["skipped"]
    assert (skipped["title"], skipped["reason"], skipped["channel_numbers"]) == (
        "Acceptance Unmounted Pilot",
        "unreadable",
        [90],
    )
    assert "Acceptance Unmounted Pilot" in err


@pytest.mark.req("REQ-005")
def test_excluded_and_removed_items_are_dropped(env, capsys):
    _, first, _ = run(capsys)
    title = channel(first, 90)["items"][0]["title"]
    _, second, _ = run(capsys, "--exclude-title", title)
    assert title not in [i["title"] for i in channel(second, 90)["items"]]
    assert channel(second, 90)["items_removed"] == 1


@pytest.mark.req("REQ-026")
def test_paths_outside_media_dirs_are_skipped(env, capsys, monkeypatch):
    monkeypatch.setenv("ANJTV_PLEX_PATH_MAP", "/=/outside/")
    _, summary, _ = run(capsys)
    assert summary["skipped"] and {s["reason"] for s in summary["skipped"]} == {
        "outside_media_dirs"
    }
    with db.connect() as connection:
        assert media_items.load_all(connection) == []


@pytest.mark.req("REQ-026")
def test_missing_media_dir_is_logged_and_channels_go_off_air(
    env, capsys, caplog, monkeypatch
):
    monkeypatch.setenv("ANJTV_MEDIA_DIRS", "/nonexistent-unit")
    _, summary, _ = run(capsys)
    err = caplog.text
    assert "/nonexistent-unit" in err
    assert summary["settings"]["media_dirs"] == ["/nonexistent-unit"]
    assert not any(c["is_on_air"] for c in summary["channels"])


@pytest.mark.req("REQ-003")
@pytest.mark.parametrize("missing", ["ANJTV_PLEX_URL", "ANJTV_PLEX_TOKEN"])
def test_missing_plex_setting_is_named(env, capsys, monkeypatch, missing):
    monkeypatch.delenv(missing)
    code, _, err = run(capsys)
    assert code != 0 and missing in err


@pytest.mark.req("REQ-003")
def test_plex_errors_never_print_secrets(env, capsys, monkeypatch):
    monkeypatch.setenv("ANJTV_PLEX_URL", "http://127.0.0.1:9")
    code, _, err = run(capsys)
    assert code != 0 and "cannot reach Plex" in err and TOKEN not in err


@pytest.mark.req("REQ-005")
def test_build_alone_keeps_plex_items_from_the_last_sync(env, capsys):
    from anjtv import build

    run(capsys)
    capsys.readouterr()
    assert build.main(["--no-env-file", "--json"]) == 0
    statuses = {s["channel_number"]: s for s in json.loads(capsys.readouterr().out)}
    assert statuses[90]["file_count"] == 2 and statuses[90]["is_on_air"]
    assert (catalog.channel_dir(env / "catalog", 90) / "content").is_dir()


@pytest.fixture
def cue_scans(env, monkeypatch):
    started: list[str] = []
    monkeypatch.setattr(background, "start_cue_scan", started.append)
    return started


@pytest.mark.req("REQ-038")
def test_sync_starts_a_background_cue_scan(cue_scans, capsys):
    assert run(capsys)[0] == 0
    assert cue_scans == ["manual"]


@pytest.mark.req("REQ-038")
def test_failed_sync_starts_no_cue_scan(cue_scans, capsys, monkeypatch):
    monkeypatch.setenv("ANJTV_PLEX_TOKEN", "wrong-token")
    assert run(capsys)[0] != 0
    assert cue_scans == []
