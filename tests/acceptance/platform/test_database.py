"""[REQ-025][SPEC-001] Local SQLite database."""
import json

import pytest

pytestmark = [pytest.mark.spec("SPEC-001"), pytest.mark.pending]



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


@pytest.mark.req("REQ-025")
def test_req025_channels_written_on_build(cli):
    """[REQ-025][SPEC-001] After a build, anjtv_channels matches the channel line-up."""
    assert cli("anjtv-build").returncode == 0
    rows = json.loads(_query(cli, "SELECT channel_number, name FROM anjtv_channels ORDER BY channel_number"))
    assert rows and all(r["name"] for r in rows)


@pytest.mark.req("REQ-025")
def test_req025_media_metadata_stored(cli):
    """[REQ-025][SPEC-001] Sync stores Plex metadata per item."""
    assert cli("anjtv-sync").returncode == 0
    rows = json.loads(_query(cli, "SELECT * FROM anjtv_media_items LIMIT 5"))
    for field in ("plex_rating_key", "title", "show_title", "season_number", "episode_number",
                  "year", "summary", "duration_ms", "local_path"):
        assert field in rows[0]
