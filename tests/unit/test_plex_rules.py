"""[REQ-005] Channel rules select Plex items: library scope, include rules, excludes."""
import pytest

from anjtv import db
from anjtv.channels.schema import Channel
from anjtv.plex import rules
from anjtv.plex.client import PlexItem


def item(title="Pilot", show="Star Trek", library="TV Shows", media_type="episode", year=1966,
         collections=(), labels=(), genres=()):
    return PlexItem(rating_key="1", media_type=media_type, library=library, title=title,
                    show_title=show if media_type == "episode" else None, season_number=1,
                    episode_number=1, year=year, summary="", duration_ms=None, plex_path=None,
                    collections=collections, labels=labels, genres=genres)


def channel(**kwargs):
    return Channel(number=3, name="Test", **kwargs)


@pytest.mark.req("REQ-005")
@pytest.mark.parametrize("plex, entry", [
    ({"collection": "anjtv: Star Trek"}, item(collections=("ANJTV: Star Trek",))),
    ({"collections": ["a", "b"]}, item(collections=("b",))),
    ({"labels": ["classic"]}, item(labels=("Classic",))),
    ({"genres": ["science fiction"]}, item(genres=("Science Fiction",))),
    ({"years": [1960, 1969]}, item(year=1966)),
    ({"years": [1966]}, item(year=1966)),
    ({"titles": ["star trek"]}, item()),
    ({"titles": ["Elf"]}, item(title="Elf", media_type="movie")),
])
def test_any_include_rule_selects(plex, entry):
    assert rules.matches(channel(plex=plex), entry)


@pytest.mark.req("REQ-005")
@pytest.mark.parametrize("plex, entry", [
    ({"collection": "anjtv: Star Trek"}, item(collections=("anjtv: Sitcoms",))),
    ({"years": [1970, 1979]}, item(year=1966)),
    ({"years": [1970, 1979]}, item(year=None)),
    ({"titles": ["Star"]}, item()),
    ({"titles": ["Pilot"]}, item()),  # episodes match by show title
])
def test_items_matching_no_rule_are_left_out(plex, entry):
    assert not rules.matches(channel(plex=plex), entry)


@pytest.mark.req("REQ-005")
def test_library_limits_other_rules_and_alone_selects_all_of_it():
    trek = channel(plex={"library": "TV Shows"}, title_patterns=["star trek*"])
    assert rules.matches(trek, item())
    assert not rules.matches(trek, item(show="Cheers"))
    assert not rules.matches(trek, item(library="Movies"))
    everything = channel(plex={"library": "tv shows"})
    assert rules.matches(everything, item(show="Cheers"))
    assert not rules.matches(everything, item(library="Movies"))


@pytest.mark.req("REQ-005")
def test_title_patterns_are_case_insensitive_wildcards_on_show_or_movie_title():
    ch = channel(title_patterns=["*STAR TREK*"])
    assert rules.matches(ch, item(show="Star Trek: The Next Generation", title="Encounter"))
    assert rules.matches(ch, item(title="Star Trek II", media_type="movie"))
    assert not rules.matches(ch, item(show="Cheers", title="Star Trek night"))


@pytest.mark.req("REQ-005")
def test_exclude_patterns_and_excluded_titles_remove_matches():
    ch = channel(title_patterns=["star trek*"], exclude_title_patterns=["*voyager*"])
    assert not rules.matches(ch, item(show="Star Trek: Voyager"))
    assert rules.matches(ch, item(show="Star Trek: Enterprise"))
    assert not rules.matches(ch, item(show="Star Trek: Enterprise", title="Broken Bow"),
                             excluded_titles=["broken bow"])


@pytest.mark.req("REQ-005")
def test_folder_rule_matches_items_under_the_channel_folders():
    ch = channel(plex={"library": "TV Shows", "collection": "x"}, folders=["/media/shows/trek"])
    assert rules.matches(ch, item(show="Other"), local_path="/media/shows/trek/s01e01.mkv")
    assert not rules.matches(ch, item(show="Other"), local_path="/media/shows/trekkies/a.mkv")


@pytest.mark.req("REQ-005")
def test_folder_only_channels_take_nothing_from_plex():
    ch = channel(folders=["/media/shows/trek"])
    assert not rules.has_plex_rules(ch)
    assert not rules.matches(ch, item(), local_path="/media/shows/trek/a.mkv")


@pytest.mark.req("REQ-005", "REQ-025")
def test_migration_adds_rule_columns_to_media_items(tmp_path):
    path = tmp_path / "anjtv.db"
    db.migrate(path)
    with db.connect(path) as connection:
        columns = {row[1] for row in connection.execute("PRAGMA table_info(anjtv_media_items)")}
    assert {"media_type", "library", "tags"} <= columns
