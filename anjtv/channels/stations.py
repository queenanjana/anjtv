"""FS42 station configs generated from anjtv channels (REQ-002, REQ-008).

anjtv owns every `confs/anjtv_chNNN.json`; other files in `confs/` (FS42's main_config.json,
hand-made stations) are left alone.
"""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path
from typing import Any

from anjtv.channels.catalog import CONTENT_TAG, FILLER_TAG, channel_dir
from anjtv.channels.schema import Channel

PREFIX = "anjtv_ch"
DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
ALL_DAY = "anjtv_all_day"
OFF_AIR_VIDEO = "runtime/off_air_pattern.mp4"  # FS42's own, copied by install.sh
# FS42 plays this for whatever is left of a slot after the last commercial or filler clip that
# fits (REQ-008, REQ-011). install.sh makes a 2-minute "commercial placeholder" card, longer than
# any leftover; the first file that exists is used, so hosts without it fall back to static.
GAP_FILL_VIDEOS = (
    "runtime/commercial_placeholder_long.mp4",
    "runtime/commercial_placeholder.mp4",
    "runtime/static_long.mp4",
    "runtime/static.mp4",
)


def file_name(number: int) -> str:
    return f"{PREFIX}{number:03d}.json"


def station_conf(
    channel: Channel,
    catalog_root: Path,
    on_air: bool = True,
    hidden: bool = False,
    commercial_dir: Path | None = None,
) -> dict[str, Any]:
    """One FS42 standard station: the channel's catalogue around the clock, or off-air all day
    (FS42's off-air pattern) when the channel is inactive or has nothing to play.

    With `commercial_dir`, breaks are made of commercials only: it is also the bump folder, so
    FS42 doesn't put filler around them (REQ-010). Without, breaks use the filler (REQ-011).
    """
    content_dir = channel_dir(catalog_root, channel.number)
    (content_dir / CONTENT_TAG).mkdir(
        parents=True, exist_ok=True
    )  # FS42 checks that it exists
    day = {str(hour): {"tags": CONTENT_TAG} for hour in range(24)} if on_air else {}
    conf: dict[str, Any] = {
        "network_name": channel.name,
        "channel_number": channel.number,
        "network_type": "standard",
        "schedule_increment": channel.slot_minutes,
        "break_strategy": "standard",
        "commercial_free": commercial_dir is None,
        "content_dir": str(content_dir),
        "bump_dir": str(commercial_dir or content_dir / FILLER_TAG),
        "off_air_video": OFF_AIR_VIDEO,
        "be_right_back_media": next(
            (v for v in GAP_FILL_VIDEOS if Path(v).is_file()), GAP_FILL_VIDEOS[-1]
        ),
        "hidden": hidden,
        "day_templates": {ALL_DAY: day},
    }
    if commercial_dir:
        conf["commercial_dir"] = str(commercial_dir)
    conf.update({day: ALL_DAY for day in DAYS})
    return {"station_conf": conf}


def write_station_confs(out_dir: Path, confs: dict[int, dict[str, Any]]) -> list[Path]:
    """Replace anjtv's station configs in `out_dir` with `confs`; other files are kept.

    Files are written to a temporary folder first, so a failure leaves the old set in place.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out_dir, prefix=".anjtv-") as tmp:
        staged = []
        for number, conf in sorted(confs.items()):
            path = Path(tmp) / file_name(number)
            path.write_text(json.dumps(conf, indent=2) + "\n", encoding="utf-8")
            staged.append(path)
        for old in out_dir.glob(f"{PREFIX}*.json"):
            old.unlink()
        written = []
        for path in staged:
            target = out_dir / path.name
            shutil.move(path, target)
            written.append(target)
    return written
