"""[REQ-009][REQ-010][REQ-011] Commercial types, weighted break folders and the fallback to filler."""

import logging
from pathlib import Path

import pytest

from anjtv.channels import catalog, commercials, stations
from anjtv.channels.schema import Channel

req = pytest.mark.req


def _library(tmp_path: Path, counts: dict[str, int]) -> Path:
    root = tmp_path / "commercials"
    for name, count in counts.items():
        (root / name).mkdir(parents=True)
        for i in range(count):
            (root / name / f"{name}_{i}.mp4").write_bytes(b"")
    return root


@req("REQ-009")
def test_library_types_are_subfolders_with_their_videos(tmp_path):
    root = _library(tmp_path, {"80s": 2, "toys": 1})
    (root / ".hidden").mkdir()
    (root / "toys" / "notes.txt").write_text("not a video")
    (root / "toys" / "nested").mkdir()
    (root / "toys" / "nested" / "extra.mkv").write_bytes(b"")
    found = commercials.library(str(root))
    assert set(found) == {"80s", "toys"}
    assert [p.name for p in found["toys"]] == ["toys_0.mp4", "extra.mkv"]


@req("REQ-011")
@pytest.mark.parametrize("value", [None, "", "/does/not/exist"])
def test_library_empty_without_a_commercials_folder(value):
    assert commercials.library(value) == {}


@req("REQ-010")
@pytest.mark.parametrize(
    "setting, expected",
    [
        (True, {"80s": 1, "toys": 1}),
        (False, {}),
        (("toys",), {"toys": 1}),
        ({"80s": 3, "toys": 1}, {"80s": 3, "toys": 1}),
    ],
)
def test_weights_from_the_channel_setting(setting, expected):
    types = {"80s": [Path("a.mp4")], "toys": [Path("b.mp4")]}
    assert (
        commercials.weights(Channel(2, "Two", commercials=setting), types) == expected
    )


@req("REQ-010")
@pytest.mark.parametrize(
    "weights, files",
    [
        ({"a": 3, "b": 1}, {"a": 3, "b": 3}),
        ({"a": 3, "b": 1}, {"a": 1, "b": 7}),
        ({"a": 2, "b": 5, "c": 1}, {"a": 4, "b": 3, "c": 10}),
        ({"a": 6, "b": 2}, {"a": 2, "b": 2}),
    ],
)
def test_link_shares_match_weights_whatever_the_file_counts(weights, files):
    types = {
        name: [Path(f"{name}{i}.mp4") for i in range(n)] for name, n in files.items()
    }
    counts = commercials.link_counts(weights, types)
    totals = {name: sum(per_file) for name, per_file in counts.items()}
    for name in weights:
        assert totals[name] * sum(weights.values()) == weights[name] * sum(
            totals.values()
        )
        assert min(counts[name]) >= 1 and max(counts[name]) - min(counts[name]) <= 1


@req("REQ-011")
def test_link_counts_skip_types_with_no_files():
    assert commercials.link_counts(
        {"a": 1, "b": 2}, {"a": [], "b": [Path("b.mp4")]}
    ) == {"b": [1]}
    assert commercials.link_counts({"a": 1}, {"a": []}) == {}


@req("REQ-010")
def test_type_of_reads_the_link_name():
    assert commercials.type_of("/x/ch002/commercials/80s--1--ad.mp4") == "80s"
    assert commercials.type_of("/x/ch002/content/show.mp4") is None


@req("REQ-010")
def test_build_links_listed_types_by_weight(tmp_path):
    types = commercials.library(
        str(_library(tmp_path, {"80s": 2, "toys": 1, "cars": 1}))
    )
    channel = Channel(2, "Two", commercials={"80s": 3, "toys": 1})
    result = commercials.build_channel_commercials(channel, tmp_path / "catalog", types)
    links = sorted(p.name for p in result.folder.iterdir())
    assert result.link_count == len(links) == 8
    assert sum(name.startswith("80s--") for name in links) == 6
    assert sum(name.startswith("toys--") for name in links) == 2
    assert all((result.folder / name).resolve().is_file() for name in links)
    assert result.warning is None


@req("REQ-010")
def test_rebuild_drops_removed_files_and_types(tmp_path):
    root = _library(tmp_path, {"80s": 2})
    channel = Channel(2, "Two")
    commercials.build_channel_commercials(
        channel, tmp_path / "catalog", commercials.library(str(root))
    )
    (root / "80s" / "80s_1.mp4").unlink()
    result = commercials.build_channel_commercials(
        channel, tmp_path / "catalog", commercials.library(str(root))
    )
    assert [p.name for p in result.folder.iterdir()] == ["80s--0-0--80s_0.mp4"]


@req("REQ-009")
def test_same_file_name_in_subfolders_of_a_type(tmp_path):
    root = _library(tmp_path, {"80s": 1})
    (root / "80s" / "more").mkdir()
    (root / "80s" / "more" / "80s_0.mp4").write_bytes(b"")
    result = commercials.build_channel_commercials(
        Channel(2, "Two"), tmp_path / "c", commercials.library(str(root))
    )
    assert result.link_count == 2


@req("REQ-010")
def test_commercial_free_channel_has_no_links_and_no_warning(tmp_path):
    types = commercials.library(str(_library(tmp_path, {"80s": 2})))
    result = commercials.build_channel_commercials(
        Channel(2, "Two", commercials=False), tmp_path / "c", types
    )
    assert result.link_count == 0 and result.warning is None


@req("REQ-011")
@pytest.mark.parametrize("setting", [True, ("empty",), ()])
def test_no_files_warns_per_channel(tmp_path, caplog, setting):
    types = commercials.library(str(_library(tmp_path, {"empty": 0})))
    with caplog.at_level(logging.WARNING):
        result = commercials.build_channel_commercials(
            Channel(7, "Seven", commercials=setting), tmp_path / "c", types
        )
    assert result.link_count == 0
    assert result.warning is not None
    assert "channel 7 (Seven)" in result.warning and "filler" in result.warning
    assert result.warning in caplog.text


@req("REQ-010")
def test_station_with_commercials_uses_them_for_breaks(tmp_path):
    folder = tmp_path / "ch002" / "commercials"
    conf = stations.station_conf(Channel(2, "Two"), tmp_path, commercial_dir=folder)[
        "station_conf"
    ]
    assert conf["commercial_free"] is False
    assert conf["commercial_dir"] == conf["bump_dir"] == str(folder)


@req("REQ-011")
def test_station_without_commercials_uses_filler(tmp_path):
    conf = stations.station_conf(Channel(2, "Two"), tmp_path)["station_conf"]
    assert conf["commercial_free"] is True and "commercial_dir" not in conf
    assert conf["bump_dir"].endswith("filler")
    assert conf["be_right_back_media"] in stations.GAP_FILL_VIDEOS


@req("REQ-011")
def test_breaks_show_the_commercial_placeholder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "runtime").mkdir()
    for name in (
        "static.mp4",
        "static_long.mp4",
        "commercial_placeholder.mp4",
        "commercial_placeholder_long.mp4",
    ):
        (tmp_path / "runtime" / name).write_bytes(b"video")
    filler = catalog.ensure_filler(tmp_path / "catalog", 2)
    assert [p.name for p in filler.iterdir()] == ["commercial_placeholder.mp4"]
    conf = stations.station_conf(Channel(2, "Two"), tmp_path / "catalog")[
        "station_conf"
    ]
    assert conf["be_right_back_media"] == "runtime/commercial_placeholder_long.mp4"


@req("REQ-011")
def test_placeholder_replaces_an_older_static_filler(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "runtime").mkdir()
    (tmp_path / "runtime" / "static.mp4").write_bytes(b"video")
    filler = catalog.ensure_filler(tmp_path / "catalog", 2)
    assert [p.name for p in filler.iterdir()] == [
        "static.mp4"
    ]  # host without the placeholder yet
    (tmp_path / "runtime" / "commercial_placeholder.mp4").write_bytes(b"video")
    catalog.ensure_filler(tmp_path / "catalog", 2)
    # FS42 picks bumps at random, so the old static must not stay beside the placeholder
    assert [p.name for p in filler.iterdir()] == ["commercial_placeholder.mp4"]
