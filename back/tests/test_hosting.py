"""hosting.py: the built cockpit served by the back — SPA fallback that never shadows the API."""

from pathlib import Path

import pytest
from fastapi import FastAPI, WebSocket
from fastapi.staticfiles import StaticFiles
from fastapi.testclient import TestClient

from app import hosting

INDEX = "<!doctype html><div id=root></div>"


@pytest.fixture(autouse=True)
def no_default_dist(monkeypatch, tmp_path):
    """A front/dist built on this machine must not leak into the tests: no folder unless a test gives one."""
    monkeypatch.setenv("FRONT_DIST", str(tmp_path / "no-dist-here"))


@pytest.fixture
def dist(tmp_path: Path) -> Path:
    folder = tmp_path / "dist"
    (folder / "assets").mkdir(parents=True)
    (folder / "sounds").mkdir()
    (folder / "index.html").write_text(INDEX)
    (folder / "favicon.svg").write_text("<svg/>")
    (folder / "assets" / "index-abc123.js").write_text("console.log(1)")
    (folder / "sounds" / "ring.wav").write_bytes(b"RIFF")
    (tmp_path / "secret.txt").write_text("outside of dist")
    return folder


def make_app(dist: Path | None, *, late_route: bool = True) -> FastAPI:
    app = FastAPI()

    @app.get("/api/health")
    async def health():
        return {"ok": True}

    @app.post("/api/command")
    async def command():
        return {"ran": True}

    @app.websocket("/ws")
    async def ws(websocket: WebSocket):
        await websocket.accept()
        await websocket.send_json({"type": "state.full"})
        await websocket.close()

    audio = Path(__file__).parents[2] / "audio"
    app.mount("/audio", StaticFiles(directory=audio, check_dir=False), name="audio")
    sim = FastAPI()

    @sim.get("/api/state")
    async def sim_state():
        return {"sim": True}

    app.mount("/sim/saeiv", sim)
    # the module that serves the cockpit is installed BEFORE a route registered afterwards
    installed = hosting.install(app, dist)
    assert installed is (dist is not None and (dist / "index.html").is_file())
    if late_route:

        @app.get("/api/late")
        async def late():
            return {"late": True}

    return app


@pytest.fixture
def client(dist) -> TestClient:
    return TestClient(make_app(dist))


def test_root_and_index_are_the_cockpit(client):
    for path in ("/", "/index.html"):
        response = client.get(path)
        assert response.status_code == 200
        assert response.text == INDEX
        assert response.headers["content-type"].startswith("text/html")
        assert response.headers["cache-control"] == "no-cache"


@pytest.mark.parametrize("path", ["/guide", "/some/client/route", "/guide/", "/a%20b"])
def test_client_side_routes_fall_back_to_index(client, path):
    response = client.get(path)
    assert response.status_code == 200
    assert response.text == INDEX


def test_files_of_the_built_folder_are_served(client):
    asset = client.get("/assets/index-abc123.js")
    assert asset.status_code == 200
    assert asset.text == "console.log(1)"
    assert "immutable" in asset.headers["cache-control"]
    assert client.get("/favicon.svg").text == "<svg/>"
    assert client.get("/sounds/ring.wav").content == b"RIFF"
    assert client.head("/").status_code == 200


def test_missing_files_stay_404_not_index(client):
    for path in ("/assets/missing.js", "/robots.txt", "/sounds/nope.wav"):
        assert client.get(path).status_code == 404, path


def test_path_traversal_cannot_leave_the_built_folder(client):
    for path in ("/../secret.txt", "/%2e%2e/secret.txt", "/assets/../../secret.txt", "/..%2fsecret.txt"):
        response = client.get(path)
        assert "outside of dist" not in response.text, path


# ------------------------------------------------------------------ never shadows the back


def test_api_routes_win(client):
    assert client.get("/api/health").json() == {"ok": True}
    assert client.post("/api/command").json() == {"ran": True}


def test_routes_registered_after_the_install_still_win(client):
    assert client.get("/api/late").json() == {"late": True}


@pytest.mark.parametrize("path", ["/api", "/api/", "/api/unknown", "/api/report/inc_1", "/ws", "/sim", "/sim/nothing", "/audio", "/audio/nope.mp3", "/docs", "/openapi.json"])
def test_reserved_paths_never_return_the_cockpit(client, path):
    response = client.get(path, follow_redirects=False)
    assert INDEX not in response.text, path
    assert response.status_code != 200 or path in ("/docs", "/openapi.json"), path


def test_unknown_api_path_is_a_json_404(client):
    response = client.get("/api/unknown")
    assert response.status_code == 404
    assert response.json() == {"detail": "Not Found"}


def test_writes_to_unknown_paths_are_not_the_cockpit(client):
    assert client.post("/guide").status_code == 404
    assert client.put("/").status_code in (404, 405)


def test_websocket_and_mounts_are_untouched(client):
    with client.websocket_connect("/ws") as ws:
        assert ws.receive_json() == {"type": "state.full"}
    assert client.get("/audio/1022/01.mp3").headers["content-type"].startswith("audio/")
    assert client.get("/sim/saeiv/api/state").json() == {"sim": True}


def test_websocket_on_an_unknown_path_is_not_served_the_cockpit(client):
    with pytest.raises(Exception):
        with client.websocket_connect("/nope"):
            pass


# ------------------------------------------------------------------ inactive without a built front


def test_inactive_without_dist(tmp_path):
    app = make_app(None)
    client = TestClient(app)
    assert client.get("/").status_code == 404
    assert client.get("/guide").status_code == 404
    assert client.get("/api/health").json() == {"ok": True}


def test_inactive_when_dist_has_no_index(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    assert hosting.install(FastAPI(), empty) is False


def test_dist_dir_follows_front_dist_env(monkeypatch, dist, tmp_path):
    monkeypatch.setenv("FRONT_DIST", str(dist))
    assert hosting.dist_dir() == dist.resolve()
    monkeypatch.setenv("FRONT_DIST", str(tmp_path / "nowhere"))
    assert hosting.dist_dir() is None
    # the default path (front/dist at the repo root) is used when the variable is unset or empty
    monkeypatch.setenv("FRONT_DIST", "")
    expected = hosting.REPO_ROOT / "front" / "dist"
    assert hosting.dist_dir() == (expected.resolve() if (expected / "index.html").is_file() else None)


# ------------------------------------------------------------------ CORS_ORIGINS


def test_cors_origins(monkeypatch):
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    assert hosting.cors_origins() == []
    monkeypatch.setenv("CORS_ORIGINS", " https://a.example/ ,https://b.example,, ")
    assert hosting.cors_origins() == ["https://a.example", "https://b.example"]


def test_main_app_allows_the_extra_origins():
    """The real app (fresh process: the env is read when app.main is imported) allows CORS_ORIGINS and keeps localhost."""
    import subprocess
    import sys

    code = (
        "from fastapi.testclient import TestClient\n"
        "from app.main import app\n"
        "c = TestClient(app)\n"
        "ok = c.options('/api/health', headers={'Origin': 'https://senna.example', 'Access-Control-Request-Method': 'GET'})\n"
        "assert ok.headers.get('access-control-allow-origin') == 'https://senna.example', ok.headers\n"
        "local = c.options('/api/health', headers={'Origin': 'http://localhost:5172', 'Access-Control-Request-Method': 'GET'})\n"
        "assert local.headers.get('access-control-allow-origin') == 'http://localhost:5172'\n"
        "other = c.options('/api/health', headers={'Origin': 'https://evil.example', 'Access-Control-Request-Method': 'GET'})\n"
        "assert 'access-control-allow-origin' not in other.headers\n"
        "print('OK')\n"
    )
    env = {"PATH": "/usr/bin:/bin", "MODE": "simule", "PORT": "18999", "DEMO_AUTO_PASS": "off",
           "CORS_ORIGINS": "https://senna.example/"}
    done = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).parents[1], env=env,
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 0 and "OK" in done.stdout, done.stdout + done.stderr
