"""`GET /v1/admin/media-items` (admin key): search and filter synced media, paged (REQ-029).

Filters: `query` (title or show), `show`, `year`, `collection`, `genre`, `category`,
`channel_number` (the items that channel's rules select), `cue_source` (one or more of
`chapters`, `black_silence`, `manual`, `none`, `not_scanned`, comma-separated; REQ-038) and
`scan_status` (`scanned` or `not_scanned`; SPEC-003 revision 4). `page` counts from 1; `page_size`
defaults to 50, at most 200.
"""

from __future__ import annotations

import os
import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, Query

from anjtv import db
from anjtv.api.auth import require_admin_key
from anjtv.api.problems import ProblemError
from anjtv.channels import store
from anjtv.channels.schema import Channel, ConfigError, commercial_types
from anjtv.plex import media_search

router = APIRouter(prefix="/v1/admin", dependencies=[Depends(require_admin_key)])


def _channel(connection: sqlite3.Connection, number: int) -> Channel:
    try:
        channels = store.load_channels(
            connection, commercial_types(os.environ.get("ANJTV_COMMERCIALS_DIR"))
        )
    except ConfigError as exc:
        raise ProblemError(
            409, "Line-up invalid", "fix the channel line-up first"
        ) from exc
    channel = next((c for c in channels if c.number == number), None)
    if channel is None:
        raise ProblemError(404, "Unknown channel", f"there is no channel {number}")
    return channel


def _cue_sources(raw: str | None) -> frozenset[str]:
    wanted = frozenset(v.strip() for v in (raw or "").split(",") if v.strip())
    unknown = sorted(wanted - set(media_search.CUE_SOURCES))
    if unknown:
        raise ProblemError(
            422,
            "Unknown cue source",
            f"cue_source must be one of {', '.join(media_search.CUE_SOURCES)}; got {', '.join(unknown)}",
        )
    return wanted


def _scan_status(raw: str | None) -> str | None:
    if not raw:
        return None
    if raw not in media_search.SCAN_STATUSES:
        raise ProblemError(
            422,
            "Unknown scan status",
            f"scan_status must be one of {', '.join(media_search.SCAN_STATUSES)}; got {raw}",
        )
    return raw


@router.get("/media-items")
def list_media_items(
    query: str | None = None,
    show: str | None = None,
    year: int | None = None,
    collection: str | None = None,
    genre: str | None = None,
    category: str | None = None,
    channel_number: int | None = None,
    cue_source: str | None = None,
    scan_status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
) -> dict[str, Any]:
    with db.connect() as connection:
        channel = (
            _channel(connection, channel_number) if channel_number is not None else None
        )
        filters = media_search.Filters(
            query=query or None,
            show=show or None,
            year=year,
            collection=collection or None,
            genre=genre or None,
            category=category or None,
            channel=channel,
            cue_sources=_cue_sources(cue_source),
            scan_status=_scan_status(scan_status),
        )
        return media_search.search(connection, filters, page, page_size)
