"""[REQ-016][SPEC-001] Google TV app first-run setup and pairing (driven over adb)."""
import pytest

pytestmark = [pytest.mark.spec("SPEC-001")]


@pytest.mark.req("REQ-016")
def test_req016_pairing_flow(tv, admin):
    """[REQ-016][SPEC-001] Setup shows a pairing code; after approval the app tunes live TV."""
    tv.clear_app_data()
    tv.launch()
    assert tv.on_screen("Setup")
    tv.enter_backend_address(tv.backend_url)  # the address as the TV reaches the backend
    code = tv.read_pairing_code()
    pending = admin("GET", "/v1/device-pairings", params={"pairing_code": code}).json()
    pairing_id = pending["pairings"][0]["pairing_id"]
    assert admin("POST", f"/v1/device-pairings/{pairing_id}/approval",
                 json={"device_name": "acceptance-tv"}).status_code == 201
    assert tv.wait_for_screen("LiveTv", timeout_s=30)
    tv.restart()
    assert tv.on_screen("LiveTv")


@pytest.mark.req("REQ-016")
def test_req016_token_in_keystore_not_plain(tv):
    """[REQ-016][SPEC-001] The token isn't stored in plain text in app storage."""
    tv.launch_configured()
    token = tv.debug_current_token()
    assert token not in tv.dump_app_storage()


@pytest.mark.req("REQ-016")
def test_req016_revoked_returns_to_setup(tv, admin):
    """[REQ-016][SPEC-001] A revoked device goes back to Setup."""
    tv.launch_configured()
    device_id = tv.current_device_id()
    assert admin("DELETE", f"/v1/devices/{device_id}").status_code == 204
    tv.press("CHANNEL_UP")
    assert tv.wait_for_screen("Setup", timeout_s=20)
