"""[REQ-004][REQ-006] Plex webhook: own secret, library.new queues one debounced sync."""

import json
import subprocess
import threading

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from anjtv import api
from anjtv.api import plex_webhooks
from anjtv.plex import refresh

SECRET = "unit-webhook-secret-77ad"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("ANJTV_WEBHOOK_SECRET", SECRET)
    monkeypatch.setenv("ANJTV_API_KEY", "unit-admin-key")
    requests = []
    monkeypatch.setattr(
        refresh.queue, "request", lambda trigger="webhook": requests.append(trigger)
    )
    app = FastAPI()
    api.install(app)
    test_client = TestClient(app)
    test_client.queued = requests  # type: ignore[attr-defined]  # read by the tests
    return test_client


def post(client, key, event, multipart=False):
    payload = json.dumps({"event": event})
    if multipart:
        return client.post(
            f"/v1/plex/webhooks?key={key}",
            files={
                "payload": (None, payload),
                "thumb": ("t.jpg", b"\xff\xd8", "image/jpeg"),
            },
        )
    return client.post(f"/v1/plex/webhooks?key={key}", data={"payload": payload})


@pytest.mark.req("REQ-006")
@pytest.mark.parametrize("multipart", [False, True])
def test_library_new_is_queued(client, multipart):
    response = post(client, SECRET, "library.new", multipart)
    assert response.status_code == 204 and client.queued == ["webhook"]


@pytest.mark.req("REQ-006")
@pytest.mark.parametrize("event", ["media.play", "library.on.deck", "not json"])
def test_other_events_do_nothing(client, event):
    response = client.post(
        f"/v1/plex/webhooks?key={SECRET}",
        data={
            "payload": event if event == "not json" else json.dumps({"event": event})
        },
    )
    assert response.status_code == 204 and client.queued == []


@pytest.mark.req("REQ-004")
@pytest.mark.parametrize("key", ["", "wrong", "unit-admin-key"])
def test_wrong_or_other_keys_are_refused_with_problem_details(client, key):
    response = post(client, key, "library.new")
    assert response.status_code == 401
    assert response.headers["content-type"].startswith("application/problem+json")
    assert client.queued == []


@pytest.mark.req("REQ-006")
def test_burst_runs_once_and_events_during_a_run_run_once_more():
    started, release, runs = threading.Event(), threading.Event(), []

    def action(trigger):
        runs.append(trigger)
        started.set()
        release.wait(5)

    debouncer = refresh.Debouncer(action, delay=0.05)
    for _ in range(5):
        debouncer.request()
    assert started.wait(2) and runs == ["webhook"]
    started.clear()
    for _ in range(3):
        debouncer.request()  # during the run
    release.set()
    assert started.wait(2)
    release.set()
    threading.Event().wait(0.2)
    assert runs == ["webhook", "webhook"]


@pytest.mark.req("REQ-006")
def test_a_failing_run_does_not_block_later_ones():
    runs = []
    done = threading.Event()

    def action(trigger):
        runs.append(trigger)
        if len(runs) == 1:
            raise RuntimeError("boom")
        done.set()

    debouncer = refresh.Debouncer(action, delay=0.01)
    debouncer.request()
    threading.Event().wait(0.2)
    debouncer.request()
    assert done.wait(2) and len(runs) == 2


@pytest.mark.req("REQ-006")
def test_run_sync_starts_anjtv_sync_with_the_trigger(monkeypatch):
    seen = {}

    def fake_run(command, **kwargs):
        seen["command"] = command
        return type("R", (), {"returncode": 0, "stderr": ""})()

    monkeypatch.setattr(subprocess, "run", fake_run)
    refresh.run_sync("webhook")
    assert seen["command"][1:] == [
        "-m",
        "anjtv.plex.sync",
        "--no-env-file",
        "--trigger",
        "webhook",
    ]
    assert plex_webhooks.event_name('{"event": "library.new"}') == "library.new"
