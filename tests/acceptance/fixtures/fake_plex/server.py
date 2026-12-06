"""Fake Plex Media Server for acceptance tests (REQ-005, REQ-006; SPEC-001).

Serves the few Plex JSON API calls anjtv uses from a JSON seed file, so the staging backend can
sync a known library without a Plex account. Standard library only; run it on the backend host:

    python3 server.py --seed seed.json --port 32499 --token-file /etc/anjtv/fake-plex.token

Seed format: {"libraries": [{"key", "title", "type": "show"|"movie", "items": [...]}]}. A show item
has "episodes" and may have "episodes_from": {"glob", "plex_prefix", "local_prefix"}, which adds
one episode per local file matching the glob (as Plex would see it, under plex_prefix).
"""
from __future__ import annotations

import argparse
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

    def __init__(self, seed: dict, keys: itertools.count):
        self.key, self.title, self.type = str(seed["key"]), seed["title"], seed["type"]
        self.rows: dict[int, list[dict]] = {TYPE_MOVIE: [], TYPE_SHOW: [], TYPE_EPISODE: []}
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


class FakePlex:
    def __init__(self, seed: dict):
        keys = itertools.count(1000)
        self.libraries = [Library(lib, keys) for lib in seed["libraries"]]

    def metadata(self, keys: set[str]) -> list[dict]:
        return [row for lib in self.libraries for rows in lib.rows.values() for row in rows
                if row["ratingKey"] in keys]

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
            body = plex.route(url.path, query)
            if body is None:
                return self._send(404, {"error": "not found"})
            self._send(200, {"MediaContainer": body})

        def _send(self, status: int, body: dict) -> None:
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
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
