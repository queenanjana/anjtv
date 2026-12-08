"""[REQ-005] Plex client: libraries, items with show tags, paging, errors without the token."""

import threading
from typing import Any

import pytest
import requests

from anjtv.plex import client as plex
from tests.acceptance.fixtures.fake_plex import server as fake

TOKEN = "unit-test-token-5d1e"
SEED = {
    "libraries": [
        {
            "key": "1",
            "title": "TV Shows",
            "type": "show",
            "items": [
                {
                    "title": "Star Trek",
                    "year": 1966,
                    "collections": ["anjtv: Star Trek"],
                    "genres": ["Science Fiction", "Adventure", "Drama"],
                    "labels": ["classic"],
                    "episodes": [
                        {
                            "title": "The Cage",
                            "season": 1,
                            "episode": 1,
                            "duration": 3_000_000,
                            "file": "/data/tv/trek/s01e01.mkv",
                            "labels": ["pilot"],
                        },
                        {
                            "title": "Where No Man",
                            "season": 1,
                            "episode": 2,
                            "year": 1967,
                            "file": "/data/tv/trek/s01e02.mkv",
                        },
                    ],
                },
            ],
        },
        {
            "key": "2",
            "title": "Movies",
            "type": "movie",
            "items": [
                {
                    "title": "Elf",
                    "year": 2003,
                    "genres": ["Comedy"],
                    "file": "/data/movies/elf.mkv",
                    "summary": "Buddy.",
                },
            ],
        },
        {"key": "3", "title": "Music", "type": "artist", "items": []},
    ]
}


@pytest.fixture
def plex_url():
    httpd = fake.serve(SEED, TOKEN)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()


@pytest.mark.req("REQ-005")
def test_libraries_lists_show_and_movie_libraries_only(plex_url):
    libraries = plex.PlexClient(plex_url, TOKEN).libraries()
    assert [(lib.title, lib.type) for lib in libraries] == [
        ("TV Shows", "show"),
        ("Movies", "movie"),
    ]


@pytest.mark.req("REQ-005")
def test_episodes_carry_metadata_and_their_show_tags(plex_url):
    client = plex.PlexClient(plex_url, TOKEN)
    episodes = client.items(client.libraries()[0])
    first, second = episodes
    assert (
        first.title,
        first.show_title,
        first.season_number,
        first.episode_number,
    ) == ("The Cage", "Star Trek", 1, 1)
    assert first.media_type == "episode" and first.library == "TV Shows"
    assert (
        first.year == 1966 and second.year == 1967
    )  # an episode's own year wins over the show's
    assert (
        first.duration_ms == 3_000_000 and first.plex_path == "/data/tv/trek/s01e01.mkv"
    )
    assert first.collections == ("anjtv: Star Trek",)
    assert first.genres == ("Science Fiction", "Adventure", "Drama")
    assert first.labels == ("pilot", "classic")


@pytest.mark.req("REQ-005")
def test_movies_have_no_show_fields(plex_url):
    client = plex.PlexClient(plex_url, TOKEN)
    (movie,) = client.items(client.libraries()[1])
    assert (movie.media_type, movie.title, movie.show_title, movie.year) == (
        "movie",
        "Elf",
        None,
        2003,
    )
    assert movie.summary == "Buddy." and movie.genres == ("Comedy",)


@pytest.mark.req("REQ-005")
def test_large_libraries_are_paged(plex_url, monkeypatch):
    monkeypatch.setattr(plex, "PAGE_SIZE", 1)
    monkeypatch.setattr(plex, "METADATA_BATCH", 1)
    client = plex.PlexClient(plex_url, TOKEN)
    assert [e.title for e in client.items(client.libraries()[0])] == [
        "The Cage",
        "Where No Man",
    ]


@pytest.mark.req("REQ-003", "REQ-005")
def test_wrong_token_is_an_error_that_never_shows_a_token(plex_url):
    with pytest.raises(plex.PlexError) as raised:
        plex.PlexClient(plex_url, "wrong-token-9a7c").libraries()
    assert "401" in str(raised.value) and "wrong-token-9a7c" not in str(raised.value)


@pytest.mark.req("REQ-005")
def test_unreachable_plex_is_an_error():
    with pytest.raises(plex.PlexError, match="cannot reach Plex"):
        plex.PlexClient("http://127.0.0.1:9", TOKEN, timeout=(0.5, 0.5)).libraries()


class _Reply:
    def __init__(self, body, status=200):
        self.status_code, self._body = status, body

    def json(self):
        if isinstance(self._body, Exception):
            raise self._body
        return self._body


@pytest.mark.req("REQ-005")
@pytest.mark.parametrize(
    "body",
    [
        ValueError("not json"),
        {"nope": 1},
        {"MediaContainer": {"Directory": [{"key": "1"}]}},
    ],
)
def test_unexpected_responses_are_rejected(monkeypatch, body):
    session = requests.Session()
    monkeypatch.setattr(session, "get", lambda *a, **k: _Reply(body))
    with pytest.raises(plex.PlexError, match="unexpected Plex response"):
        plex.PlexClient("http://plex", TOKEN, session=session).libraries()


@pytest.mark.req("REQ-005")
def test_requests_have_timeouts_and_send_the_token_in_a_header(monkeypatch):
    seen: dict[str, Any] = {}
    session = requests.Session()

    def get(url, params=None, timeout=None):
        seen.update(url=url, timeout=timeout)
        return _Reply({"MediaContainer": {"Directory": []}})

    monkeypatch.setattr(session, "get", get)
    plex.PlexClient("http://plex/", TOKEN, session=session).libraries()
    assert seen["timeout"] == plex.TIMEOUT and TOKEN not in seen["url"]
    assert session.headers["X-Plex-Token"] == TOKEN


@pytest.mark.req("REQ-005")
def test_fake_plex_expands_episodes_from_local_files(tmp_path):
    (tmp_path / "a.mp4").write_bytes(b"")
    (tmp_path / "b.mp4").write_bytes(b"")
    seed = {
        "libraries": [
            {
                "key": "1",
                "title": "TV",
                "type": "show",
                "items": [
                    {
                        "title": "Show",
                        "episodes_from": {
                            "glob": f"{tmp_path}/*",
                            "plex_prefix": "/data",
                            "local_prefix": str(tmp_path),
                        },
                    }
                ],
            }
        ]
    }
    rows = fake.FakePlex(seed).libraries[0].rows[fake.TYPE_EPISODE]
    assert [r["Media"][0]["Part"][0]["file"] for r in rows] == [
        "/data/a.mp4",
        "/data/b.mp4",
    ]
    assert [r["index"] for r in rows] == [1, 2]
