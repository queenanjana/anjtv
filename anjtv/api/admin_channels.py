"""Channel admin API (REQ-029, REQ-002, REQ-027): the line-up the console edits, and rebuilds.

`GET/POST /v1/admin/channels`, `PATCH/DELETE /v1/admin/channels/{channel_number}` and
`POST /v1/admin/rebuilds`, all with the admin key. Saves are validated like `config/anjtv.toml`;
a refused save changes nothing and its problem details list each field. Changes reach clients
on the next rebuild.
"""

from __future__ import annotations

import os
from typing import Any

from fastapi import APIRouter, Body, Depends, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict

from anjtv import db
from anjtv.admin import rebuilds
from anjtv.api.auth import require_admin_key
from anjtv.api.problems import problem
from anjtv.channels import editing, status, store
from anjtv.channels.schema import Channel, ConfigError, commercial_types

router = APIRouter(prefix="/v1/admin", dependencies=[Depends(require_admin_key)])
STATUS_FIELDS = ("is_on_air", "hidden", "off_air_reasons")


class RebuildRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    wait: bool = (
        False  # answer when the run has finished (200) instead of at once (202)
    )
    sync: bool = False  # sync from Plex first
    # REQ-032: "breaks" keeps the schedule and only re-points the filler in its breaks
    mode: rebuilds.Mode = "full"


def _types() -> set[str] | None:
    return commercial_types(os.environ.get("ANJTV_COMMERCIALS_DIR"))


def _invalid(error: ConfigError, status_code: int = 422) -> JSONResponse:
    errors = [
        {"field": editing.api_field(name), "message": text}
        for name, text in error.fields()
    ]
    duplicate = any(
        name == "number" and "duplicate" in text for name, text in error.fields()
    )
    return problem(
        409 if duplicate else status_code,
        "Invalid channel",
        "; ".join(error.problems),
        extra={"errors": errors},
    )


def _not_found(number: int) -> JSONResponse:
    return problem(404, "Unknown channel", f"there is no channel {number}")


def _shape(
    channel: Channel, stamps: dict[int, Any], built: dict[int, Any]
) -> dict[str, Any]:
    created, updated = stamps.get(channel.number, (None, None))
    last_build = built.get(channel.number, {})
    return {
        **editing.to_api(channel),
        "created_at": created,
        "updated_at": updated,
        **{k: last_build.get(k) for k in STATUS_FIELDS},
    }


def _api_body(body: dict[str, Any]) -> dict[str, Any] | JSONResponse:
    if "number" in body:
        return problem(
            422,
            "Invalid channel",
            "use channel_number, not number",
            extra={"errors": [{"field": "number", "message": "use channel_number"}]},
        )
    return body


@router.get("/channels")
def list_channels() -> Any:
    built = {s["channel_number"]: s for s in status.load()}
    with db.connect() as connection:
        try:
            channels = store.load_channels(
                connection, editing.types_for_reading(connection, _types())
            )
        except ConfigError as error:
            return _invalid(error, 500)
        stamps = store.timestamps(connection)
    return {"channels": [_shape(c, stamps, built) for c in channels]}


@router.post("/channels", status_code=201)
def add_channel(response: Response, body: dict[str, Any] = Body(...)) -> Any:
    checked = _api_body(body)
    if isinstance(checked, JSONResponse):
        return checked
    try:
        with db.connect() as connection:
            channel = editing.add(connection, checked, _types())
            stamps = store.timestamps(connection)
    except ConfigError as error:
        return _invalid(error)
    response.headers["Location"] = f"/v1/admin/channels/{channel.number}"
    return _shape(channel, stamps, {})


@router.patch("/channels/{channel_number}")
def update_channel(channel_number: int, body: dict[str, Any] = Body(...)) -> Any:
    checked = _api_body(body)
    if isinstance(checked, JSONResponse):
        return checked
    try:
        with db.connect() as connection:
            channel = editing.update(connection, channel_number, checked, _types())
            stamps = store.timestamps(connection)
    except editing.NotFound:
        return _not_found(channel_number)
    except ConfigError as error:
        return _invalid(error)
    built = {s["channel_number"]: s for s in status.load()}
    return _shape(channel, stamps, built)


@router.delete("/channels/{channel_number}", status_code=204, response_class=Response)
def delete_channel(channel_number: int) -> Response:
    try:
        with db.connect() as connection:
            editing.delete(connection, channel_number)
    except editing.NotFound:
        return _not_found(channel_number)
    return Response(status_code=204)


@router.post("/rebuilds")
def start_rebuild(body: RebuildRequest | None = None) -> Any:
    request = body or RebuildRequest()
    if request.mode in ("breaks", "cues") and request.sync:
        return problem(
            422,
            "Invalid rebuild",
            f"mode {request.mode} keeps the schedule, so it can't also sync from Plex",
        )
    if request.wait:
        rebuilds.run(with_sync=request.sync, mode=request.mode)
        return rebuilds.latest()
    if request.mode in ("breaks", "cues"):
        rebuilds.start(mode=request.mode)
    else:
        rebuilds.start(with_sync=request.sync)
    return JSONResponse(
        {"status": "started", "sync": request.sync, "mode": request.mode},
        status_code=202,
        headers={"Location": "/v1/sync-runs/latest"},
    )
