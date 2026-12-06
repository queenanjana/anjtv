"""[REQ-015][SPEC-001] Media streaming."""
import pytest

pytestmark = [pytest.mark.spec("SPEC-001"), pytest.mark.pending]



def _media_url(api):
    return api("GET", "/v1/channels/2/now-playing").json()["segment"]["media_url"]


@pytest.mark.req("REQ-015")
def test_req015_streams_with_range_support(api):
    """[REQ-015][SPEC-001] Catalogued media streams, with 206 for range requests."""
    url = _media_url(api)
    full = api("HEAD", url)
    assert full.status_code == 200 and full.headers.get("Accept-Ranges") == "bytes"
    part = api("GET", url, headers={"Range": "bytes=0-1023"})
    assert part.status_code == 206 and len(part.content) == 1024


@pytest.mark.req("REQ-015")
@pytest.mark.parametrize("media_id", ["does-not-exist", "..%2F..%2Fetc%2Fpasswd", "%2Fetc%2Fpasswd"])
def test_req015_unknown_or_traversal_is_404(api, media_id):
    """[REQ-015][SPEC-001] Unknown ids and path tricks give 404."""
    response = api("GET", f"/v1/media/{media_id}")
    assert response.status_code == 404
    assert b"root:" not in response.content
