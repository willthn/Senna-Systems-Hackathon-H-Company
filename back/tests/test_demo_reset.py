"""demo.reset: resets Senna state, POSTs /api/scenario/reset to the 3 decors
(one failure tolerated), broadcasts state.full."""

import httpx
import pytest

from app import bus
from app.main import app
from app.reset import set_client


class FakeWS:
    """Minimal stand-in for a starlette WebSocket to capture broadcasts."""

    def __init__(self):
        self.sent = []

    async def send_json(self, message):
        self.sent.append(message)


@pytest.fixture
def client():
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    )


async def test_demo_reset(client):
    # dirty the state first
    await bus.publish(
        "incident.detected",
        {
            "incident_id": "inc_x",
            "title": "T",
            "vehicle": "1",
            "location": "L",
            "time": "10:00",
            "summary": "S",
        },
    )
    assert bus.get_state().incident is not None

    ws = FakeWS()
    bus.add_ws(ws)

    posts = []

    def handler(request: httpx.Request) -> httpx.Response:
        posts.append((request.method, request.url.path))
        if "/sim/siv/" in request.url.path:
            return httpx.Response(500, json={"error": "boom"})
        return httpx.Response(200, json={"ok": True})

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    set_client(mock_client)

    response = await client.post("/api/demo/reset")
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["type"] == "demo.reset"
    assert body["handled"] == 1

    decors = body["results"][0]["decors"]
    assert decors["saeiv"] == "ok"
    assert decors["mc"] == "ok"
    assert decors["siv"].startswith("error:")

    # exactly 3 POSTs, all to */api/scenario/reset
    assert len(posts) == 3
    assert all(method == "POST" for method, _ in posts)
    assert all(path.endswith("/api/scenario/reset") for _, path in posts)
    assert {path.split("/")[2] for _, path in posts} == {"saeiv", "siv", "mc"}

    # Senna state emptied, state.full broadcast to ws clients
    assert bus.get_state().incident is None
    assert bus.get_state().actions == []
    assert any(m["type"] == "state.full" for m in ws.sent)

    await mock_client.aclose()


async def test_demo_reset_via_command_route(client):
    """POST /api/command {demo.reset} behaves the same."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"ok": True})

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    set_client(mock_client)

    response = await client.post("/api/command", json={"type": "demo.reset", "data": {}})
    assert response.status_code == 200
    assert response.json()["type"] == "demo.reset"
    await mock_client.aclose()
