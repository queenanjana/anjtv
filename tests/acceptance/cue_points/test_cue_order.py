"""[REQ-038][SPEC-003] Scan order: scheduled items first (revision 2)."""
import json

import pytest

pytestmark = [pytest.mark.spec("SPEC-003"), pytest.mark.pending]


@pytest.mark.req("REQ-038")
def test_req038_scheduled_items_scanned_first(cli, cue_clips, cue_items, scan, single_item_channel):
    """[REQ-038][SPEC-003] A changed-files run scans scheduled items before the rest."""
    scheduled = cue_items["plain"]
    single_item_channel(scheduled, 92)
    for path in cue_clips.values():
        assert cli("touch", path).returncode == 0
    order = [i["media_item_id"] for i in json.loads(scan("--all-changed").stdout)["items"]]
    ours = [i["media_item_id"] for i in cue_items.values()]
    assert next(i for i in order if i in ours) == scheduled["media_item_id"]
