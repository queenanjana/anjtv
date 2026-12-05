"""[REQ-004][SPEC-001] API authentication."""
import requests

import pytest

pytestmark = [pytest.mark.spec("SPEC-001"), pytest.mark.pending]

ENDPOINTS = [("GET", "/v1/channels"), ("GET", "/v1/guide"),
             ("GET", "/v1/channels/2/now-playing"), ("GET", "/v1/media/x")]


@pytest.mark.req("REQ-004")
@pytest.mark.parametrize("method, path", ENDPOINTS)
def test_req004_missing_key_is_401_problem(base_url, method, path):
    """[REQ-004][SPEC-001] /v1/ endpoints refuse requests without a valid key."""
    for headers in ({}, {"X-API-Key": "wrong"}):
        response = requests.request(method, base_url + path, headers=headers, timeout=(5, 30))
        assert response.status_code == 401
        assert response.headers["Content-Type"].startswith("application/problem+json")


@pytest.mark.req("REQ-004")
def test_req004_webhook_uses_its_own_secret(base_url, webhook_secret):
    """[REQ-004][SPEC-001] Webhook needs the webhook secret in the query, not the API key."""
    payload = {"payload": '{"event": "media.play"}'}
    bad = requests.post(f"{base_url}/v1/plex/webhooks?key=wrong", data=payload, timeout=(5, 30))
    assert bad.status_code == 401
    good = requests.post(f"{base_url}/v1/plex/webhooks?key={webhook_secret}", data=payload, timeout=(5, 30))
    assert good.status_code == 204
