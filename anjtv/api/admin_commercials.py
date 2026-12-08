"""`GET /v1/admin/commercial-types` (admin key): commercial types and file counts (REQ-029, REQ-009).

Read-only in v1: files are managed on disk under `ANJTV_COMMERCIALS_DIR`, one subfolder per type.
Each type also lists the channels that use it (`commercials = true` uses every type).
"""

from __future__ import annotations

import os
from typing import Any

from fastapi import APIRouter, Depends

from anjtv import db
from anjtv.api.auth import require_admin_key
from anjtv.channels import commercials, editing, store
from anjtv.channels.schema import ConfigError

router = APIRouter(prefix="/v1/admin", dependencies=[Depends(require_admin_key)])


@router.get("/commercial-types")
def list_commercial_types() -> dict[str, Any]:
    folder = os.environ.get("ANJTV_COMMERCIALS_DIR") or None
    types = commercials.library(folder)
    with db.connect() as connection:
        try:
            channels = store.load_channels(
                connection, editing.types_for_reading(connection, set(types))
            )
        except ConfigError:
            channels = []
    used_by = {
        name: [c.number for c in channels if name in commercials.weights(c, types)]
        for name in types
    }
    return {
        "commercials_dir": folder,
        "commercial_types": [
            {
                "type_name": name,
                "file_count": len(files),
                "channel_numbers": used_by[name],
            }
            for name, files in types.items()
        ],
    }
