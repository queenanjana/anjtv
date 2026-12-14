"""`/v1/users`: the admin lists and adds registered users (REQ-035)."""

from __future__ import annotations

import sqlite3
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, StringConstraints

from anjtv import db
from anjtv.access import users
from anjtv.api.auth import require_admin_key
from anjtv.api.problems import ProblemError

router = APIRouter(prefix="/v1/users", dependencies=[Depends(require_admin_key)])


class NewUser(BaseModel):
    email: Annotated[str, StringConstraints(strip_whitespace=True, max_length=320)]


def summary(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "user_id": row["user_id"],
        "email": row["email"],
        "created_at": row["created_at"],
    }


@router.get("")
def list_users() -> dict[str, Any]:
    with db.transaction() as connection:
        rows = users.list_all(connection)
    return {
        "users": [{**summary(row), "device_count": row["device_count"]} for row in rows]
    }


@router.post("", status_code=201)
def add_user(body: NewUser) -> dict[str, Any]:
    try:
        with db.transaction() as connection:
            row = users.add(connection, body.email)
    except users.UserError as exc:
        raise ProblemError(exc.status, exc.title, exc.detail) from exc
    return summary(row)
