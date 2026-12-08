"""[REQ-002][REQ-025] Line-up storage in anjtv_channels; seed, import and export."""

import pytest

from anjtv import db
from anjtv.channels import store
from anjtv.channels.schema import ConfigError, load_lineup, parse_lineup

req = pytest.mark.req
TYPES = {"christmas", "90s"}
LINEUP = {
    "channels": [
        {
            "number": 4,
            "name": 'Christmas "Movies"',
            "availability": [{"start": "11-15", "end": "12-31"}],
            "when_inactive": "hidden",
            "plex": {"library": "Movies", "genres": ["Holiday"]},
            "commercials": {"christmas": 3, "90s": 1},
        },
        {
            "number": 2,
            "name": "Sitcom Gold",
            "commercials": False,
            "title_patterns": ["*Cheers*"],
        },
    ]
}


@pytest.fixture
def connection(tmp_path):
    db.migrate(tmp_path / "a.db")
    with db.connect(tmp_path / "a.db") as conn:
        yield conn


@req("REQ-025")
def test_replace_and_load_line_up(connection):
    channels = parse_lineup(LINEUP, TYPES)
    store.replace_lineup(connection, channels)
    assert store.load_channels(connection, TYPES) == channels
    rows = connection.execute(
        "SELECT channel_number, name FROM anjtv_channels ORDER BY 1"
    ).fetchall()
    assert [tuple(r) for r in rows] == [(2, "Sitcom Gold"), (4, 'Christmas "Movies"')]


@req("REQ-002")
def test_seed_only_when_empty(connection, tmp_path):
    config = tmp_path / "anjtv.toml"
    config.write_text('[[channels]]\nnumber = 7\nname = "Seeded"\n', encoding="utf-8")
    assert store.seed_if_empty(connection, config, None)
    config.write_text('[[channels]]\nnumber = 8\nname = "Ignored"\n', encoding="utf-8")
    assert not store.seed_if_empty(connection, config, None)
    assert [c.number for c in store.load_channels(connection, None)] == [7]


@req("REQ-002")
def test_export_import_round_trip(tmp_path):
    channels = parse_lineup(LINEUP, TYPES)
    path = tmp_path / "lineup.toml"
    path.write_text(store.to_toml(channels), encoding="utf-8")
    assert load_lineup(path, TYPES) == channels


@req("REQ-002")
def test_invalid_import_leaves_line_up_unchanged(connection, tmp_path):
    store.replace_lineup(connection, parse_lineup(LINEUP, TYPES))
    bad = tmp_path / "bad.toml"
    bad.write_text('[[channels]]\nname = "No Number"\n', encoding="utf-8")
    with pytest.raises(ConfigError, match="number"):
        store.replace_lineup(connection, load_lineup(bad, TYPES))
    assert len(store.load_channels(connection, TYPES)) == 2


@req("REQ-002")
def test_created_at_kept_for_channels_that_stay(connection):
    store.replace_lineup(connection, parse_lineup(LINEUP, TYPES))
    connection.execute(
        "UPDATE anjtv_channels SET created_at = 'old' WHERE channel_number = 2"
    )
    store.replace_lineup(connection, parse_lineup(LINEUP, TYPES))
    assert (
        connection.execute(
            "SELECT created_at FROM anjtv_channels WHERE channel_number = 2"
        ).fetchone()[0]
        == "old"
    )
