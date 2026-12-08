"""Settings anjtv imposes on FieldStation42 from the env file (REQ-003, REQ-025).

FS42 reads `confs/main_config.json`. Secrets must not live there, so anjtv wraps
`StationManager.load_main_config` (also used by FS42's config reload) and applies the
environment on top. FS42's own files stay unmodified, which keeps upstream syncs clean.
"""

from __future__ import annotations

import os
from collections.abc import Mapping, MutableMapping
from typing import Any

from anjtv.db import DEFAULT_DB_PATH
from fs42.station_manager import StationManager

_ORIGINAL = StationManager.load_main_config


def apply_env_overrides(
    server_conf: MutableMapping[str, Any], environ: Mapping[str, str] | None = None
) -> None:
    """Overwrite FS42 server settings that anjtv owns with values from the environment."""
    env = os.environ if environ is None else environ
    if env.get("ANJTV_API_KEY"):
        server_conf["api_key"] = env["ANJTV_API_KEY"]
    server_conf["db_path"] = env.get("ANJTV_DB_PATH") or str(
        DEFAULT_DB_PATH
    )  # REQ-025: one file


def _load_main_config_with_env(self: StationManager) -> None:
    _ORIGINAL(self)  # type: ignore[no-untyped-call]  # FS42's method is untyped
    apply_env_overrides(self.server_conf)


def install() -> None:
    """Patch StationManager so every (re)load of main_config.json gets the env overrides."""
    StationManager.load_main_config = _load_main_config_with_env  # type: ignore[method-assign]  # patching FS42 on purpose
