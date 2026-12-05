"""[REQ-005][SPEC-001] Plex catalogue sync.

Relies on documented seed data: a Plex collection "anjtv: Acceptance" on the staging Plex
server holding at least one playable episode, and one item whose file is not mounted
(title in ACCEPTANCE_PLEX_UNMOUNTED_TITLE). Staging config maps it to channel 90.
"""
import json
import os

import pytest

pytestmark = [pytest.mark.spec("SPEC-001"), pytest.mark.pending]



def _sync(cli):
    result = cli("anjtv-sync", "--json")
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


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


@pytest.mark.req("REQ-005")
def test_req005_path_map_applied(cli):
    """[REQ-005][SPEC-001] Catalogued files use mapped local paths, not Plex's."""
    summary = _sync(cli)
    paths = [i["local_path"] for c in summary["channels"] for i in c.get("items", [])]
    assert paths and all(p.startswith("/media/") for p in paths)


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
