"""Fake Plex Media Server for acceptance tests (REQ-005, REQ-006; SPEC-001).

Serves the few Plex JSON API calls anjtv uses from a JSON seed file, so the staging backend can
sync a known library without a Plex account. Standard library only; run it on the backend host:

    python3 server.py --seed seed.json --port 32499 --token-file /etc/anjtv/fake-plex.token

Seed format: {"libraries": [{"key", "title", "type": "show"|"movie", "items": [...]}]}. A show item
has "episodes" and may have "episodes_from": {"glob", "plex_prefix", "local_prefix"}, which adds
one episode per local file matching the glob (as Plex would see it, under plex_prefix).

An episode may list "subtitles": [{"language": "eng", "codec": "srt", "file": local path}] (an
external subtitle, served at /library/streams/{id}) or {..., "embedded": true} (inside the file,
no key). Like Plex, only full metadata (/library/metadata/...) shows them as `Stream` entries, not
the library lists (REQ-041; SPEC-006).
"""
from __future__ import annotations

import argparse
import copy
import glob
import hmac
import itertools
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

TYPE_MOVIE, TYPE_SHOW, TYPE_EPISODE = 1, 2, 4
TAG_FIELDS = ("Collection", "Label", "Genre")


def _media(path: str) -> list[dict]:
    return [{"Part": [{"file": path}]}]


def _tags(values: list[str]) -> list[dict]:
    return [{"tag": v} for v in values]


class Library:
    """A seed library flattened into Plex-shaped rows: shows, episodes and movies."""

    def __init__(self, seed: dict, keys: itertools.count, stream_files: dict[str, str],
                 stream_ids: itertools.count):
        self.key, self.title, self.type = str(seed["key"]), seed["title"], seed["type"]
        self.rows: dict[int, list[dict]] = {TYPE_MOVIE: [], TYPE_SHOW: [], TYPE_EPISODE: []}
        self.streams: dict[str, list[dict]] = {}  # by rating key, for full metadata only
        self._stream_files, self._stream_ids = stream_files, stream_ids
        for item in seed.get("items", []):
            if self.type == "movie":
                self.rows[TYPE_MOVIE].append(self._row(item, keys, file=item.get("file")))
            else:
                self._add_show(item, keys)

    @staticmethod
    def _row(item: dict, keys: itertools.count, file: str | None = None, **extra) -> dict:
        row = {"ratingKey": str(item.get("ratingKey") or next(keys)), "title": item["title"], **extra}
        for name in ("year", "summary", "duration"):
            if name in item:
                row[name] = item[name]
        for name in TAG_FIELDS:
            if item.get(name.lower() + "s"):
                row[name] = _tags(item[name.lower() + "s"])
        if file:
            row["Media"] = _media(file)
        return row

    def _add_show(self, show: dict, keys: itertools.count) -> None:
        row = self._row(show, keys)
        self.rows[TYPE_SHOW].append(row)
        episodes = list(show.get("episodes", []))
        source = show.get("episodes_from")
        if source:
            for number, path in enumerate(sorted(glob.glob(source["glob"])), start=len(episodes) + 1):
                plex_path = source["plex_prefix"] + path[len(source["local_prefix"]):]
                episodes.append({"title": f"{show['title']} {number}", "season": 1, "episode": number,
                                 "duration": source.get("duration", 1_320_000), "file": plex_path})
        for episode in episodes:
            self.rows[TYPE_EPISODE].append(self._row(
                {"summary": f"An episode of {show['title']}.", "year": show.get("year"), **episode},
                keys, file=episode.get("file"), grandparentRatingKey=row["ratingKey"],
                grandparentTitle=show["title"], parentIndex=episode.get("season", 1),
                index=episode.get("episode", 1)))
            if episode.get("subtitles"):
                self.streams[self.rows[TYPE_EPISODE][-1]["ratingKey"]] = [
                    self._stream(s) for s in episode["subtitles"]]

    def _stream(self, subtitle: dict) -> dict:
        stream_id = str(next(self._stream_ids))  # own numbering, so rating keys don't shift
        stream = {"id": int(stream_id), "streamType": 3, "codec": subtitle["codec"],
                  "languageCode": subtitle["language"]}
        if not subtitle.get("embedded"):
            stream["key"] = f"/library/streams/{stream_id}"
            self._stream_files[stream_id] = subtitle["file"]
        return stream


class FakePlex:
    def __init__(self, seed: dict):
        keys = itertools.count(1000)
        self.stream_files: dict[str, str] = {}
        stream_ids = itertools.count(9000)
        self.libraries = [Library(lib, keys, self.stream_files, stream_ids) for lib in seed["libraries"]]

    def metadata(self, keys: set[str]) -> list[dict]:
        found = []
        for lib in self.libraries:
            for rows in lib.rows.values():
                for row in rows:
                    if row["ratingKey"] not in keys:
                        continue
                    streams = lib.streams.get(row["ratingKey"])
                    if streams and row.get("Media"):
                        row = copy.deepcopy(row)
                        row["Media"][0]["Part"][0]["Stream"] = streams
                    found.append(row)
        return found

    def stream(self, stream_id: str) -> bytes | None:
        """An external subtitle's file, as Plex serves it; None if unknown or missing."""
        path = self.stream_files.get(stream_id)
        try:
            return Path(path).read_bytes() if path else None
        except OSError:
            return None

    def route(self, path: str, query: dict[str, list[str]]) -> dict | None:
        if path == "/library/sections":
            return {"Directory": [{"key": lib.key, "title": lib.title, "type": lib.type}
                                  for lib in self.libraries]}
        match = re.fullmatch(r"/library/sections/([^/]+)/all", path)
        if match:
            lib = next((lib for lib in self.libraries if lib.key == match[1]), None)
            if lib is None:
                return None
            rows = lib.rows.get(int(query.get("type", ["0"])[0]), [])
            start = int(query.get("X-Plex-Container-Start", ["0"])[0])
            size = int(query.get("X-Plex-Container-Size", [str(len(rows))])[0])
            page = rows[start:start + size]
            return {"totalSize": len(rows), "size": len(page), "Metadata": page}
        match = re.fullmatch(r"/library/metadata/([^/]+)", path)
        if match:
            return {"Metadata": self.metadata(set(match[1].split(",")))}
        return None


def make_handler(plex: FakePlex, token: str):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 (http.server's naming)
            url = urlsplit(self.path)
            query = parse_qs(url.query)
            given = self.headers.get("X-Plex-Token") or query.get("X-Plex-Token", [""])[0]
            if not hmac.compare_digest(given.encode(), token.encode()):
                return self._send(401, {"error": "unauthorized"})
            match = re.fullmatch(r"/library/streams/([0-9]+)", url.path)
            if match:
                data = plex.stream(match[1])
                if data is None:
                    return self._send(404, {"error": "not found"})
                return self._send_bytes(200, data, "text/plain; charset=utf-8")
            body = plex.route(url.path, query)
            if body is None:
                return self._send(404, {"error": "not found"})
            self._send(200, {"MediaContainer": body})

        def _send(self, status: int, body: dict) -> None:
            self._send_bytes(status, json.dumps(body).encode(), "application/json")

        def _send_bytes(self, status: int, data: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):  # keep test output quiet
            pass

    return Handler


def serve(seed: dict, token: str, host: str = "127.0.0.1", port: int = 0) -> ThreadingHTTPServer:
    """A server ready for serve_forever(); port 0 picks a free one (server.server_port)."""
    return ThreadingHTTPServer((host, port), make_handler(FakePlex(seed), token))


def main() -> None:
    parser = argparse.ArgumentParser(description="fake Plex server for anjtv acceptance tests")
    parser.add_argument("--seed", type=Path, required=True)
    parser.add_argument("--token-file", type=Path, required=True)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=32499)
    args = parser.parse_args()
    seed = json.loads(args.seed.read_text(encoding="utf-8"))
    serve(seed, args.token_file.read_text(encoding="utf-8").strip(), args.host, args.port).serve_forever()


if __name__ == "__main__":
    main()
