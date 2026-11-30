"""Hosting: serve the built cockpit (front/dist) from the back, on the same origin.

One service on one https address: the API, the WebSocket and the cockpit share an origin, so the
browser needs no CORS and the login cookie just works.

`install(app)` is a no-op unless the built front exists (`FRONT_DIST`, default `front/dist` at the
repo root), so local development (Vite on its own port) is unchanged.

The cockpit is served by the router's *default* handler (what runs when no route matches), not by a
catch-all route: every route and mount of the app wins, whatever order modules register them in, so
`/api/*`, `/ws`, `/audio/*` and `/sim/*` can never be shadowed. Inside the default handler, only
`GET`/`HEAD` of a path that is not reserved reach the cockpit:

- a file that exists in the built folder is served as is (`/assets/*` is hashed: cached for a year);
- a path without a file extension (`/guide`, any client-side route) gets `index.html` (SPA fallback);
- everything else (unknown `/api/...`, a missing `.js`, a POST) keeps the normal JSON 404.
"""

import logging
import os
from pathlib import Path

from fastapi import FastAPI
from starlette.responses import FileResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from .config import REPO_ROOT

logger = logging.getLogger(__name__)

# Paths that belong to the back: never answered with the cockpit, an unknown one stays a 404.
RESERVED_PREFIXES = ("/api", "/ws", "/audio", "/sim", "/docs", "/redoc", "/openapi.json")


def dist_dir() -> Path | None:
    """The built cockpit folder (`FRONT_DIST`, else `<repo>/front/dist`) when it holds an index.html."""
    raw = os.environ.get("FRONT_DIST", "").strip()
    path = Path(raw).expanduser() if raw else REPO_ROOT / "front" / "dist"
    return path.resolve() if (path / "index.html").is_file() else None


def cors_origins() -> list[str]:
    """Extra allowed origins from `CORS_ORIGINS` (comma separated). Same-origin needs none."""
    raw = os.environ.get("CORS_ORIGINS", "")
    return [item.strip().rstrip("/") for item in raw.split(",") if item.strip()]


def is_reserved(path: str) -> bool:
    return any(path == prefix or path.startswith(prefix + "/") for prefix in RESERVED_PREFIXES)


def _file_for(dist: Path, path: str) -> Path | None:
    """The existing file of the built folder behind a URL path; None if absent or outside of it."""
    relative = path.lstrip("/")
    if not relative:
        return None
    try:
        candidate = (dist / relative).resolve()
        candidate.relative_to(dist)  # raises ValueError when the path climbs out of dist
    except (ValueError, OSError):
        return None
    return candidate if candidate.is_file() else None


def _file_response(path: Path, *, immutable: bool) -> FileResponse:
    cache = "public, max-age=31536000, immutable" if immutable else "no-cache"
    return FileResponse(path, headers={"Cache-Control": cache})


def make_fallback(dist: Path, not_found: ASGIApp) -> ASGIApp:
    """The router default: the cockpit for the paths that are neither a route nor reserved."""
    index = dist / "index.html"

    async def fallback(scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] not in ("GET", "HEAD"):
            await not_found(scope, receive, send)
            return
        path = scope["path"]
        if is_reserved(path):
            await not_found(scope, receive, send)
            return
        if path in ("/", "/index.html"):
            response = _file_response(index, immutable=False)
        elif (file := _file_for(dist, path)) is not None:
            response = _file_response(file, immutable=path.startswith("/assets/"))
        elif "." in path.rsplit("/", 1)[-1]:
            await not_found(scope, receive, send)  # looks like a file, and it is not there
            return
        else:
            response = _file_response(index, immutable=False)  # client-side route
        await response(scope, receive, send)

    return fallback


def install(app: FastAPI, dist: Path | None = None) -> bool:
    """Serve the built cockpit from `app`. Returns False (and does nothing) without a built front."""
    dist = dist.resolve() if dist is not None else dist_dir()
    if dist is None or not (dist / "index.html").is_file():
        return False
    app.router.default = make_fallback(dist, app.router.default)
    logger.info("serving the cockpit from %s", dist)
    return True
