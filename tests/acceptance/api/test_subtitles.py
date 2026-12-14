"""[REQ-041][SPEC-006] English subtitles from Plex: listed in now-playing and served to devices.

Staging channel 97 plays the fake Plex show "Acceptance Subtitles", which lists an English
external SRT stream; channel 98 has no Plex subtitles (SPEC-006 adds both to the staging seed).
"""
import requests

import pytest

pytestmark = [pytest.mark.spec("SPEC-006"), pytest.mark.pending]

PLEX_SUBS_CHANNEL = 97
NO_SUBS_CHANNEL = 98


def _program_segment(api, channel):
    body = api("GET", f"/v1/channels/{channel}/now-playing").json()
    for segment in [body["segment"], *body["upcoming"]]:
        if segment["kind"] == "program":
            return segment
    pytest.fail(f"no program segment on channel {channel}: {body}")


def _is_problem(response, status):
    return (response.status_code == status
            and response.headers["Content-Type"].startswith("application/problem+json"))


@pytest.mark.req("REQ-041")
def test_req041_now_playing_lists_plex_subtitles(api):
    """[REQ-041][SPEC-006] A program whose Plex item has an English external SRT lists only that."""
    subtitles = _program_segment(api, PLEX_SUBS_CHANNEL)["subtitles"]
    assert subtitles, "no subtitles listed"
    assert all(s["language"] == "en" for s in subtitles), subtitles
    assert subtitles[0]["format"] == "srt"
    assert subtitles[0]["url"].startswith("/v1/subtitles/")


@pytest.mark.req("REQ-041")
def test_req041_segment_without_subtitles_has_empty_list(api):
    """[REQ-041][SPEC-006] Every segment has `subtitles`; one with no Plex subtitles gets []."""
    body = api("GET", f"/v1/channels/{NO_SUBS_CHANNEL}/now-playing").json()
    for segment in [body["segment"], *body["upcoming"]]:
        assert segment["subtitles"] == [], segment


@pytest.mark.req("REQ-041")
def test_req041_subtitle_file_served(api):
    """[REQ-041][SPEC-006] The listed URL returns the SRT text fetched from Plex."""
    url = _program_segment(api, PLEX_SUBS_CHANNEL)["subtitles"][0]["url"]
    response = api("GET", url)
    assert response.status_code == 200
    assert response.headers["Content-Type"].startswith("application/x-subrip")
    assert "-->" in response.text


@pytest.mark.req("REQ-041")
@pytest.mark.parametrize("subtitle_id", ["does-not-exist", "999999999", "..%2F..%2Fetc%2Fpasswd"])
def test_req041_unknown_subtitle_404_problem(api, subtitle_id):
    """[REQ-041][SPEC-006] Unknown ids give 404 problem details."""
    response = api("GET", f"/v1/subtitles/{subtitle_id}")
    assert _is_problem(response, 404)
    assert b"root:" not in response.content


@pytest.mark.req("REQ-041")
def test_req041_subtitles_need_device_token(api, base_url):
    """[REQ-041][SPEC-006] The subtitle endpoint refuses missing or invalid device tokens."""
    url = _program_segment(api, PLEX_SUBS_CHANNEL)["subtitles"][0]["url"]
    for headers in ({}, {"Authorization": "Bearer not-a-real-token"}):
        response = requests.get(base_url + url, headers=headers, timeout=(5, 30))
        assert _is_problem(response, 401)
