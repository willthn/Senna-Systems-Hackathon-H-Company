"""HTTP + WebSocket surface: /api/command, /ws state.full, chronology endpoint."""

import httpx
import pytest
from fastapi.testclient import TestClient

from app import bus
from app.contract import EVENTS, EventAdapter
from app.main import app


@pytest.fixture
def client():
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    )


async def test_command_valid_calls_handler(client):
    bus._command_handlers.pop("call.answer", None)  # real W4 handler; restored by clean_bus
    calls = []

    @bus.on_command("call.answer")
    async def _answer(data):
        calls.append(data.call_id)
        return {"answered": data.call_id}

    response = await client.post(
        "/api/command", json={"type": "call.answer", "data": {"call_id": "call_1022"}}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["type"] == "call.answer"
    assert body["handled"] == 1
    assert body["results"] == [{"answered": "call_1022"}]
    assert calls == ["call_1022"]


async def test_command_without_handler_is_ok(client):
    bus._command_handlers.pop("call.hangup", None)  # real W4 handler; restored by clean_bus
    response = await client.post(
        "/api/command", json={"type": "call.hangup", "data": {"call_id": "call_x"}}
    )
    assert response.status_code == 200
    assert response.json()["handled"] == 0


async def test_command_invalid_returns_422(client):
    response = await client.post("/api/command", json={"type": "bogus.type", "data": {}})
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)

    response = await client.post(
        "/api/command", json={"type": "call.answer", "data": {"call_id": 123}}
    )
    assert response.status_code == 422


async def test_state_endpoint(client):
    response = await client.get("/api/state")
    assert response.status_code == 200
    assert set(response.json()) == {
        "incident",
        "calls",
        "procedure",
        "linkup",
        "actions",
        "block",
        "recap",
    }


async def test_decors_and_health(client):
    response = await client.get("/api/decors")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"saeiv", "siv", "main_courante"}
    assert all(entry["ok"] is False for entry in body.values())

    response = await client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["ok"] is True


def test_ws_receives_state_full():
    with TestClient(app) as client:
        with client.websocket_connect("/ws") as ws:
            message = ws.receive_json()
    EventAdapter.validate_python(message)  # must be a contract-valid envelope
    assert message["type"] == "state.full"
    assert set(message["data"]) == {
        "incident",
        "calls",
        "procedure",
        "linkup",
        "actions",
        "block",
        "recap",
    }


@pytest.mark.skipif(
    "decors.status" not in EVENTS,
    reason="contract PR adding decors.status not merged yet",
)
def test_ws_receives_decors_status_after_state_full():
    with TestClient(app) as client:
        with client.websocket_connect("/ws") as ws:
            first = ws.receive_json()
            second = ws.receive_json()
    assert first["type"] == "state.full"
    assert second["type"] == "decors.status"
    assert set(second["data"]) == {"saeiv", "siv", "main_courante"}
    for entry in second["data"].values():
        assert set(entry) == {"ok", "last_ok_ts"}


@pytest.mark.skipif(
    "decors.status" not in EVENTS,
    reason="contract PR adding decors.status not merged yet",
)
def test_ws_decors_status_envelope_validates_and_ts_is_hhmmss():
    import asyncio
    import re

    asyncio.run(bus.report_decor_status("saeiv", ok=True))
    with TestClient(app) as client:
        with client.websocket_connect("/ws") as ws:
            ws.receive_json()  # state.full
            envelope = ws.receive_json()
    EventAdapter.validate_python(envelope)  # must satisfy the contract model
    assert envelope["type"] == "decors.status"
    last_ok = envelope["data"]["saeiv"]["last_ok_ts"]
    assert re.fullmatch(r"\d{2}:\d{2}:\d{2}", last_ok), last_ok
