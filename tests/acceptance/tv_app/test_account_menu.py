"""[REQ-037][SPEC-005] The TV app's "My anjtv" menu: account, my TVs, unpair, a code for another TV."""

import pytest

pytestmark = [pytest.mark.spec("SPEC-005"), pytest.mark.pending]


@pytest.mark.req("REQ-037")
def test_req037_menu_shows_account_and_devices(tv, api):
    """[REQ-037][SPEC-005] "My anjtv" (top of the Guide) shows the user's email and this TV in the list."""
    tv.launch_configured()
    me = api("GET", "/v1/me").json()
    tv.open_account_menu()
    assert tv.on_screen("AccountMenu")
    state = tv.state()
    assert state.get("account_email") == me["email"]
    assert tv.current_device_id() in state.get("account_devices", "").split(",")


@pytest.mark.req("REQ-037", "REQ-036")
def test_req037_send_code_for_another_tv(tv):
    """[REQ-037][REQ-036][SPEC-005] "Send me a code for another TV" says where the code went."""
    tv.launch_configured()
    tv.open_account_menu()
    tv.choose("SendCode")
    assert "on its way to" in tv.state().get("account_message", "")


@pytest.mark.req("REQ-037")
def test_req037_unpairing_this_tv_returns_to_setup(tv):
    """[REQ-037][SPEC-005] Unpairing the TV in use sends it back to Setup."""
    tv.launch_configured()
    tv.open_account_menu()
    tv.choose(f"Unpair:{tv.current_device_id()}")
    assert tv.wait_for_screen("Setup", timeout_s=20)
