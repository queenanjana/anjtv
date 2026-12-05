"""[REQ-020][SPEC-001] No-signal screen and retry."""
import pytest

pytestmark = [pytest.mark.spec("SPEC-001"), pytest.mark.pending]



@pytest.mark.req("REQ-020")
def test_req020_backend_down_shows_no_signal_and_recovers(tv):
    """[REQ-020][SPEC-001] Unreachable backend shows NoSignal, then recovers on retry."""
    tv.launch_configured()
    tv.block_backend()
    assert tv.wait_for_screen("NoSignal", timeout_s=15)
    tv.unblock_backend()
    assert tv.wait_for_screen("LiveTv", timeout_s=15)
