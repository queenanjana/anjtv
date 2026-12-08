"""`GET /v1/channels`: the channel line-up for the TV app (REQ-012)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from anjtv.api.auth import require_device
from anjtv.channels import status

router = APIRouter(prefix="/v1/channels", dependencies=[Depends(require_device)])


@router.get("")
def list_channels() -> dict[str, Any]:
    return {
        "channels": [
            {
                "channel_number": s["channel_number"],
                "name": s["name"],
                "is_on_air": s["is_on_air"],
            }
            for s in status.visible()
        ]
    }
