#!/usr/bin/env python3
"""Smoke test of a hosted Senna (Railway or local). Standard library only: runs with any Python 3.9+.

    python back/tools/smoke_hosted.py https://senna.example.app [--email jury@x.com --password '...']
                                      [--expect-mode reel|simule|rejeu] [--skip-gladia]

It checks the health route (and the mode), the cockpit at / and /guide, the login (when the back is
protected), the /ws handshake, GET /api/demo/status, a call audio file, the décors the back sees, and
that POST /api/gladia/session answers. It prints a PASS / WARN / FAIL table and exits 1 on any FAIL.

READ-ONLY on Senna and on the décors: it never starts the demo, never sends a command, never resets.
Two side effects, both harmless: one Gladia session is created and left unused (skip it with
--skip-gladia), and one wrong-password attempt counts toward the login rate limit (5 per minute and IP).
Nothing secret is printed: no password, no cookie, no Gladia URL.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import http.cookiejar
import json
import os
import socket
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
PASS, WARN, FAIL, SKIP = "PASS", "WARN", "FAIL", "SKIP"


class Site:
    """HTTP client with a cookie jar, bound to one base URL."""

    def __init__(self, base: str, timeout: float):
        self.base = base.rstrip("/")
        self.timeout = timeout
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def request(self, method: str, path: str, body: dict | None = None):
        data = json.dumps(body).encode() if body is not None else None
        headers = {"Content-Type": "application/json"} if body is not None else {}
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        try:
            with self.opener.open(req, timeout=self.timeout) as res:
                return res.status, {k.lower(): v for k, v in res.headers.items()}, res.read()
        except urllib.error.HTTPError as err:
            return err.code, {k.lower(): v for k, v in err.headers.items()}, err.read()

    def json(self, method: str, path: str, body: dict | None = None):
        status, headers, raw = self.request(method, path, body)
        try:
            return status, json.loads(raw or b"null")
        except ValueError:
            return status, None

    def cookie_header(self) -> str:
        return "; ".join(f"{c.name}={c.value}" for c in self.jar)

    def websocket(self, path: str = "/ws"):
        """Opens the WebSocket, returns (http_status, first_frame) where first_frame is (opcode, payload) or None."""
        url = urllib.parse.urlsplit(self.base)
        secure = url.scheme == "https"
        port = url.port or (443 if secure else 80)
        raw = socket.create_connection((url.hostname, port), timeout=self.timeout)
        sock = ssl.create_default_context().wrap_socket(raw, server_hostname=url.hostname) if secure else raw
        try:
            key = base64.b64encode(os.urandom(16)).decode()
            lines = [
                f"GET {path} HTTP/1.1",
                f"Host: {url.netloc}",
                "Upgrade: websocket",
                "Connection: Upgrade",
                f"Sec-WebSocket-Key: {key}",
                "Sec-WebSocket-Version: 13",
                f"Origin: {self.base}",
            ]
            cookie = self.cookie_header()
            if cookie:
                lines.append(f"Cookie: {cookie}")
            sock.sendall(("\r\n".join(lines) + "\r\n\r\n").encode())
            buffer = b""
            while b"\r\n\r\n" not in buffer:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                buffer += chunk
            head, _, rest = buffer.partition(b"\r\n\r\n")
            status = int(head.split(b" ", 2)[1])
            if status != 101:
                return status, None
            accept = base64.b64encode(hashlib.sha1((key + WS_GUID).encode()).digest()).decode()
            if accept.encode() not in head:
                return -1, None  # not a WebSocket server answer
            frame = self._read_frame(sock, rest)
            try:  # polite close (masked, empty), ignored if the peer already left
                sock.sendall(b"\x88\x80" + os.urandom(4))
            except OSError:
                pass
            return 101, frame
        finally:
            sock.close()

    @staticmethod
    def _read_frame(sock, buffer: bytes):
        def need(n: int) -> bytes:
            nonlocal buffer
            while len(buffer) < n:
                chunk = sock.recv(65536)
                if not chunk:
                    raise ConnectionError("closed")
                buffer += chunk
            out, buffer = buffer[:n], buffer[n:]
            return out

        try:
            first, second = need(2)
            length = second & 0x7F
            if length == 126:
                length = int.from_bytes(need(2), "big")
            elif length == 127:
                length = int.from_bytes(need(8), "big")
            return first & 0x0F, need(length)
        except (ConnectionError, OSError):
            return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only smoke test of a hosted Senna.")
    parser.add_argument("url", help="base URL, e.g. https://senna-production.up.railway.app")
    parser.add_argument("--email", help="login email (needed when the back is protected)")
    parser.add_argument("--password", help="login password")
    parser.add_argument("--expect-mode", choices=("reel", "simule", "rejeu"), help="FAIL when /api/health says another mode")
    parser.add_argument("--skip-gladia", action="store_true", help="do not create the (unused) Gladia session")
    parser.add_argument("--timeout", type=float, default=15.0)
    args = parser.parse_args()

    site = Site(args.url, args.timeout)
    rows: list[tuple[str, str, str]] = []

    def check(name: str, fn):
        try:
            result, detail = fn()
        except Exception as exc:  # network down, TLS, timeout...
            result, detail = FAIL, f"{type(exc).__name__}: {exc}"[:160]
        rows.append((name, result, detail))
        return result

    # ---- health
    health: dict = {}

    def health_check():
        status, body = site.json("GET", "/api/health")
        if status != 200 or not isinstance(body, dict) or body.get("ok") is not True:
            return FAIL, f"HTTP {status}, body {body!r}"[:160]
        health.update(body)
        mode = body.get("mode")
        if args.expect_mode and mode != args.expect_mode:
            return FAIL, f"mode is {mode!r}, expected {args.expect_mode!r}"
        return PASS, f"ok, mode={mode}"

    if check("health /api/health", health_check) == FAIL and not health:
        print_table(rows)
        print("\nThe service does not answer: nothing else was tried.")
        return 1

    # ---- cockpit files
    def page(path: str):
        def run():
            status, headers, raw = site.request("GET", path)
            text = raw.decode("utf-8", "replace")
            ctype = headers.get("content-type", "")
            if status == 200 and "text/html" in ctype and 'id="root"' in text:
                return PASS, f"HTTP 200, {len(raw)} bytes of HTML"
            return FAIL, f"HTTP {status}, {ctype or 'no content type'}: the built cockpit is not served here"
        return run

    check("cockpit /", page("/"))
    check("cockpit /guide (SPA fallback)", page("/guide"))

    # ---- protection and login
    protected = {"on": False}

    def protection():
        status, body = site.json("GET", "/api/me")
        if status == 200 and isinstance(body, dict) and "signedIn" in body:
            protected["on"] = True
            return PASS, "login protection is ON (/api/me answers)"
        if status == 404:
            return WARN, "login protection is OFF (/api/me does not exist): anyone with the URL can use the API"
        return FAIL, f"/api/me answered HTTP {status}"

    check("login protection", protection)
    signed_in = {"ok": False}
    if protected["on"]:
        def anonymous_api():
            status, _ = site.json("GET", "/api/state")
            return (PASS, "HTTP 401 without the cookie") if status == 401 else (FAIL, f"/api/state answered HTTP {status} without the cookie")

        def anonymous_ws():
            status, frame = site.websocket()
            if status == 101 and frame and frame[0] == 8 and len(frame[1]) >= 2 and int.from_bytes(frame[1][:2], "big") == 4401:
                return PASS, "WebSocket closed with 4401 without the cookie"
            return FAIL, f"WebSocket without the cookie: HTTP {status}, frame {frame[0] if frame else None}"

        check("anonymous /api/state refused", anonymous_api)
        check("anonymous /ws refused (4401)", anonymous_ws)

        if args.email and args.password:
            def login():
                status, body = site.json("POST", "/api/login", {"email": args.email, "password": args.password})
                if status == 200 and site.cookie_header():
                    signed_in["ok"] = True
                    return PASS, "signed in, session cookie received"
                return FAIL, f"HTTP {status}" + (" (wrong email or password)" if status == 401 else " (too many attempts: wait a minute)" if status == 429 else "")

            check("login /api/login", login)
            if signed_in["ok"]:
                def me():
                    status, body = site.json("GET", "/api/me")
                    return (PASS, "signedIn: true") if body == {"signedIn": True} else (FAIL, f"/api/me -> {status} {body!r}")

                check("session /api/me", me)
        else:
            rows.append(("login /api/login", SKIP, "no --email/--password: the authenticated checks below are skipped"))

    can_call = (not protected["on"]) or signed_in["ok"]

    def need_session(name: str, fn):
        if can_call:
            check(name, fn)
        else:
            rows.append((name, SKIP, "needs a session (pass --email and --password)"))

    # ---- websocket
    def websocket():
        status, frame = site.websocket()
        if status != 101:
            return FAIL, f"handshake answered HTTP {status} (the platform must allow WebSocket upgrades)"
        if not frame or frame[0] != 1:
            return FAIL, "handshake OK but no first message"
        message = json.loads(frame[1])
        if message.get("type") != "state.full":
            return FAIL, f"first message is {message.get('type')!r}, expected 'state.full'"
        return PASS, "handshake 101, first message state.full"

    need_session("websocket /ws", websocket)

    # ---- read-only API
    def demo_status():
        status, body = site.json("GET", "/api/demo/status")
        if status == 200 and isinstance(body, dict) and "pass" in body:
            return PASS, f"pass={body['pass']!r}"
        return FAIL, f"HTTP {status}, body {body!r}"[:160]

    need_session("GET /api/demo/status", demo_status)

    def audio():
        status, headers, raw = site.request("GET", "/audio/1022/01.mp3")
        ctype = headers.get("content-type", "")
        if status == 200 and len(raw) > 1000 and ctype.startswith("audio/"):
            return PASS, f"{len(raw)} bytes, {ctype}"
        return FAIL, f"HTTP {status}, {len(raw)} bytes, {ctype or 'no content type'}"

    check("audio /audio/1022/01.mp3", audio)

    def decors():
        status, body = site.json("GET", "/api/decors")
        if status != 200 or not isinstance(body, dict):
            return FAIL, f"HTTP {status}"
        down = [name for name, info in body.items() if isinstance(info, dict) and not info.get("ok")]
        if not down:
            return PASS, "SAEIV, SIV and main courante answer"
        if health.get("mode") == "rejeu":
            return WARN, f"not reachable: {', '.join(down)} (a replay needs none)"
        return WARN, f"not reachable by the back yet: {', '.join(down)} (check SAEIV_URL, SIV_URL, MC_URL; wait a few seconds after a start)"

    need_session("décors seen by the back", decors)

    def gladia():
        status, body = site.json("POST", "/api/gladia/session")
        if status == 200 and isinstance(body, dict) and body.get("url"):
            return PASS, "a session was created (URL hidden); the mic will transcribe live"
        if status == 503:
            return WARN, "503: Gladia not configured or unreachable (GLADIA_API_KEY?); the cockpit shows the scripted text instead"
        return FAIL, f"HTTP {status}, body {str(body)[:80]!r}"

    if args.skip_gladia:
        rows.append(("POST /api/gladia/session", SKIP, "--skip-gladia"))
    else:
        need_session("POST /api/gladia/session", gladia)

    # ---- one wrong password, last (counts once toward the 5-per-minute limit)
    if protected["on"] and signed_in["ok"]:
        def wrong_password():
            status, _ = Site(args.url, args.timeout).json("POST", "/api/login", {"email": args.email, "password": "definitely-not-the-password"})
            return (PASS, "HTTP 401 for a wrong password") if status == 401 else (FAIL, f"a wrong password answered HTTP {status}")

        check("wrong password refused", wrong_password)

    print_table(rows)
    failed = [name for name, result, _ in rows if result == FAIL]
    warned = [name for name, result, _ in rows if result == WARN]
    print(f"\n{len(rows)} checks: {rows_count(rows, PASS)} PASS, {len(warned)} WARN, {len(failed)} FAIL, {rows_count(rows, SKIP)} SKIP")
    return 1 if failed else 0


def rows_count(rows, result: str) -> int:
    return sum(1 for _, r, _ in rows if r == result)


def print_table(rows) -> None:
    width = max(len(name) for name, _, _ in rows)
    print(f"{'CHECK'.ljust(width)}  RESULT  DETAIL")
    print(f"{'-' * width}  ------  ------")
    for name, result, detail in rows:
        print(f"{name.ljust(width)}  {result.ljust(6)}  {detail}")


if __name__ == "__main__":
    sys.exit(main())
