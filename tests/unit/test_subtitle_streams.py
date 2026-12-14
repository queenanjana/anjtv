"""[REQ-041][SPEC-006] Plex subtitle streams: English filter and the per-item rows the sync keeps."""

import pytest

from anjtv import db
from anjtv.plex import media_items, subtitles
from anjtv.plex.subtitles import SubtitleStream

pytestmark = [pytest.mark.req("REQ-041"), pytest.mark.spec("SPEC-006")]


def _metadata(*streams):
    return {"Media": [{"Part": [{"file": "/data/a.mkv", "Stream": list(streams)}]}]}


def _stream(stream_id, codec="srt", language="eng", key=True, stream_type=3, **extra):
    stream = {
        "id": stream_id,
        "streamType": stream_type,
        "codec": codec,
        "languageCode": language,
        **extra,
    }
    if key:
        stream["key"] = f"/library/streams/{stream_id}"
    return stream


def test_keeps_english_external_text_subtitles():
    found = subtitles.english_streams(
        _metadata(_stream(1), _stream(2, codec="ass"), _stream(3, codec="webvtt"))
    )
    assert found == (
        SubtitleStream("1", "srt"),
        SubtitleStream("2", "ass"),
        SubtitleStream("3", "vtt"),
    )


@pytest.mark.parametrize(
    "stream",
    [
        _stream(1, key=False),  # inside the file: the TV reads it itself
        _stream(2, language="fre"),
        _stream(3, language=None),  # untagged isn't English
        _stream(4, codec="pgs"),  # image subtitles can't be side-loaded
        _stream(5, stream_type=2),  # an audio stream
    ],
)
def test_ignores_other_streams(stream):
    assert subtitles.english_streams(_metadata(stream)) == ()


def test_language_tag_counts_as_english():
    found = subtitles.english_streams(
        _metadata(_stream(7, language=None, languageTag="en-US"))
    )
    assert found == (SubtitleStream("7", "srt"),)


def test_no_media_no_streams():
    assert subtitles.english_streams({"ratingKey": "1", "title": "x"}) == ()


def _item(key, path):
    return media_items.MediaItem(
        rating_key=key,
        media_type="episode",
        library="TV",
        title=f"Ep {key}",
        show_title="Show",
        season_number=1,
        episode_number=1,
        year=None,
        summary="",
        duration_ms=1000,
        local_path=path,
    )


@pytest.fixture
def connection(tmp_path, monkeypatch):
    monkeypatch.setenv("ANJTV_DB_PATH", str(tmp_path / "anjtv.db"))
    db.migrate()
    with db.connect() as conn:
        media_items.replace_all(
            conn,
            [
                _item("10", str(tmp_path / "a.mkv")),
                _item("11", str(tmp_path / "b.mkv")),
            ],
        )
        yield conn


def _rows(conn):
    return conn.execute(
        "SELECT m.plex_rating_key, s.plex_stream_id, s.format, s.subtitle_id FROM anjtv_subtitle_streams s "
        "JOIN anjtv_media_items m USING (media_item_id) ORDER BY 1, 2"
    ).fetchall()


def test_sync_records_streams_per_item(connection):
    subtitles.replace_all(
        connection, {"10": (SubtitleStream("1", "srt"), SubtitleStream("2", "vtt"))}
    )
    assert [tuple(r)[:3] for r in _rows(connection)] == [
        ("10", "1", "srt"),
        ("10", "2", "vtt"),
    ]


def test_next_sync_follows_plex_and_keeps_ids(connection):
    subtitles.replace_all(
        connection, {"10": (SubtitleStream("1", "srt"), SubtitleStream("2", "vtt"))}
    )
    kept_id = _rows(connection)[0][3]
    subtitles.replace_all(
        connection,
        {"10": (SubtitleStream("1", "srt"),), "11": (SubtitleStream("9", "ass"),)},
    )
    rows = _rows(connection)
    assert [tuple(r)[:3] for r in rows] == [("10", "1", "srt"), ("11", "9", "ass")]
    assert rows[0][3] == kept_id  # a TV holding this URL keeps getting it


def test_dropped_item_drops_its_streams(connection, tmp_path):
    subtitles.replace_all(connection, {"11": (SubtitleStream("9", "ass"),)})
    media_items.replace_all(connection, [_item("10", str(tmp_path / "a.mkv"))])
    assert _rows(connection) == []


def test_lookup_by_path_lists_urls(connection, tmp_path):
    subtitles.replace_all(connection, {"10": (SubtitleStream("1", "srt"),)})
    lookup = subtitles.by_path_lookup(connection)
    (listed,) = lookup(str(tmp_path / "a.mkv"))
    assert listed["language"] == "en" and listed["format"] == "srt"
    assert listed["url"].startswith("/v1/subtitles/")
    assert subtitles.find(connection, int(listed["url"].rsplit("/", 1)[1])) == (
        "1",
        "srt",
    )
    assert lookup(str(tmp_path / "b.mkv")) == []
    assert subtitles.find(connection, 999999) is None
