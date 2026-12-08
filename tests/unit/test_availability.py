"""[REQ-027] Seasonal channels: enabled flag, yearly windows, time zone, when_inactive."""

import datetime
import json

import pytest

from anjtv import build
from anjtv.channels import availability
from anjtv.channels.schema import Channel, Window
from anjtv.settings import SettingsError

req = pytest.mark.req
XMAS = Channel(4, "Christmas Movies", availability=(Window("11-15", "12-31"),))
WRAP = Channel(5, "Holidays", availability=(Window("12-01", "01-06"),))


@req("REQ-027")
@pytest.mark.parametrize(
    "channel, day, expected",
    [
        (XMAS, "2026-11-15", True),
        (XMAS, "2026-12-31", True),
        (XMAS, "2026-11-14", False),
        (XMAS, "2027-01-01", False),
        (WRAP, "2026-12-25", True),
        (WRAP, "2027-01-06", True),
        (WRAP, "2027-01-07", False),
        (WRAP, "2026-11-30", False),
        (Channel(2, "Always"), "2026-07-01", True),
    ],
)
def test_windows_including_new_year_wrap(channel, day, expected):
    assert availability.in_season(channel, datetime.date.fromisoformat(day)) is expected


@req("REQ-027")
def test_disabled_wins_over_window():
    channel = Channel(4, "X", enabled=False)
    assert (
        availability.inactive_reason(channel, datetime.date(2026, 12, 1)) == "disabled"
    )
    assert (
        availability.inactive_reason(XMAS, datetime.date(2026, 7, 1))
        == "outside its availability windows"
    )


@req("REQ-027")
def test_today_uses_local_time_zone():
    utc = availability.local_today({})
    far_east = availability.local_today(
        {"ANJTV_LOCAL_TIMEZONE": "Pacific/Kiritimati"}
    )  # UTC+14
    assert far_east - utc in (datetime.timedelta(0), datetime.timedelta(days=1))
    with pytest.raises(SettingsError, match="ANJTV_LOCAL_TIMEZONE"):
        availability.local_today({"ANJTV_LOCAL_TIMEZONE": "Mars/Base"})


@req("REQ-027")
def test_build_hides_or_shows_off_air_per_when_inactive(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("ANJTV_MEDIA_DIRS", str(tmp_path))
    monkeypatch.setattr(availability, "local_today", lambda: datetime.date(2026, 7, 1))
    config = tmp_path / "c.toml"
    config.write_text(
        '[[channels]]\nnumber = 4\nname = "Xmas"\nwhen_inactive = "hidden"\n'
        'availability = [{ start = "11-15", end = "12-31" }]\n'
        '[[channels]]\nnumber = 5\nname = "Specials"\n'
        'availability = [{ start = "11-15", end = "12-31" }]\n',
        encoding="utf-8",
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
    statuses = {s["channel_number"]: s for s in json.loads(capsys.readouterr().out)}
    assert statuses[4]["hidden"] and not statuses[4]["is_on_air"]
    assert not statuses[5]["hidden"] and not statuses[5]["is_on_air"]
    confs = tmp_path / "o" / "confs"
    xmas = json.loads((confs / "anjtv_ch004.json").read_text())["station_conf"]
    specials = json.loads((confs / "anjtv_ch005.json").read_text())["station_conf"]
    assert xmas["hidden"] and not specials["hidden"]
    assert (
        xmas["day_templates"]["anjtv_all_day"]
        == {}
        == specials["day_templates"]["anjtv_all_day"]
    )
