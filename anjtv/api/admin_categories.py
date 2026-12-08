"""Category admin API (REQ-028): list, create and delete categories; assign them in bulk.

`GET/POST /v1/admin/categories`, `DELETE /v1/admin/categories/{category_name}` and
`POST /v1/admin/category-assignments`, all with the admin key.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from anjtv import db
from anjtv.api.auth import require_admin_key
from anjtv.api.problems import problem
from anjtv.categories import store

router = APIRouter(prefix="/v1/admin", dependencies=[Depends(require_admin_key)])


class NewCategory(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category_name: str


class Assignments(BaseModel):
    model_config = ConfigDict(extra="forbid")
    media_item_ids: list[int] = Field(max_length=10_000)
    add: list[str] = []
    remove: list[str] = []


def _refused(error: store.CategoryError) -> JSONResponse:
    errors = [{"field": error.field, "message": str(error)}] if error.field else []
    return problem(
        error.status, detail=str(error), extra={"errors": errors} if errors else None
    )


@router.get("/categories")
def list_categories() -> dict[str, Any]:
    with db.connect() as connection:
        return {"categories": [vars(c) for c in store.list_all(connection)]}


@router.post("/categories", status_code=201)
def create_category(body: NewCategory, response: Response) -> Any:
    try:
        with db.connect() as connection:
            created = store.create(connection, body.category_name)
    except store.CategoryError as error:
        return _refused(error)
    response.headers["Location"] = f"/v1/admin/categories/{created.category_name}"
    return vars(created)


@router.delete("/categories/{category_name}")
def delete_category(category_name: str) -> Any:
    try:
        with db.connect() as connection:
            store.delete(connection, category_name)
            affected = store.channels_using(connection, category_name)
    except store.CategoryError as error:
        return _refused(error)
    return {"category_name": category_name, "affected_channel_numbers": affected}


@router.post("/category-assignments")
def assign_categories(body: Assignments) -> Any:
    try:
        with db.connect() as connection:
            count = store.assign(connection, body.media_item_ids, body.add, body.remove)
    except store.CategoryError as error:
        return _refused(error)
    return {"media_item_count": count, "add": body.add, "remove": body.remove}
