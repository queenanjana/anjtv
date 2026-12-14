"""anjtv's `/v1` API on FS42's FastAPI app (REQ-004).

`install(app)` mounts every router in ROUTERS, registers the RFC 9457 error handlers and lets
`/v1/` and `/admin` (the console, `/admin/…`) past FS42's own auth middleware: anjtv checks
device tokens, the admin key and the console session itself, per route.
"""

from __future__ import annotations

from fastapi import APIRouter, FastAPI

from anjtv.api import (
    admin_categories,
    admin_channels,
    admin_commercials,
    admin_console,
    admin_cue_points,
    admin_cue_scan_settings,
    admin_media_items,
    channels,
    code_requests,
    device_pairings,
    devices,
    guide,
    invites,
    me,
    media,
    now_playing,
    plex_webhooks,
    problems,
    subtitles,
    sync_runs,
    users,
)

# each module exposes `router`; add new ones here
ROUTERS: list[APIRouter] = [
    plex_webhooks.router,
    sync_runs.router,
    device_pairings.router,
    channels.router,
    now_playing.router,
    devices.router,
    media.router,
    subtitles.router,
    admin_console.router,
    guide.router,
    admin_categories.router,
    admin_channels.router,
    admin_media_items.router,
    admin_cue_points.router,
    admin_cue_scan_settings.router,
    admin_commercials.router,
    invites.router,
    invites.redemptions,
    users.router,
    code_requests.router,
    me.router,
]

# trailing slashes, so look-alikes such as /admin.html or /v1x stay behind FS42's auth
ANJTV_PREFIXES = ("/v1/", "/admin/")
ANJTV_PATHS = {"/admin"}


def _exempt_from_fs42_auth() -> None:
    from fs42.fs42_server import auth as fs42_auth

    missing = tuple(p for p in ANJTV_PREFIXES if p not in fs42_auth.PUBLIC_PREFIXES)
    fs42_auth.PUBLIC_PREFIXES = fs42_auth.PUBLIC_PREFIXES + missing  # type: ignore[assignment]  # FS42 declares a one-item tuple
    fs42_auth.PUBLIC_PATHS |= ANJTV_PATHS


def install(app: FastAPI) -> None:
    problems.install_handlers(app)
    for router in ROUTERS:
        app.include_router(router)
    _exempt_from_fs42_auth()
