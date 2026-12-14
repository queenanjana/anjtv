"""Shared fixtures for anjtv black-box acceptance tests.

Everything environment-specific comes from env vars; nothing is hardcoded:
  ACCEPTANCE_BASE_URL        backend, e.g. http://127.0.0.1:4242 (local dev) or staging
  ACCEPTANCE_DEVICE_TOKEN    a paired test device's token for client /v1/ endpoints
  ACCEPTANCE_ADMIN_KEY       admin key (ANJTV_API_KEY) for admin endpoints
  ACCEPTANCE_WEBHOOK_SECRET  Plex webhook secret
  ACCEPTANCE_CLI             command prefix that reaches the backend host, e.g. "incus exec anjtv --"
  ACCEPTANCE_CONFIG_DIR      scratch folder on the backend host for test configs
  ACCEPTANCE_MEDIA_DIR       scratch media folder on the backend host (test commercials etc.)
  ACCEPTANCE_DOLBY_DIR       folder for the Dolby test clips, inside ANJTV_MEDIA_DIRS (default ACCEPTANCE_MEDIA_DIR)
  ACCEPTANCE_ANDROID_SERIAL  adb serial of the Google TV device/emulator under test
  ACCEPTANCE_TV_BACKEND_URL  backend address as the TV reaches it (default ACCEPTANCE_BASE_URL)
"""
import os
import shlex
import subprocess
import uuid

import pytest
import requests

PENDING_REASON = "SPEC-001 not implemented"
TIMEOUT = (5, 30)  # connect, read


def pytest_configure(config):
    config.addinivalue_line("markers", "req(id): requirement(s) the test verifies")
    config.addinivalue_line("markers", "spec(id): spec that introduced the test")
    config.addinivalue_line("markers", "pending: not implemented yet; skipped")


def pytest_collection_modifyitems(config, items):
    for item in items:
        if item.get_closest_marker("pending"):
            spec = item.get_closest_marker("spec")
            reason = f"{spec.args[0]} not implemented" if spec and spec.args else PENDING_REASON
            item.add_marker(pytest.mark.skip(reason=reason))


def _env(name):
    value = os.environ.get(name)
    if not value:
        pytest.fail(f"{name} is not set")
    return value


@pytest.fixture
def base_url():
    return _env("ACCEPTANCE_BASE_URL").rstrip("/")


def _client(base_url, headers):
    session = requests.Session()
    session.headers.update(headers)

    def call(method, path, **kwargs):
        kwargs.setdefault("timeout", TIMEOUT)
        return session.request(method, base_url + path, **kwargs)

    return call


@pytest.fixture
def api(base_url):
    """Client endpoints, authenticated as a paired test device."""
    return _client(base_url, {"Authorization": f"Bearer {_env('ACCEPTANCE_DEVICE_TOKEN')}"})


@pytest.fixture
def admin(base_url):
    """Admin endpoints, authenticated with the admin key."""
    return _client(base_url, {"X-API-Key": _env("ACCEPTANCE_ADMIN_KEY")})


@pytest.fixture
def anon(base_url):
    """Unauthenticated client."""
    return _client(base_url, {})


@pytest.fixture
def webhook_secret():
    return _env("ACCEPTANCE_WEBHOOK_SECRET")


@pytest.fixture
def cli():
    """Run a command on the backend host; returns CompletedProcess (text)."""
    prefix = shlex.split(os.environ.get("ACCEPTANCE_CLI", ""))

    def run(*args, env=None, timeout=600):
        cmd = prefix + (["env"] + [f"{k}={v}" for k, v in env.items()] if env else []) + list(args)
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)

    return run


@pytest.fixture
def scratch_dir():
    """Unique scratch path on the backend host for this test's config and media."""
    return f"{_env('ACCEPTANCE_CONFIG_DIR').rstrip('/')}/t-{uuid.uuid4().hex[:8]}"


@pytest.fixture
def tv(base_url, admin, cli):
    """Driver for the Google TV app over adb (REQ-016 to REQ-020); see tv_app/driver.py."""
    from tests.acceptance.tv_app.driver import TvDriver

    def pair(code):
        pairings = admin("GET", "/v1/device-pairings", params={"pairing_code": code}).json()["pairings"]
        assert pairings, f"pairing code {code} not found"
        approval = admin("POST", f"/v1/device-pairings/{pairings[0]['pairing_id']}/approval",
                         json={"device_name": "acceptance-tv"})
        assert approval.status_code == 201, approval.text

    backend_url = os.environ.get("ACCEPTANCE_TV_BACKEND_URL") or base_url
    return TvDriver(_env("ACCEPTANCE_ANDROID_SERIAL"), backend_url, pair, cli)
