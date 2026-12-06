"""[REQ-005][SPEC-001] Plex catalogue sync.

Relies on documented seed data: a Plex collection "anjtv: Acceptance" on the staging Plex
server holding at least one playable episode, and one item whose file is not mounted
(title in ACCEPTANCE_PLEX_UNMOUNTED_TITLE). Staging config maps it to channel 90.
Staging Plex is the fake server (tests/acceptance/fixtures/fake_plex/seed.json), and
scripts/dev/acceptance.sh adds the staging test channels 90-92 (fixtures/staging-channels.toml).
"""
import json
import os

import pytest

pytestmark = [pytest.mark.spec("SPEC-001")]



def _sync(cli):
    result = cli("anjtv-sync", "--json")
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


@pytest.mark.pending  # needs /v1/guide (PHASE-05)
@pytest.mark.req("REQ-005")
def test_req005_rules_select_items_with_metadata(cli, api):
    """[REQ-005][SPEC-001] Channel rules pull matching Plex items with their metadata."""
    summary = _sync(cli)
    channel = next(c for c in summary["channels"] if c["channel_number"] == 90)
    assert channel["items_added"] + channel["items_unchanged"] > 0
    guide = api("GET", "/v1/guide", params={"hours": 24}).json()
    programs = next(c for c in guide["channels"] if c["channel_number"] == 90)["programs"]
    first = programs[0]
    for field in ("title", "show_title", "season_number", "episode_number", "year", "summary"):
        assert field in first


def _env_value(cli, name):
    return cli("sh", "-c", f". /etc/anjtv/anjtv.env && printf %s \"${name}\"").stdout


@pytest.mark.req("REQ-005")
def test_req005_path_map_applied(cli):
    """[REQ-005][SPEC-001] Catalogued files use ANJTV_PLEX_PATH_MAP local paths, not Plex's."""
    pairs = [pair.split("=", 1) for pair in _env_value(cli, "ANJTV_PLEX_PATH_MAP").split(";") if pair]
    plex_prefixes = [plex for plex, _ in pairs]
    local_prefixes = [local for _, local in pairs]
    summary = _sync(cli)
    paths = [i["local_path"] for c in summary["channels"] for i in c.get("items", [])]
    assert paths
    assert all(any(p.startswith(local) for local in local_prefixes) for p in paths)
    assert not any(p.startswith(plex) for p in paths for plex in plex_prefixes if plex not in local_prefixes)


@pytest.mark.req("REQ-005")
def test_req005_unreadable_files_skipped_and_reported(cli):
    """[REQ-005][SPEC-001] Items whose file isn't readable are skipped and reported."""
    summary = _sync(cli)
    skipped = [s["title"] for s in summary["skipped"]]
    assert os.environ["ACCEPTANCE_PLEX_UNMOUNTED_TITLE"] in skipped


@pytest.mark.req("REQ-005")
def test_req005_removed_items_dropped(cli):
    """[REQ-005][SPEC-001] Items no longer matching are dropped on the next sync.

    Uses --exclude-title, a test-only override, to simulate removal without touching Plex.
    """
    title = _sync(cli)["channels"][0]["items"][0]["title"]
    result = cli("anjtv-sync", "--json", "--exclude-title", title)
    summary = json.loads(result.stdout)
    assert title not in [i["title"] for c in summary["channels"] for i in c.get("items", [])]
    _sync(cli)  # restore


@pytest.mark.pending  # needs the admin channels API (PHASE-06)
@pytest.mark.req("REQ-005")
def test_req005_title_patterns_include_and_exclude(cli, admin):
    """[REQ-005][SPEC-001] title_patterns pull in matching shows; exclude_title_patterns drop them.

    Seed data: the staging Plex test library has a show titled "Acceptance Trek: Origins".
    """
    channel = {"channel_number": 99, "name": "Acceptance Titles", "plex": {"library": "TV Shows"},
               "title_patterns": ["acceptance trek*"], "commercials": False}
    assert admin("POST", "/v1/admin/channels", json=channel).status_code == 201
    try:
        summary = _sync(cli)
        items = next(c for c in summary["channels"] if c["channel_number"] == 99)["items"]
        assert items and all(i["show_title"].lower().startswith("acceptance trek") for i in items)
        admin("PATCH", "/v1/admin/channels/99", json={"exclude_title_patterns": ["*origins*"]})
        summary = _sync(cli)
        items = next(c for c in summary["channels"] if c["channel_number"] == 99)["items"]
        assert not any("origins" in i["show_title"].lower() for i in items)
    finally:
        admin("DELETE", "/v1/admin/channels/99")


# PHASE-03 has no Guide or admin API yet: these check the same criteria through `anjtv-sync --json`.

def _channel(summary, number):
    return next(c for c in summary["channels"] if c["channel_number"] == number)


@pytest.mark.req("REQ-005")
def test_req005_sync_reports_items_with_metadata(cli):
    """[REQ-005][SPEC-001] Channel rules pull matching Plex items with their metadata."""
    channel = _channel(_sync(cli), 90)
    assert channel["items_added"] + channel["items_unchanged"] > 0
    for item in channel["items"]:
        for field in ("title", "show_title", "season_number", "episode_number", "year", "summary", "duration_ms"):
            assert item[field] not in (None, ""), field


@pytest.mark.req("REQ-005")
def test_req005_sync_title_patterns_include_and_exclude(cli):
    """[REQ-005][SPEC-001] title_patterns pull in matching shows; exclude_title_patterns drop them.

    Seed data: shows "Acceptance Trek: Origins" and "Acceptance Trek: Voyages"; channel 91 has
    title_patterns ["acceptance trek*"], channel 92 the same plus exclude_title_patterns ["*origins*"].
    """
    summary = _sync(cli)
    included = {i["show_title"] for i in _channel(summary, 91)["items"]}
    assert included == {"Acceptance Trek: Origins", "Acceptance Trek: Voyages"}
    excluded = {i["show_title"] for i in _channel(summary, 92)["items"]}
    assert excluded == {"Acceptance Trek: Voyages"}
