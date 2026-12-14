"""Drives the anjtv Google TV app over adb for the tv_app acceptance tests (REQ-016 to REQ-020, REQ-030, REQ-037).

The Guide (REQ-019) reports its grid as `anjtv.guide_*` lines.

Black box: the driver only sends key presses and reads what the app reports. The debug APK
prints its state for `adb shell dumpsys activity` (`anjtv.<key>=<value>` lines): the screen
showing, the tuned channel, the playing media and position, and the banner. UI Automator dumps
are avoided because playing video keeps the UI from ever going idle.

Settings (env):
  ACCEPTANCE_ANDROID_SERIAL   adb serial of the emulator or device
  ACCEPTANCE_TV_BACKEND_URL   backend address as the TV reaches it (default ACCEPTANCE_BASE_URL;
                              the Android emulator reaches the Mac's localhost as 10.0.2.2)
  ACCEPTANCE_ADB              adb command (default: adb)
  ACCEPTANCE_SERVICE_CLI      command prefix that runs a root command on the backend host, used to
                              stop and start anjtv.service (default ACCEPTANCE_CLI, which usually
                              runs as the anjtv user and then can't)
"""
from __future__ import annotations

import os
import shlex
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass

PACKAGE = "app.anjtv.tv"
ACTIVITY = f"{PACKAGE}/.MainActivity"
CLEAR_FIELD_KEYS = 120  # longer than any backend address
STATE_PREFIX = "anjtv."
POLL_S = 0.5
TUNE_TIMEOUT_S = 8


@dataclass(frozen=True)
class GuideGridState:
    """The Guide grid as the app reports it (REQ-019)."""
    row_channels: list[int]
    column_minutes: int
    visible_hours: int
    has_now_marker: bool
    hours_ahead_of_now: float


class TvDriver:
    def __init__(self, serial: str, backend_url: str, pair: Callable[[str], None], backend_cli: Callable[..., object]):
        self.serial, self.backend_url = serial, backend_url
        self._pair, self._backend_cli = pair, backend_cli
        self._adb = shlex.split(os.environ.get("ACCEPTANCE_ADB", "adb")) + ["-s", serial]

    # --- adb plumbing -------------------------------------------------------------------
    def _shell(self, *args: str, timeout: float = 30) -> str:
        result = subprocess.run(self._adb + ["shell", *args], capture_output=True, text=True,
                                timeout=timeout, errors="replace")
        return result.stdout

    def state(self) -> dict[str, str]:
        """What the app reports right now (empty when it isn't running)."""
        out = self._shell("dumpsys", "activity", ACTIVITY)
        found = {}
        for line in out.splitlines():
            line = line.strip()
            if line.startswith(STATE_PREFIX) and "=" in line:
                key, _, value = line[len(STATE_PREFIX):].partition("=")
                found[key] = value
        return found

    def _shown(self) -> dict[str, str]:
        """The state for failure messages, without the debug build's token, so logs stay shareable."""
        return {key: value for key, value in self.state().items() if key != "debug_token"}

    def _wait_until(self, check: Callable[[dict[str, str]], bool], timeout_s: float) -> dict[str, str] | None:
        deadline = time.monotonic() + timeout_s
        while True:
            current = self.state()
            if check(current):
                return current
            if time.monotonic() >= deadline:
                return None
            time.sleep(POLL_S)

    # --- app lifecycle ------------------------------------------------------------------
    def launch(self) -> None:
        self._shell("am", "start", "-W", "-n", ACTIVITY)
        self._wait_until(lambda s: "screen" in s, 15)

    def restart(self) -> None:
        self._shell("am", "force-stop", PACKAGE)
        self.launch()
        current = self._wait_until(lambda s: s.get("screen") not in (None, "", "Loading"), 15) or {}
        if current.get("screen") == "LiveTv":
            # Live TV shows before the reopened channel is tuned: wait for it (REQ-017).
            self._wait_until(lambda s: bool(s.get("channel")), TUNE_TIMEOUT_S)

    def clear_app_data(self) -> None:
        self._shell("pm", "clear", PACKAGE)

    def launch_configured(self) -> None:
        """Start the app paired and on live TV, pairing it first if it has no token."""
        self.launch()
        current = self._wait_until(lambda s: s.get("screen") in ("Setup", "LiveTv", "NoSignal", "Guide",
                                                                 "ProgramDetails"), 20) or {}
        for _ in range(2):  # a Guide left open by an earlier test (REQ-019): Back closes it
            if self.state().get("screen") in ("Guide", "ProgramDetails"):
                self.press("BACK")
        if current.get("screen") == "Setup":
            self.enter_backend_address(self.backend_url)
            self._pair(self.read_pairing_code())
        assert self.wait_for_screen("LiveTv", timeout_s=30), f"app did not reach live TV: {self._shown()}"

    # --- input --------------------------------------------------------------------------
    def press(self, key: str, times: int = 1) -> None:
        for _ in range(times):
            self._shell("input", "keyevent", f"KEYCODE_{key}")

    def tune(self, channel: int) -> None:
        # Already there: typing the number anyway would leave it pending in the app's 2-second
        # digit entry, and the test's next digit would join it (REQ-018: "3" then "3" tunes 33).
        if self.current_channel() == channel:
            return
        for digit in str(channel):
            self.press(digit)
        # The app reports the channel as soon as tuning starts, and the banner once the channel's
        # schedule has loaded and playback was handed to the player: wait for both, so the next
        # check doesn't see the previous channel's banner or media.
        assert self._wait_until(lambda s: s.get("channel") == str(channel) and _banner_channel(s) == str(channel),
                                TUNE_TIMEOUT_S), f"channel {channel} did not tune: {self._shown()}"

    def wait(self, seconds: float) -> None:
        time.sleep(seconds)

    def enter_backend_address(self, url: str) -> None:
        assert self.wait_for_screen("Setup", timeout_s=15)
        # the field keeps the last address after a failed attempt: clear it, don't append
        self._shell("input", "keyevent", "KEYCODE_MOVE_END", *["KEYCODE_DEL"] * CLEAR_FIELD_KEYS)
        self._shell("input", "text", shlex.quote(url))
        self.press("ENTER")

    # --- what the app shows -------------------------------------------------------------
    def on_screen(self, name: str) -> bool:
        current = self.state()
        return current.get("screen") == name or name in current.get("overlays", "").split(",")

    def wait_for_screen(self, name: str, timeout_s: float) -> bool:
        return self._wait_until(lambda s: s.get("screen") == name, timeout_s) is not None

    def guide_grid(self, timeout_s: float = 15) -> GuideGridState:
        """The open Guide's grid, once it has loaded."""
        current = self._wait_until(lambda s: s.get("screen") == "Guide" and bool(s.get("guide_rows")), timeout_s)
        assert current, f"the guide did not open: {self._shown()}"
        return GuideGridState(
            row_channels=[int(n) for n in current["guide_rows"].split(",")],
            column_minutes=int(current["guide_column_minutes"]),
            visible_hours=int(current["guide_visible_hours"]),
            has_now_marker=current["guide_now_marker"] == "true",
            hours_ahead_of_now=float(current["guide_hours_ahead"]),
        )

    def guide_focus(self, channel: int, when: str, max_presses: int = 60) -> None:
        """Move the Guide's focus to `channel`'s program airing now, or the one after it (`next`)."""
        state = self._wait_until(lambda s: s.get("screen") == "Guide" and bool(s.get("guide_rows")), 15)
        assert state, f"the guide is not open: {self._shown()}"
        rows = [int(n) for n in state["guide_rows"].split(",")]
        assert channel in rows, f"channel {channel} is not in the guide: {rows}"
        steps = rows.index(channel) - rows.index(int(state["guide_focus_channel"]))
        self.press("DPAD_DOWN" if steps > 0 else "DPAD_UP", times=abs(steps))
        for _ in range(max_presses):  # back to the program on now
            if self.state().get("guide_focus_when") == "now":
                break
            self.press("DPAD_LEFT")
        if when == "next":
            self.press("DPAD_RIGHT")
        focus = self.state()
        assert focus.get("guide_focus_channel") == str(channel) and focus.get("guide_focus_when") == when, \
            f"guide focus is not on channel {channel} ({when}): {self._shown()}"

    def _clear_field(self) -> None:
        self._shell("input", "keyevent", "KEYCODE_MOVE_END", *["KEYCODE_DEL"] * CLEAR_FIELD_KEYS)

    def _type_email(self, email: str) -> None:
        """Setup's sign-in shows with the pairing code, its Email field focused (REQ-016, SPEC-005).

        Up (from the buttons or the Code field) returns to Email after an earlier step; then the
        field is cleared, so typing never appends to what an earlier step left there.
        """
        self.read_pairing_code()
        self.press("DPAD_UP", times=3)
        self._clear_field()
        self._shell("input", "text", shlex.quote(email))

    def _wait_for_setup_answer(self, before: str | None) -> None:
        self._wait_until(lambda s: s.get("screen") != "Setup" or s.get("setup_message") not in (None, before), 20)

    def enter_invite_code(self, email: str, code: str) -> None:
        """Sign in with an email and its emailed code: Enter moves from Email to Code, Enter signs in."""
        before = self.state().get("setup_message")
        self._type_email(email)
        self.press("ENTER")
        self._clear_field()
        self._shell("input", "text", shlex.quote(code))
        self.press("ENTER")
        self._wait_for_setup_answer(before)

    def request_new_code(self, email: str) -> None:
        """Type just the email and choose "Send me a new code" (Down to Sign in, Right, OK) (REQ-036)."""
        before = self.state().get("setup_message")
        self._type_email(email)
        self.press("DPAD_DOWN", times=2)
        self.press("DPAD_RIGHT")
        self.press("DPAD_CENTER")
        self._wait_for_setup_answer(before)

    def open_account_menu(self) -> None:
        """Open the Guide, go Up past the first row to "My anjtv", and press OK (REQ-037)."""
        self.press("MENU")
        rows = self.guide_grid().row_channels
        for _ in range(len(rows) + 1):
            if self.state().get("guide_focus_account") == "true":
                break
            self.press("DPAD_UP")
        assert self.state().get("guide_focus_account") == "true", f"My anjtv not focused: {self._shown()}"
        self.press("DPAD_CENTER")
        assert self._wait_until(lambda s: s.get("screen") == "AccountMenu" and bool(s.get("account_devices")), 15), \
            f"the account menu did not load: {self._shown()}"

    def choose(self, item: str, max_presses: int = 20) -> None:
        """Move the account menu's focus to `item` (`SendCode`, `Unpair:<device_id>`) and press OK."""
        state = self.state()
        items = ["SendCode", *[f"Unpair:{d}" for d in state.get("account_devices", "").split(",") if d]]
        assert item in items, f"{item} is not in the account menu: {items}"
        key = "DPAD_DOWN" if items.index(item) > items.index(state.get("account_focus", "SendCode")) else "DPAD_UP"
        for _ in range(max_presses):
            if self.state().get("account_focus") == item:
                break
            self.press(key)
        before = self.state().get("account_message")
        self.press("DPAD_CENTER")
        self._wait_until(lambda s: s.get("screen") != "AccountMenu" or s.get("account_message") not in (None, before), 20)

    def read_pairing_code(self) -> str:
        current = self._wait_until(lambda s: bool(s.get("pairing_code")), 20)
        assert current, f"no pairing code shown: {self._shown()}"
        return current["pairing_code"]

    def current_channel(self) -> int | None:
        value = self.state().get("channel")
        return int(value) if value else None

    def banner_text(self) -> str:
        return self.state().get("banner", "")

    def is_playing(self) -> bool:
        return self.state().get("playing") == "true"

    def playback_position_ms(self, media_url: str) -> int:
        # The player can still be finishing the previous channel's clip just after a tune.
        current = self._wait_until(lambda s: s.get("media_url") == media_url, TUNE_TIMEOUT_S) or self.state()
        assert current.get("media_url") == media_url, f"playing {current.get('media_url')}, not {media_url}"
        return int(current["position_ms"])

    def wait_for_segment_change(self, timeout_s: float) -> None:
        first = self.state().get("segment_end_time")
        assert self._wait_until(lambda s: s.get("segment_end_time") not in (None, first), timeout_s), \
            "the segment never changed"

    def app_audio_active(self) -> bool:
        """Whether Android's audio service has a started player for the app (REQ-030)."""
        uid = self._shell("cmd", "package", "list", "packages", "-U", PACKAGE)
        uid = next((part.split(":")[1] for part in uid.split() if part.startswith("uid:")), None)
        assert uid, f"{PACKAGE} is not installed"
        players = self._shell("dumpsys", "audio")
        return any(f"u/pid:{uid}/" in line and "state:started" in line for line in players.splitlines())

    def wait_for_app_audio(self, timeout_s: float) -> bool:
        end = time.monotonic() + timeout_s
        while time.monotonic() < end:
            if self.app_audio_active():
                return True
            time.sleep(POLL_S)
        return False

    # --- debug-build only ---------------------------------------------------------------
    def debug_current_token(self) -> str:
        return self.state()["debug_token"]

    def current_device_id(self) -> str:
        return self.state()["device_id"]

    def dump_app_storage(self) -> str:
        """Every file in the app's private storage, as text (the debug APK allows run-as)."""
        return self._shell("run-as", PACKAGE, "sh", "-c", "find . -type f -exec cat {} + 2>/dev/null")

    # --- backend outages (REQ-020) ------------------------------------------------------
    def _service(self, action: str) -> None:
        prefix = os.environ.get("ACCEPTANCE_SERVICE_CLI")
        command = ("systemctl", action, "anjtv")
        if prefix:
            result = subprocess.run(shlex.split(prefix) + list(command), capture_output=True, text=True, timeout=120)
        else:
            result = self._backend_cli(*command)
        assert result.returncode == 0, f"systemctl {action} anjtv failed: {result.stderr}"

    def block_backend(self) -> None:
        self._service("stop")

    def unblock_backend(self) -> None:
        self._service("start")


def _banner_channel(state: dict[str, str]) -> str:
    """The channel number the banner shows ("3  Star Trek | ..."), or "" when there is none."""
    words = state.get("banner", "").split()
    return words[0] if words else ""
