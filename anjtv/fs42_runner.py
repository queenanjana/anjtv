"""Run FS42's catalogue and schedule builders for anjtv's stations (REQ-002, REQ-008).

FS42 reads `confs/` and `runtime/` relative to the working directory, so this runs from the
release folder, like the service. Each station is built on its own: one failing channel goes
off-air without stopping the others.
"""
from __future__ import annotations

import logging

from anjtv import fs42_bridge

log = logging.getLogger(__name__)


def build_stations(numbers: set[int], days: int) -> dict[int, str]:
    """Rebuild catalogue and schedule (`days` from today) per station; return errors by number."""
    fs42_bridge.install()
    from fs42.catalog import ShowCatalog
    from fs42.liquid_manager import LiquidManager
    from fs42.liquid_schedule import LiquidSchedule
    from fs42.station_manager import StationManager

    manager = StationManager()
    manager.reload()
    errors: dict[int, str] = {}
    for station in manager.stations:
        number = station["channel_number"]
        if number not in numbers:
            continue
        try:
            ShowCatalog(station, rebuild_catalog=True, skip_chapter_scan=True)
            LiquidManager().reset_schedule(station)
            LiquidSchedule(station).add_days(days)
        except Exception as exc:  # FS42 raises many types; the channel goes off-air instead
            log.exception("channel %d (%s): FS42 build failed", number, station["network_name"])
            errors[number] = f"FS42 build failed: {exc}"
    for number in numbers - {s["channel_number"] for s in manager.stations}:
        errors[number] = "FS42 did not load the station config"
    return errors
