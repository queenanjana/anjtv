"""The admin console at /admin: login, session cookie and the console pages (REQ-029).

Every /admin page needs a console session; without one it redirects to /admin/login. A
device token never opens the console. The console's own API calls use the same session
cookie, which `require_admin_key` accepts.
"""

from __future__ import annotations

from importlib import resources
from urllib.parse import quote

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from pydantic import BaseModel

from anjtv.admin import session
from anjtv.api.auth import admin_key_matches
from anjtv.api.problems import problem

STATIC = resources.files("anjtv.admin") / "static"
STATIC_FILES = {
    "pure-min.css",
    "admin.css",
    "admin.js",
    "channels.js",
    "content.js",
    "cue-points.js",
    "categories.js",
    "sync.js",
    "invites.js",
    "users.js",
}
NO_CACHE = {"Cache-Control": "no-cache"}

router = APIRouter(prefix="/admin")


class Login(BaseModel):
    admin_key: str


def _secure(request: Request) -> bool:
    # tailscale serve terminates HTTPS and forwards plain HTTP with X-Forwarded-Proto
    return (
        request.url.scheme == "https"
        or request.headers.get("x-forwarded-proto") == "https"
    )


def _page(name: str) -> HTMLResponse:
    return HTMLResponse((STATIC / name).read_text(encoding="utf-8"), headers=NO_CACHE)


@router.get("/static/{name}", include_in_schema=False)
def static_file(name: str) -> Response:
    if name not in STATIC_FILES:
        return problem(404)
    return FileResponse(str(STATIC / name), headers=NO_CACHE)


@router.get("/login", include_in_schema=False)
def login_page() -> HTMLResponse:
    return _page("login.html")


@router.post("/session", include_in_schema=False)
def login(request: Request, body: Login) -> Response:
    from fs42.fs42_server import (
        auth as fs42_auth,
    )  # reuse FS42's per-address failed-login limit

    if fs42_auth.login_blocked(request):
        return problem(429, "Too many failed attempts", "try again in a few minutes")
    if not admin_key_matches(body.admin_key):
        fs42_auth.record_login_failure(request)
        return problem(401, "Unauthorized", "that admin key is not right")
    fs42_auth.clear_login_failures(request)
    response = Response(status_code=204)
    response.set_cookie(
        session.COOKIE,
        session.new_session(),
        max_age=session.LIFETIME_S,
        httponly=True,
        secure=_secure(request),
        samesite="strict",
        path="/",
    )
    return response


@router.delete("/session", include_in_schema=False)
def logout() -> Response:
    response = Response(status_code=204)
    response.delete_cookie(session.COOKIE, path="/")
    return response


@router.get("", include_in_schema=False)
@router.get("/{page}", include_in_schema=False)
def console(request: Request, page: str = "channels") -> Response:
    if not session.is_valid(request.cookies.get(session.COOKIE)):
        target = quote(request.url.path, safe="")
        return RedirectResponse(f"/admin/login?next={target}", status_code=302)
    return _page("console.html")
