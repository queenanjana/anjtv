"""Which files the media endpoint may serve (REQ-015).

Only files in the channel catalogues (the symlinks `anjtv-build` makes, and the files they point
to), FS42's off-air video and the static that fills slot leftovers can be served. Ids map to paths through a registry built by
scanning those places, so a request can never name a path, and nothing outside them is read.
"""

from __future__ import annotations

import os
import threading
import time
from pathlib import Path

from anjtv.channels.stations import GAP_FILL_VIDEOS, OFF_AIR_VIDEO
from anjtv.media_ids import media_id

CATALOG_ROOT = Path("catalog")  # next to confs/, where anjtv-build writes catalogues
# what the schedule can play besides catalogued files: off-air video and slot-leftover static
EXTRA_FILES = tuple(Path(p) for p in (OFF_AIR_VIDEO, *GAP_FILL_VIDEOS))
RESCAN_AFTER_S = 5.0


class MediaLibrary:
    def __init__(
        self,
        catalog_root: Path = CATALOG_ROOT,
        extra_files: tuple[Path, ...] = EXTRA_FILES,
    ):
        self.catalog_root, self.extra_files = catalog_root, extra_files
        self._paths: dict[str, str] = {}
        self._scanned_at = float("-inf")
        self._lock = threading.Lock()

    def _scan(self) -> dict[str, str]:
        found: dict[str, str] = {}

        def add(path: str) -> None:
            if os.path.isfile(path):
                found[media_id(path)] = os.path.abspath(path)
                real = os.path.realpath(
                    path
                )  # FS42 may record a catalogue entry by its target
                found.setdefault(media_id(real), real)

        # In a release `catalog/` is a symlink into the state folder, and FS42's schedules record
        # entries under the resolved path, so walk both spellings of the root.
        for root in dict.fromkeys(
            (str(self.catalog_root), str(self.catalog_root.resolve()))
        ):
            for folder, _, files in os.walk(root):
                for name in files:
                    add(os.path.join(folder, name))
        for extra in self.extra_files:
            add(str(extra))
        return found

    def path_for(self, media_id_: str, now: float | None = None) -> str | None:
        """The catalogued file for an id, rescanning (at most every few seconds) when unknown."""
        now = time.monotonic() if now is None else now
        with self._lock:
            path = self._paths.get(media_id_)
            if path is None and now - self._scanned_at >= RESCAN_AFTER_S:
                self._paths, self._scanned_at = self._scan(), now
                path = self._paths.get(media_id_)
        return path


library = MediaLibrary()
