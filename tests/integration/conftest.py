"""Integration tests (white box, real services after a deploy; never run automatically).

Settings (env), like the acceptance suite's:
  ACCEPTANCE_ANDROID_SERIAL   adb serial of the staging emulator or device with the app installed
  ACCEPTANCE_ADB              adb command (default: adb)
"""

from __future__ import annotations

import os
import shlex
import subprocess

import pytest

APP_ACTIVITY = "app.anjtv.tv/.MainActivity"
STATE_PREFIX = "anjtv."


def pytest_configure(config):
    config.addinivalue_line("markers", "req(id): requirement(s) the test verifies")
    config.addinivalue_line("markers", "spec(id): spec that introduced the test")


class TvApp:
    """The TV app on the staging device, over adb: launch it and read its debug state."""

    def __init__(self, serial: str) -> None:
        self._adb = shlex.split(os.environ.get("ACCEPTANCE_ADB", "adb")) + [
            "-s",
            serial,
        ]

    def launch(self) -> None:
        subprocess.run(
            self._adb + ["shell", "am", "start", "-W", "-n", APP_ACTIVITY],
            capture_output=True,
            timeout=30,
            check=True,
        )

    def state(self) -> dict[str, str]:
        """The `anjtv.<key>=<value>` lines the app prints for dumpsys."""
        out = subprocess.run(
            self._adb + ["shell", "dumpsys", "activity", APP_ACTIVITY],
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        ).stdout
        found = {}
        for line in out.splitlines():
            line = line.strip()
            if line.startswith(STATE_PREFIX) and "=" in line:
                key, _, value = line[len(STATE_PREFIX) :].partition("=")
                found[key] = value
        return found


@pytest.fixture
def tv_app() -> TvApp:
    serial = os.environ.get("ACCEPTANCE_ANDROID_SERIAL")
    if not serial:
        pytest.fail("set ACCEPTANCE_ANDROID_SERIAL to the staging TV's adb serial")
    return TvApp(serial)
