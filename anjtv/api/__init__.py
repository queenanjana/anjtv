"""anjtv's `/v1` API on FS42's FastAPI app (REQ-004).

`install(app)` mounts every router in ROUTERS, registers the RFC 9457 error handlers and lets
`/v1/` and `/admin` past FS42's own auth middleware: anjtv checks device tokens and the admin
key itself, per route.
"""
from __future__ import annotations

from fastapi import FastAPI

from anjtv.api import plex_webhooks, problems, sync_runs

ROUTERS: list = [plex_webhooks.router, sync_runs.router]  # each module exposes `router`; add new ones here

ANJTV_PREFIXES = ("/v1/", "/admin")


def _exempt_from_fs42_auth() -> None:
    from fs42.fs42_server import auth as fs42_auth

    missing = tuple(p for p in ANJTV_PREFIXES if p not in fs42_auth.PUBLIC_PREFIXES)
    fs42_auth.PUBLIC_PREFIXES = fs42_auth.PUBLIC_PREFIXES + missing


def install(app: FastAPI) -> None:
    problems.install_handlers(app)
    for router in ROUTERS:
        app.include_router(router)
    _exempt_from_fs42_auth()
