"""[REQ-002][REQ-027] Channel line-up validation."""

import pytest

from anjtv.channels.schema import (
    Channel,
    ConfigError,
    Window,
    commercial_types,
    load_lineup,
    parse_lineup,
)

req = pytest.mark.req


def _one(**fields):
    return {"channels": [{"number": 2, "name": "Sitcom Gold", **fields}]}


def _problems(data, types=None):
    with pytest.raises(ConfigError) as err:
        parse_lineup(data, types)
    return err.value.problems


@req("REQ-002")
def test_minimal_channel_gets_defaults():
    (channel,) = parse_lineup(_one(), None)
    assert channel == Channel(number=2, name="Sitcom Gold")
    assert (
        channel.slot_minutes == 30
        and channel.enabled
        and channel.when_inactive == "off_air"
    )


@req("REQ-002")
def test_full_channel_round_trips_through_to_dict():
    data = _one(
        enabled=False,
        availability=[{"start": "11-15", "end": "01-06"}],
        when_inactive="hidden",
        plex={
            "library": "Movies",
            "collection": "anjtv: X",
            "genres": ["Holiday"],
            "years": [1990],
        },
        folders=["/media/x"],
        title_patterns=["*Christmas*"],
        exclude_title_patterns=["*Halloween*"],
        categories=["cozy"],
        exclude_categories=["scary"],
        slot_minutes=60,
        commercials={"christmas": 3, "90s": 1},
    )
    (channel,) = parse_lineup(data, {"christmas", "90s"})
    assert channel.availability == (Window("11-15", "01-06"),)
    assert parse_lineup({"channels": [channel.to_dict()]}, {"christmas", "90s"}) == [
        channel
    ]
    assert Channel(number=3, name="A").to_dict() == {"number": 3, "name": "A"}


@req("REQ-002")
def test_missing_number_names_channel_and_field():
    (problem,) = _problems({"channels": [{"name": "No Number"}]})
    assert problem == "channels[1] (No Number): number: required"


@req("REQ-002")
def test_duplicate_number_names_both_channels():
    problems = _problems(
        {"channels": [{"number": 2, "name": "A"}, {"number": 2, "name": "B"}]}
    )
    assert problems == ["channel 2 (B): number: duplicate of channel 2 (A)"]


@req("REQ-002")
def test_unknown_commercial_type_lists_available():
    (problem,) = _problems(_one(commercials=["nope"]), {"80s", "90s"})
    assert (
        "channel 2 (Sitcom Gold): commercials: unknown type(s) nope; available: 80s, 90s"
        == problem
    )
    (problem,) = _problems(_one(commercials=["nope"]), None)
    assert "commercials" in problem and "no subfolders" in problem


@req("REQ-002")
@pytest.mark.parametrize(
    "fields, field",
    [
        ({"slot_minutes": 45}, "slot_minutes"),
        ({"enabled": "yes"}, "enabled"),
        ({"when_inactive": "gone"}, "when_inactive"),
        ({"availability": [{"start": "13-01", "end": "01-01"}]}, "availability[1]"),
        ({"plex": {"colection": "x"}}, "plex.colection"),
        ({"plex": {"years": ["1990"]}}, "plex.years"),
        ({"folders": "/media"}, "folders"),
        ({"commercials": {"90s": 0}}, "commercials"),
        ({"nmae": "x"}, "nmae"),
    ],
)
def test_each_bad_field_is_named(fields, field):
    (problem,) = _problems(_one(**fields), {"90s"})
    assert problem.startswith(f"channel 2 (Sitcom Gold): {field}:")


@req("REQ-002")
def test_every_problem_reported_at_once():
    assert (
        len(_problems({"channels": [{"name": "A"}, {"number": 3}], "plex_url": "x"}))
        == 3
    )


@req("REQ-002")
def test_commercials_false_and_lists():
    assert parse_lineup(_one(commercials=False), None)[0].commercials is False
    assert parse_lineup(_one(commercials=["90s"]), {"90s"})[0].commercials == ("90s",)


@req("REQ-002")
def test_load_lineup_reports_bad_toml(tmp_path):
    path = tmp_path / "a.toml"
    path.write_text("[[channels]\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="not valid TOML"):
        load_lineup(path, None)


@req("REQ-002")
def test_commercial_types_are_subfolders(tmp_path):
    (tmp_path / "90s").mkdir()
    (tmp_path / ".hidden").mkdir()
    (tmp_path / "file.mp4").write_text("x")
    assert commercial_types(str(tmp_path)) == {"90s"}
    assert (
        commercial_types(None) is None
        and commercial_types(str(tmp_path / "nope")) is None
    )
