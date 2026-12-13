"""[REQ-016][SPEC-005] Google TV app setup: default server address and invite codes (driven over adb)."""

import os

import pytest

from tests.acceptance.access.mailbox import latest_code, unique_address, wait_out_lockout

pytestmark = [pytest.mark.spec("SPEC-005"), pytest.mark.pending]


@pytest.mark.req("REQ-016")
def test_req016_address_prefilled_from_build_default(tv):
    """[REQ-016][SPEC-005] A fresh install shows the build's default server address, ready to accept."""
    expected = os.environ.get("ACCEPTANCE_TV_DEFAULT_BACKEND_URL") or tv.backend_url
    tv.clear_app_data()
    tv.launch()
    assert tv.on_screen("Setup")
    assert tv.state().get("backend_address") == expected
    tv.press("ENTER")  # accept the default
    assert tv.read_pairing_code()


@pytest.mark.req("REQ-016")
def test_req016_invite_code_signs_in(tv, admin, cli):
    """[REQ-016][REQ-034][SPEC-005] Entering an emailed invite code takes the TV to live TV."""
    address = unique_address()
    admin("POST", "/v1/invites", json={"email": address})
    tv.clear_app_data()
    tv.launch()
    tv.enter_backend_address(tv.backend_url)
    tv.enter_invite_code(latest_code(cli, address))
    assert tv.wait_for_screen("LiveTv", timeout_s=30)
    tv.restart()
    assert tv.on_screen("LiveTv")
    admin("DELETE", f"/v1/devices/{tv.current_device_id()}")


@pytest.mark.req("REQ-016")
def test_req016_refused_invite_code_explained(tv):
    """[REQ-016][SPEC-005] A wrong invite code shows a message and stays on Setup for another try."""
    tv.clear_app_data()
    tv.launch()
    tv.enter_backend_address(tv.backend_url)
    tv.enter_invite_code("ZZZZZZ")
    assert tv.on_screen("Setup")
    assert tv.state().get("setup_message")
    wait_out_lockout()
