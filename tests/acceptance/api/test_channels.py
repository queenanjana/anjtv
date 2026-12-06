"""[REQ-012][SPEC-001] Channel list."""
import pytest

pytestmark = [pytest.mark.spec("SPEC-001"), pytest.mark.pending]



@pytest.mark.req("REQ-012")
def test_req012_channels_sorted_with_fields(api):
    """[REQ-012][SPEC-001] GET /v1/channels lists channels sorted by number."""
    response = api("GET", "/v1/channels")
    assert response.status_code == 200
    channels = response.json()["channels"]
    numbers = [c["channel_number"] for c in channels]
    assert numbers == sorted(numbers) and numbers
    for channel in channels:
        assert isinstance(channel["name"], str) and isinstance(channel["is_on_air"], bool)
