"""[REQ-002][REQ-007][REQ-026] anjtv-build: catalogues, station configs, off-air handling."""

import json

import pytest

from anjtv import build, fs42_runner
from anjtv.channels import break_refresh, catalog, move_breaks, stations
from anjtv.channels.schema import Channel, load_lineup

req = pytest.mark.req


@pytest.fixture
def media(tmp_path, monkeypatch):
    shows = tmp_path / "media" / "shows"
    (shows / "Cheers").mkdir(parents=True)
    for name in (
        "Cheers - S01E01.mp4",
        "Cheers - S01E02.MKV",
        "notes.txt",
        ".hidden.mp4",
    ):
        (shows / "Cheers" / name).write_text("x")
    (shows / "Frasier").mkdir()
    (shows / "Frasier" / "Frasier - S01E01.mp4").write_text("x")
    monkeypatch.setenv("ANJTV_MEDIA_DIRS", str(tmp_path / "media"))
    monkeypatch.setenv("ANJTV_DB_PATH", str(tmp_path / "state" / "anjtv.db"))
    monkeypatch.delenv("ANJTV_COMMERCIALS_DIR", raising=False)
    filler = tmp_path / "static.mp4"
    filler.write_text("x")
    monkeypatch.setattr(catalog, "FILLER_SOURCE", filler)
    return shows


@req("REQ-002")
def test_folder_rules_and_title_patterns_select_videos(media, tmp_path):
    channel = Channel(
        2,
        "Sitcom Gold",
        folders=(str(media),),
        title_patterns=("*cheers*",),
        exclude_title_patterns=("*E02",),
    )
    result = catalog.build_channel_catalog(
        channel, tmp_path / "cat", catalog.media_dirs(str(tmp_path / "media"))
    )
    links = sorted(p.name for p in (tmp_path / "cat" / "ch002" / "content").iterdir())
    assert (
        links == ["Cheers - S01E01.mp4"]
        and result.file_count == 1
        and not result.problems
    )


@req("REQ-026")
def test_missing_or_outside_folders_are_problems(media, tmp_path):
    channel = Channel(3, "Trek", folders=(str(tmp_path / "media" / "trek"), "/etc"))
    result = catalog.build_channel_catalog(
        channel, tmp_path / "cat", catalog.media_dirs(str(tmp_path / "media"))
    )
    assert result.file_count == 0
    assert any("missing" in p for p in result.problems) and any(
        "outside" in p for p in result.problems
    )


@req("REQ-002")
def test_duplicate_file_names_get_unique_links(tmp_path):
    for folder in ("a", "b"):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "Pilot.mp4").write_text("x")
    channel = Channel(5, "X", folders=(str(tmp_path / "a"), str(tmp_path / "b")))
    result = catalog.build_channel_catalog(channel, tmp_path / "cat", [tmp_path])
    assert (
        result.file_count == 2
        and len(list((tmp_path / "cat" / "ch005" / "content").iterdir())) == 2
    )


@req("REQ-002")
def test_station_conf_plays_content_all_day(tmp_path):
    conf = stations.station_conf(
        Channel(2, "Sitcom Gold", slot_minutes=60), tmp_path / "catalog"
    )["station_conf"]
    assert conf["channel_number"] == 2 and conf["network_name"] == "Sitcom Gold"
    assert conf["schedule_increment"] == 60 and conf["content_dir"] == str(
        tmp_path / "catalog" / "ch002"
    )
    assert (
        conf["monday"] == stations.ALL_DAY
        and len(conf["day_templates"][stations.ALL_DAY]) == 24
    )


@req("REQ-002")
def test_write_station_confs_keeps_other_files(tmp_path):
    (tmp_path / "main_config.json").write_text("{}")
    (tmp_path / "anjtv_ch009.json").write_text("{}")
    stations.write_station_confs(tmp_path, {2: {"station_conf": {}}})
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "anjtv_ch002.json",
        "main_config.json",
    ]


def _config(tmp_path, media, extra=""):
    path = tmp_path / "anjtv.toml"
    path.write_text(
        f'[[channels]]\nnumber = 2\nname = "Sitcom Gold"\nfolders = ["{media}"]\n'
        f'[[channels]]\nnumber = 4\nname = "Empty"\nplex = {{ library = "Movies" }}\n{extra}',
        encoding="utf-8",
    )
    return path


@req("REQ-007")
def test_build_with_config_writes_confs_and_status(media, tmp_path, capsys):
    out = tmp_path / "scratch" / "confs"
    code = build.main(
        [
            "--no-env-file",
            "--config",
            str(_config(tmp_path, media)),
            "--out",
            str(out),
            "--json",
        ]
    )
    assert code == 0
    statuses = {s["channel_number"]: s for s in json.loads(capsys.readouterr().out)}
    assert statuses[2]["is_on_air"] and statuses[2]["file_count"] == 3
    assert not statuses[4]["is_on_air"] and statuses[4]["off_air_reasons"]
    assert sorted(p.name for p in out.iterdir()) == [
        "anjtv_ch002.json",
        "anjtv_ch004.json",
    ]
    off_air = json.loads((out / "anjtv_ch004.json").read_text())["station_conf"]
    assert off_air["day_templates"][stations.ALL_DAY] == {} and off_air["off_air_video"]
    assert (out.parent / "channel-status.json").is_file()
    assert not (
        tmp_path / "state" / "anjtv.db"
    ).exists()  # --config leaves the database alone


@req("REQ-002")
def test_invalid_config_names_field_and_writes_nothing(media, tmp_path, capsys):
    bad = tmp_path / "bad.toml"
    bad.write_text(
        '[[channels]]\nnumber = 2\nname = "A"\ncommercials = ["nope"]\n',
        encoding="utf-8",
    )
    out = tmp_path / "scratch" / "confs"
    assert (
        build.main(["--no-env-file", "--config", str(bad), "--out", str(out)])
        == build.EXIT_INVALID
    )
    assert "commercials" in capsys.readouterr().err and not out.parent.exists()


@req("REQ-002")
def test_database_seeded_then_exported_and_imported(
    media, tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(build, "SEED_CONFIGS", (_config(tmp_path, media),))
    assert build.main(["--no-env-file", "--list-channels", "--json"]) == 0
    assert [c["channel_number"] for c in json.loads(capsys.readouterr().out)] == [2, 4]
    export = tmp_path / "lineup.toml"
    assert build.main(["--no-env-file", "--export", str(export)]) == 0
    export.write_text(
        export.read_text().replace("Sitcom Gold", "Sitcoms"), encoding="utf-8"
    )
    assert build.main(["--no-env-file", "--import", str(export)]) == 0
    assert build.main(["--no-env-file", "--list-channels", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)[0]["name"] == "Sitcoms"


@req("REQ-007")
def test_disabled_channel_is_off_air(media, tmp_path, capsys):
    config = tmp_path / "c.toml"
    config.write_text(
        f'[[channels]]\nnumber = 2\nname = "A"\nenabled = false\nfolders = ["{media}"]\n'
    )
    build.main(
        [
            "--no-env-file",
            "--config",
            str(config),
            "--out",
            str(tmp_path / "o" / "confs"),
            "--json",
        ]
    )
    (status,) = json.loads(capsys.readouterr().out)
    assert status["off_air_reasons"] == ["disabled"] and not status["is_on_air"]


@req("REQ-032")
def test_refresh_breaks_keeps_the_schedule(media, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(build, "SEED_CONFIGS", (_config(tmp_path, media),))
    calls = []

    def fake_run(numbers, catalog_root, db_path):
        calls.append((numbers, catalog_root.name))
        return {"mode": "breaks", "entries_repointed": {"Sitcom Gold": 3}, "total": 3}

    monkeypatch.setattr(break_refresh, "run", fake_run)
    monkeypatch.setattr(
        build, "build", lambda *a, **k: pytest.fail("a refresh must not rebuild")
    )
    assert build.main(["--no-env-file", "--refresh-breaks", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["mode"] == "breaks"
    assert calls == [([2, 4], "catalog")]


@req("REQ-031")
def test_move_breaks_keeps_the_schedule(media, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(build, "SEED_CONFIGS", (_config(tmp_path, media),))
    monkeypatch.setattr(
        move_breaks,
        "run",
        lambda db_path, source: {"mode": "cues", "programs_moved": {}, "total": 0},
    )
    monkeypatch.setattr(
        build, "build", lambda *a, **k: pytest.fail("moving breaks must not rebuild")
    )
    assert build.main(["--no-env-file", "--move-breaks", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["mode"] == "cues"


@req("REQ-031")
def test_live_build_moves_breaks_after_fs42(media, tmp_path, monkeypatch):
    """SPEC-003 revision 4: every build or extend ends with the automatic move."""
    calls = []
    monkeypatch.setattr(fs42_runner, "build_stations", lambda n, d, r: {})
    monkeypatch.setattr(
        move_breaks, "move_upcoming", lambda db_path: calls.append(db_path)
    )
    channels = load_lineup(_config(tmp_path, media), set())
    out = tmp_path / "state" / "confs"
    build.build(channels, out, 1, run_fs42=True, reset=False)
    assert len(calls) == 1
    build.build(channels, out, 1, run_fs42=False)
    assert len(calls) == 1
