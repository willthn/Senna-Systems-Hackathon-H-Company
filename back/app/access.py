"""Access: one shared login protecting the API of a hosted Senna.

Active only when `DEMO_LOGIN_EMAIL` and `DEMO_LOGIN_PASSWORD` are both set; otherwise `install()` does
nothing (local development and the tests stay open, `/api/me` does not exist).

When active:
- `POST /api/login {email, password}` checks the pair in constant time and sets the `senna_session`
  cookie (HttpOnly, SameSite=Lax, Secure behind https, 12 h). Five failed attempts per minute per
  client IP, then `429`. `POST /api/logout` clears it. `GET /api/me` answers `{"signedIn": bool}`
  (the cockpit's login page uses it to know that the back protects the API).
- every other route needs the cookie: `401` for HTTP, and for the WebSocket handshake the socket is
  accepted then closed with code 4401 (a browser cannot read the code of a refused handshake).
  Left open: `/api/health` (Railway healthcheck), the three routes above, `/audio/*` and the files of
  the cockpit (every `GET`/`HEAD` outside `/api`, `/ws`, `/sim`, `/docs`, `/redoc`, `/openapi.json`).
- the fake décors of `MODE=simule|rejeu` (`/sim/*`) are called by the back itself over loopback: that
  traffic (a loopback client, no `X-Forwarded-For`) is let through, a proxied request never is.

The session token is `<expiry>.<nonce>.<hmac>`, signed with a key derived from `SESSION_SECRET` and the
login pair (changing either invalidates every session). Without `SESSION_SECRET` a random secret is drawn
at start: sessions then end with the process, which also resets the incident state anyway. Credentials
are never logged.
"""

import hashlib
import hmac
import logging
import os
import secrets
import time
from collections import deque

from fastapi import FastAPI
from starlette.requests import HTTPConnection, Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

logger = logging.getLogger(__name__)

COOKIE_NAME = "senna_session"
SESSION_TTL_S = 12 * 3600
WS_UNAUTHORIZED_CODE = 4401
LOGIN_FAILURES_MAX = 5
LOGIN_WINDOW_S = 60

# Open whatever the method.
PUBLIC_PATHS = frozenset({"/api/health", "/api/login", "/api/logout", "/api/me"})
PUBLIC_PREFIXES = ("/audio/",)
# Never open, even for a GET: the cockpit files are the only other thing served without the cookie.
PRIVATE_PREFIXES = ("/api", "/ws", "/sim", "/docs", "/redoc", "/openapi.json")


def _digest(value: str) -> bytes:
    return hashlib.sha256(value.encode("utf-8")).digest()


def _matches(prefixes: tuple[str, ...], path: str) -> bool:
    return any(path == p.rstrip("/") or path.startswith(p.rstrip("/") + "/") for p in prefixes)


def client_ip(conn: HTTPConnection) -> str:
    """The caller's address: the last X-Forwarded-For entry (the one the platform proxy appended), else the peer."""
    forwarded = conn.headers.get("x-forwarded-for", "")
    last = forwarded.split(",")[-1].strip() if forwarded else ""
    if last:
        return last
    return conn.client.host if conn.client else "unknown"


def _is_loopback_call(conn: HTTPConnection) -> bool:
    """The back talking to its own fake décors: a loopback peer that no proxy forwarded."""
    host = conn.client.host if conn.client else ""
    return host in ("127.0.0.1", "::1", "localhost") and "x-forwarded-for" not in conn.headers


class Guard:
    """Credentials, session tokens and the failed-login counter of one app."""

    def __init__(self, email: str, password: str, secret: str | None = None):
        self._email = _digest(email.strip().lower())
        self._password = _digest(password)
        base = (secret or "").encode("utf-8") or secrets.token_bytes(32)
        # The login pair is part of the key: changing it logs everybody out.
        self._key = hashlib.sha256(base + b"\0" + self._email + b"\0" + self._password).digest()
        self._revoked: dict[str, float] = {}
        self._failures: dict[str, deque[float]] = {}
        self.clock = time.time  # tests replace it

    # ---- credentials
    def credentials_ok(self, email: str, password: str) -> bool:
        # Both comparisons always run (no early exit), each over fixed-size digests.
        email_ok = hmac.compare_digest(_digest(email.strip().lower()), self._email)
        password_ok = hmac.compare_digest(_digest(password), self._password)
        return email_ok and password_ok

    # ---- session tokens
    def _sign(self, payload: str) -> str:
        return hmac.new(self._key, payload.encode("ascii"), hashlib.sha256).hexdigest()

    def issue_token(self) -> str:
        payload = f"{int(self.clock()) + SESSION_TTL_S}.{secrets.token_hex(8)}"
        return f"{payload}.{self._sign(payload)}"

    def token_valid(self, token: str | None) -> bool:
        if not token:
            return False
        try:
            expiry, nonce, signature = token.split(".")
            payload = f"{expiry}.{nonce}"
            if not hmac.compare_digest(signature, self._sign(payload)):
                return False
            return int(expiry) > self.clock() and nonce not in self._revoked
        except (ValueError, UnicodeEncodeError):
            return False

    def revoke(self, token: str | None) -> None:
        """Logout: the token stops working before its expiry (kept until then)."""
        if not self.token_valid(token):
            return
        expiry, nonce, _ = token.split(".")  # type: ignore[union-attr]
        now = self.clock()
        self._revoked = {n: e for n, e in self._revoked.items() if e > now}
        self._revoked[nonce] = float(expiry)

    def signed_in(self, conn: HTTPConnection) -> bool:
        return self.token_valid(conn.cookies.get(COOKIE_NAME))

    # ---- failed-login rate limit (in memory, per IP)
    def _recent_failures(self, ip: str) -> deque[float]:
        now = self.clock()
        window = self._failures.setdefault(ip, deque())
        while window and now - window[0] >= LOGIN_WINDOW_S:
            window.popleft()
        if not window:
            self._failures.pop(ip, None)
        return window

    def retry_after(self, ip: str) -> int:
        """Seconds to wait when `ip` is locked out, else 0."""
        window = self._recent_failures(ip)
        if len(window) < LOGIN_FAILURES_MAX:
            return 0
        return max(1, int(LOGIN_WINDOW_S - (self.clock() - window[0])) + 1)

    def record_failure(self, ip: str) -> None:
        if len(self._failures) > 10_000:  # a flood of addresses must not grow the memory forever
            self._failures.clear()
        self._failures.setdefault(ip, deque()).append(self.clock())

    # ---- which requests need the cookie
    def is_public(self, scope: Scope, conn: HTTPConnection) -> bool:
        path = scope["path"]
        if path in PUBLIC_PATHS or _matches(PUBLIC_PREFIXES, path):
            return True
        if _matches(("/sim",), path) and _is_loopback_call(conn):
            return True
        if scope["type"] == "http" and scope["method"] in ("GET", "HEAD") and not _matches(PRIVATE_PREFIXES, path):
            return True  # the cockpit's own files
        return False


class AccessMiddleware:
    """Pure ASGI (HTTP and WebSocket): lets a request through only when it is public or carries the cookie."""

    def __init__(self, app: ASGIApp, guard: Guard):
        self.app = app
        self.guard = guard

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        conn = HTTPConnection(scope)
        if self.guard.is_public(scope, conn) or self.guard.signed_in(conn):
            await self.app(scope, receive, send)
            return
        if scope["type"] == "http":
            response = JSONResponse({"detail": "Sign in required"}, status_code=401)
            await response(scope, receive, send)
            return
        await receive()  # websocket.connect
        await send({"type": "websocket.accept"})
        await send({"type": "websocket.close", "code": WS_UNAUTHORIZED_CODE, "reason": "Sign in required"})


def _is_https(request: Request) -> bool:
    proto = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    return (proto or request.url.scheme) == "https"


def add_routes(app: FastAPI, guard: Guard) -> None:
    @app.post("/api/login")
    async def login(request: Request):
        ip = client_ip(request)
        wait = guard.retry_after(ip)
        if wait:
            return JSONResponse(
                {"signedIn": False, "error": "Too many attempts, try again in a minute."},
                status_code=429,
                headers={"Retry-After": str(wait)},
            )
        try:
            body = await request.json()
            email, password = body["email"], body["password"]
            if not isinstance(email, str) or not isinstance(password, str):
                raise TypeError
        except (ValueError, KeyError, TypeError):
            return JSONResponse({"signedIn": False, "error": "Email and password are required."}, status_code=400)
        if not guard.credentials_ok(email, password):
            guard.record_failure(ip)
            logger.warning("failed login from %s", ip)  # the address only, never what was typed
            return JSONResponse({"signedIn": False, "error": "Wrong email or password."}, status_code=401)
        response = JSONResponse({"signedIn": True})
        response.set_cookie(
            COOKIE_NAME,
            guard.issue_token(),
            max_age=SESSION_TTL_S,
            httponly=True,
            samesite="lax",
            secure=_is_https(request),
            path="/",
        )
        return response

    @app.post("/api/logout")
    async def logout(request: Request):
        guard.revoke(request.cookies.get(COOKIE_NAME))
        response = JSONResponse({"signedIn": False})
        response.delete_cookie(COOKIE_NAME, path="/", httponly=True, samesite="lax", secure=_is_https(request))
        return response

    @app.get("/api/me")
    async def me(request: Request):
        return {"signedIn": guard.signed_in(request)}


def install(app: FastAPI, email: str | None = None, password: str | None = None, secret: str | None = None) -> bool:
    """Protect `app` when a login is configured (arguments, else the environment). Returns whether it did.

    Call it before the other middleware are added, so CORS stays the outermost layer.
    """
    email = os.environ.get("DEMO_LOGIN_EMAIL", "") if email is None else email
    password = os.environ.get("DEMO_LOGIN_PASSWORD", "") if password is None else password
    if not email.strip() or not password:
        return False
    secret = os.environ.get("SESSION_SECRET", "") if secret is None else secret
    if not secret:
        logger.warning("SESSION_SECRET is not set: sessions end whenever the service restarts")
    guard = Guard(email, password, secret)
    add_routes(app, guard)
    app.add_middleware(AccessMiddleware, guard=guard)
    logger.info("login protection is on")
    return True
