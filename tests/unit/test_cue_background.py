"""[REQ-038] The background cue-point scan started after a sync."""

import subprocess
import sys

import pytest

from anjtv.cues import background


@pytest.mark.req("REQ-038")
def test_starts_a_detached_changed_files_scan(tmp_path, monkeypatch):
    monkeypatch.setenv("ANJTV_DB_PATH", str(tmp_path / "anjtv.db"))
    seen = {}

    class FakePopen:
        pid = 4242

        def __init__(self, command, **kwargs):
            seen["command"], seen["kwargs"] = command, kwargs

    monkeypatch.setattr(subprocess, "Popen", FakePopen)
    assert background.start_cue_scan("webhook") is not None
    assert seen["command"][:3] == [sys.executable, "-m", "anjtv.cues.scan"]
    assert "--all-changed" in seen["command"] and "--if-idle" in seen["command"]
    assert seen["kwargs"]["start_new_session"] is True
    assert (tmp_path / "anjtv-cue-scan.log").exists()


@pytest.mark.req("REQ-038")
def test_nightly_sync_leaves_it_to_systemd(monkeypatch):
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: pytest.fail("no spawn"))
    assert background.start_cue_scan("nightly") is None
