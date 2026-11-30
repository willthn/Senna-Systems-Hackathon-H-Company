"""access.py: the shared login of a hosted Senna (cookie, 401 on every protected family, WebSocket 4401,
rate limit, disabled when the environment is unset)."""

import subprocess
import sys
from pathlib import Path

import pytest
from fastapi import FastAPI, WebSocket
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app import access

EMAIL = "jury@example.com"
PASSWORD = "correct horse battery"

# One dummy route per family the real app serves, so the test needs no brain, no executor, no bus.
PROTECTED = [
    ("GET", "/api/state"),
    ("GET", "/api/decors"),
    ("POST", "/api/command"),
    ("POST", "/api/demo/start"),
    ("POST", "/api/demo/reset"),
    ("GET", "/api/demo/status"),
    ("POST", "/api/demo/pass-now"),
    ("GET", "/api/report/inc_1022"),
    ("GET", "/api/report/inc_1022.pdf"),
    ("GET", "/api/actions/act_hold_1003/frames"),
    ("GET", "/api/actions/act_hold_1003/frames/0.png"),
    ("GET", "/api/actions/act_hold_1003/screenshot"),
    ("POST", "/api/gladia/session"),
    ("POST", "/api/question"),
    ("GET", "/api/incidents/inc_1022/chronology"),
    ("GET", "/api/unknown-route"),  # not a route at all: still no answer without the cookie
    ("GET", "/docs"),
    ("GET", "/openapi.json"),
    ("POST", "/anything"),  # a write is never open, even outside /api
]


def make_app(**kwargs) -> FastAPI:
    app = FastAPI()
    assert access.install(app, email=kwargs.pop("email", EMAIL), password=kwargs.pop("password", PASSWORD), **kwargs)

    @app.get("/api/health")
    async def health():
        return {"ok": True, "mode": "rejeu"}

    for method, path in PROTECTED:
        if path in ("/docs", "/openapi.json", "/api/unknown-route", "/anything"):
            continue
        # {index}.png style paths are plain here: the middleware only looks at the path
        app.add_api_route(path, (lambda: {"secret": True}), methods=[method])

    @app.get("/audio/1022/01.mp3")
    async def audio():
        return {"audio": True}

    @app.get("/sim/saeiv/api/state")
    async def sim_state():
        return {"sim": True}

    @app.get("/")
    async def home():
        return {"cockpit": True}

    @app.get("/guide")
    async def guide():
        return {"cockpit": True}

    @app.websocket("/ws")
    async def ws(websocket: WebSocket):
        await websocket.accept()
        await websocket.send_json({"type": "state.full"})
        await websocket.close()

    return app


@pytest.fixture
def app() -> FastAPI:
    return make_app(secret="s3cret")


@pytest.fixture
def client(app) -> TestClient:
    return TestClient(app, base_url="https://senna.example")


def state_status(app: FastAPI, token: str) -> int:
    """GET /api/state from a fresh client holding only this cookie."""
    fresh = TestClient(app, base_url="https://senna.example")
    fresh.cookies.set("senna_session", token)
    return fresh.get("/api/state").status_code


def login(client: TestClient, email=EMAIL, password=PASSWORD):
    return client.post("/api/login", json={"email": email, "password": password})


# ------------------------------------------------------------------ disabled


def test_disabled_without_env(monkeypatch):
    monkeypatch.delenv("DEMO_LOGIN_EMAIL", raising=False)
    monkeypatch.delenv("DEMO_LOGIN_PASSWORD", raising=False)
    app = FastAPI()
    assert access.install(app) is False
    assert app.user_middleware == []

    @app.get("/api/state")
    async def state():
        return {"open": True}

    client = TestClient(app)
    assert client.get("/api/state").json() == {"open": True}
    assert client.get("/api/me").status_code == 404  # the cockpit falls back to its local check


@pytest.mark.parametrize("env", [{"DEMO_LOGIN_EMAIL": "a@b.c"}, {"DEMO_LOGIN_PASSWORD": "pw"}, {"DEMO_LOGIN_EMAIL": " ", "DEMO_LOGIN_PASSWORD": "pw"}])
def test_disabled_when_only_one_variable_is_set(monkeypatch, env):
    monkeypatch.delenv("DEMO_LOGIN_EMAIL", raising=False)
    monkeypatch.delenv("DEMO_LOGIN_PASSWORD", raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    assert access.install(FastAPI()) is False


def test_enabled_from_env(monkeypatch):
    monkeypatch.setenv("DEMO_LOGIN_EMAIL", EMAIL)
    monkeypatch.setenv("DEMO_LOGIN_PASSWORD", PASSWORD)
    monkeypatch.setenv("SESSION_SECRET", "x")
    app = FastAPI()
    assert access.install(app) is True
    assert TestClient(app).get("/api/me").json() == {"signedIn": False}


def test_main_app_hook_protects_the_real_app():
    """app.main with the two variables set refuses /api/state and keeps /api/health open (fresh process:
    the middleware stack of the shared test app is already built)."""
    code = (
        "from fastapi.testclient import TestClient\n"
        "from app.main import app\n"
        "c = TestClient(app)\n"
        "assert c.get('/api/health').status_code == 200\n"
        "assert c.get('/api/state').status_code == 401\n"
        "assert c.post('/api/command', json={}).status_code == 401\n"
        "assert c.get('/api/me').json() == {'signedIn': False}\n"
        "assert c.post('/api/login', json={'email': 'a@b.c', 'password': 'pw'}).status_code == 200\n"
        "assert c.get('/api/state').status_code == 200\n"
        "print('OK')\n"
    )
    env = {"PATH": "/usr/bin:/bin", "MODE": "simule", "PORT": "18999", "DEMO_AUTO_PASS": "off",
           "DEMO_LOGIN_EMAIL": "a@b.c", "DEMO_LOGIN_PASSWORD": "pw", "SESSION_SECRET": "x"}
    done = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).parents[1], env=env,
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 0 and "OK" in done.stdout, done.stdout + done.stderr


# ------------------------------------------------------------------ login and cookie


def test_login_sets_a_hardened_cookie(client):
    response = login(client)
    assert response.status_code == 200
    assert response.json() == {"signedIn": True}
    cookie = response.headers["set-cookie"]
    assert cookie.startswith("senna_session=")
    lowered = cookie.lower()
    assert "httponly" in lowered
    assert "samesite=lax" in lowered
    assert "secure" in lowered  # base_url is https
    assert "max-age=43200" in lowered  # 12 h
    assert "path=/" in lowered
    assert client.get("/api/me").json() == {"signedIn": True}


def test_cookie_not_secure_over_plain_http(app):
    response = TestClient(app, base_url="http://localhost").post("/api/login", json={"email": EMAIL, "password": PASSWORD})
    assert "secure" not in response.headers["set-cookie"].lower()


def test_cookie_secure_behind_a_proxy(app):
    client = TestClient(app, base_url="http://internal")
    response = client.post("/api/login", json={"email": EMAIL, "password": PASSWORD}, headers={"x-forwarded-proto": "https"})
    assert "secure" in response.headers["set-cookie"].lower()


def test_email_is_case_and_space_insensitive_password_is_not(client):
    assert login(client, email="  JURY@Example.com ").status_code == 200
    assert login(client, password=PASSWORD.upper()).status_code == 401


@pytest.mark.parametrize("email,password", [("jury@example.com", "nope"), ("other@example.com", PASSWORD), ("", ""), ("jury@example.com", "")])
def test_wrong_credentials(client, email, password):
    response = login(client, email, password)
    assert response.status_code == 401
    assert response.json()["signedIn"] is False
    assert "set-cookie" not in response.headers
    assert client.get("/api/me").json() == {"signedIn": False}


@pytest.mark.parametrize("body", [{}, {"email": EMAIL}, {"email": 1, "password": 2}, [1]])
def test_malformed_login_body(client, body):
    assert client.post("/api/login", json=body).status_code == 400


def test_login_body_that_is_not_json(client):
    assert client.post("/api/login", content=b"nope", headers={"content-type": "application/json"}).status_code == 400


def test_logout_clears_and_revokes(client):
    login(client)
    token = client.cookies.get("senna_session")
    assert client.get("/api/state").status_code == 200
    response = client.post("/api/logout")
    assert response.json() == {"signedIn": False}
    assert client.get("/api/state").status_code == 401
    # the old token is dead even when somebody kept a copy
    assert state_status(client.app, token) == 401


def test_forged_and_tampered_tokens_are_refused(client):
    login(client)
    token = client.cookies.get("senna_session")
    expiry, nonce, signature = token.split(".")
    for bad in ("", "garbage", f"{expiry}.{nonce}.{'0' * 64}", f"{int(expiry) + 999}.{nonce}.{signature}", f"{expiry}.{nonce}"):
        assert state_status(client.app, bad) == 401
    # a token signed by another app (other secret) is refused too
    foreign = make_app(secret="another")
    other_client = TestClient(foreign, base_url="https://senna.example")
    login(other_client)
    assert state_status(client.app, other_client.cookies.get("senna_session")) == 401


def test_session_expires_after_12_hours(app):
    guard = access.Guard(EMAIL, PASSWORD, "s3cret")
    now = [1_000_000.0]
    guard.clock = lambda: now[0]
    token = guard.issue_token()
    assert guard.token_valid(token)
    now[0] += access.SESSION_TTL_S - 1
    assert guard.token_valid(token)
    now[0] += 2
    assert not guard.token_valid(token)


def test_changing_the_password_invalidates_sessions():
    old = access.Guard(EMAIL, PASSWORD, "s3cret")
    new = access.Guard(EMAIL, "another password", "s3cret")
    assert not new.token_valid(old.issue_token())


# ------------------------------------------------------------------ what is protected


@pytest.mark.parametrize("method,path", PROTECTED)
def test_protected_families_answer_401_without_the_cookie(client, method, path):
    response = client.request(method, path)
    assert response.status_code == 401, (method, path)
    assert response.json() == {"detail": "Sign in required"}


@pytest.mark.parametrize("method,path", [p for p in PROTECTED if p[1] not in ("/docs", "/openapi.json", "/api/unknown-route", "/anything")])
def test_protected_families_work_with_the_cookie(client, method, path):
    login(client)
    assert client.request(method, path).status_code == 200, (method, path)


def test_public_routes_need_no_cookie(client):
    assert client.get("/api/health").json() == {"ok": True, "mode": "rejeu"}
    assert client.get("/api/me").json() == {"signedIn": False}
    assert client.get("/audio/1022/01.mp3").status_code == 200
    # the cockpit's own files
    assert client.get("/").status_code == 200
    assert client.get("/guide").status_code == 200
    assert client.head("/").status_code != 401  # (the dummy route is GET-only: 405, but not refused by the guard)


def test_websocket_handshake_needs_the_cookie(client):
    with client.websocket_connect("/ws") as ws:
        message = ws.receive()
    assert message == {"type": "websocket.close", "code": 4401, "reason": "Sign in required"}


def test_websocket_works_with_the_cookie(client):
    login(client)
    cookie = f"senna_session={client.cookies.get('senna_session')}"  # the test client does not send its jar over ws://
    with client.websocket_connect("/ws", headers={"cookie": cookie}) as ws:
        assert ws.receive_json() == {"type": "state.full"}


def test_websocket_with_a_bad_cookie_is_refused(client):
    with client.websocket_connect("/ws", headers={"cookie": "senna_session=bad"}) as ws:
        assert ws.receive()["code"] == 4401


def test_fake_decors_open_only_to_the_back_itself(app):
    over_loopback = TestClient(app, client=("127.0.0.1", 5000))
    assert over_loopback.get("/sim/saeiv/api/state").status_code == 200
    # the same peer address behind a proxy (X-Forwarded-For present) is an outside caller
    assert over_loopback.get("/sim/saeiv/api/state", headers={"x-forwarded-for": "203.0.113.9"}).status_code == 401
    assert TestClient(app).get("/sim/saeiv/api/state").status_code == 401  # not loopback


def test_websocket_without_cookie_disconnects_the_client(client):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws") as ws:
            ws.receive_json()  # close frame -> disconnect


# ------------------------------------------------------------------ rate limit


def test_five_failed_logins_per_minute_then_429(app):
    guard_clock = [5_000.0]
    # reach the guard through the middleware instance the app built
    client = TestClient(app, base_url="https://senna.example")
    guard = next(m.kwargs["guard"] for m in app.user_middleware if m.cls is access.AccessMiddleware)
    guard.clock = lambda: guard_clock[0]
    for _ in range(5):
        assert login(client, password="bad").status_code == 401
    blocked = login(client, password="bad")
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) >= 1
    # even the right password is refused while locked out
    assert login(client).status_code == 429
    # a minute later the window is empty again
    guard_clock[0] += 61
    assert login(client).status_code == 200


def test_rate_limit_is_per_client_ip(app):
    client = TestClient(app, base_url="https://senna.example")
    for _ in range(5):
        client.post("/api/login", json={"email": EMAIL, "password": "bad"}, headers={"x-forwarded-for": "198.51.100.1"})
    assert client.post("/api/login", json={"email": EMAIL, "password": "bad"}, headers={"x-forwarded-for": "198.51.100.1"}).status_code == 429
    assert client.post("/api/login", json={"email": EMAIL, "password": PASSWORD}, headers={"x-forwarded-for": "198.51.100.2"}).status_code == 200


def test_the_ip_is_the_last_forwarded_entry(app):
    """A caller cannot dodge the limit by prepending addresses: the proxy appends the real one at the end."""
    client = TestClient(app, base_url="https://senna.example")
    for n in range(5):
        client.post("/api/login", json={"email": EMAIL, "password": "bad"}, headers={"x-forwarded-for": f"10.0.0.{n}, 198.51.100.7"})
    response = client.post("/api/login", json={"email": EMAIL, "password": "bad"}, headers={"x-forwarded-for": "10.9.9.9, 198.51.100.7"})
    assert response.status_code == 429


def test_credentials_are_never_logged(app, caplog):
    client = TestClient(app, base_url="https://senna.example")
    with caplog.at_level("DEBUG"):
        login(client, email="somebody@example.com", password="hunter2-typed")
        login(client)
    assert "hunter2-typed" not in caplog.text
    assert "somebody@example.com" not in caplog.text
    assert PASSWORD not in caplog.text
