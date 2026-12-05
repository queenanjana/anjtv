"""[REQ-016][SPEC-001] Google TV app first-run setup (driven over adb)."""
import pytest

pytestmark = [pytest.mark.spec("SPEC-001"), pytest.mark.pending]



@pytest.mark.req("REQ-016")
def test_req016_first_run_shows_setup_and_saves(tv, base_url):
    """[REQ-016][SPEC-001] Fresh install shows Setup, tests connection, saves on device."""
    tv.clear_app_data()
    tv.launch()
    assert tv.on_screen("Setup")
    tv.enter_setup(backend_url=base_url, api_key=tv.api_key)
    assert tv.sees_text("Connected")
    tv.restart()
    assert not tv.on_screen("Setup")
