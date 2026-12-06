"""[REQ-025][SPEC-001] Local SQLite database."""
import json

import pytest

pytestmark = [pytest.mark.spec("SPEC-001")]



def _db(cli):
    return cli("sh", "-c", '. /etc/anjtv/anjtv.env && printf %s "${ANJTV_DB_PATH:-/var/lib/anjtv/anjtv.db}"').stdout


def _query(cli, sql):
    return cli("sqlite3", "-json", _db(cli), sql).stdout


@pytest.mark.req("REQ-025")
def test_req025_single_db_with_fs42_and_anjtv_tables(cli):
    """[REQ-025][SPEC-001] One SQLite file holds FS42's tables and anjtv_ tables, owned by anjtv."""
    assert cli("stat", "-c", "%U", _db(cli)).stdout.strip() == "anjtv"
    tables = {row["name"] for row in json.loads(_query(cli, "SELECT name FROM sqlite_master WHERE type='table'"))}
    assert {"catalog_entries", "file_meta", "liquid_blocks"} <= tables
    assert {"anjtv_channels", "anjtv_media_items", "anjtv_sync_runs",
            "anjtv_devices", "anjtv_device_pairings"} <= tables


@pytest.mark.pending  # needs the admin channels API (PHASE-06)
@pytest.mark.req("REQ-025")
def test_req025_channels_stored_in_db(cli, admin):
    """[REQ-025][SPEC-001] anjtv_channels matches the line-up the admin API reports."""
    rows = json.loads(_query(cli, "SELECT channel_number, name FROM anjtv_channels ORDER BY channel_number"))
    listed = admin("GET", "/v1/admin/channels").json()["channels"]
    assert [(r["channel_number"], r["name"]) for r in rows] == [(c["channel_number"], c["name"]) for c in listed]


@pytest.mark.pending  # needs anjtv-sync (PHASE-03)
@pytest.mark.req("REQ-025")
def test_req025_media_metadata_stored(cli):
    """[REQ-025][SPEC-001] Sync stores Plex metadata per item."""
    assert cli("anjtv-sync").returncode == 0
    rows = json.loads(_query(cli, "SELECT * FROM anjtv_media_items LIMIT 5"))
    for field in ("plex_rating_key", "title", "show_title", "season_number", "episode_number",
                  "year", "summary", "duration_ms", "local_path"):
        assert field in rows[0]
