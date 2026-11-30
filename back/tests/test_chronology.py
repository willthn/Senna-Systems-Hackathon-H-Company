"""Incident chronology: keyed by incident_id, endpoint 200/404."""

import httpx
import pytest

from app import bus
from app.main import app

INCIDENT_A = {
    "incident_id": "inc_a",
    "title": "Incident A",
    "vehicle": "1",
    "location": "X",
    "time": "10:00",
    "summary": "s",
}


def _incident(iid: str) -> dict:
    return {**INCIDENT_A, "incident_id": iid}


@pytest.fixture
def client():
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    )


async def test_chronology_keying():
    # events before any incident are not logged
    await bus.publish("call.inbound", _call("call_early"))
    assert bus.get_chronology("inc_a") is None

    # incident A opens the current incident
    await bus.publish("incident.detected", _incident("inc_a"))
    await bus.publish("call.inbound", _call("call_a"))

    # incident B becomes current; its events go there
    await bus.publish("incident.detected", _incident("inc_b"))
    await bus.publish("call.inbound", _call("call_b"))

    # an event carrying incident_id uses it, even for the old incident
    await bus.publish("recap", _recap("inc_a"))

    # state.full is never logged
    await bus.publish("state.full", bus.get_state())

    chron_a = bus.get_chronology("inc_a")
    types_a = [e["type"] for e in chron_a]
    assert types_a == ["incident.detected", "call.inbound", "recap"]
    assert chron_a[-1]["data"]["incident_id"] == "inc_a"

    types_b = [e["type"] for e in bus.get_chronology("inc_b")]
    assert types_b == ["incident.detected", "call.inbound"]

    assert bus.get_chronology("inc_unknown") is None


async def test_chronology_endpoint(client):
    await bus.publish("incident.detected", _incident("inc_a"))
    await bus.publish("call.inbound", _call("call_a"))

    response = await client.get("/api/incidents/inc_a/chronology")
    assert response.status_code == 200
    entries = response.json()
    assert [e["type"] for e in entries] == ["incident.detected", "call.inbound"]
    assert entries[0]["data"]["incident_id"] == "inc_a"

    response = await client.get("/api/incidents/inc_nope/chronology")
    assert response.status_code == 404


def _call(call_id: str) -> dict:
    return {
        "id": call_id,
        "direction": "inbound",
        "caller": "X Y",
        "role": "driver",
        "vehicle": "1",
        "service": "T1",
        "stop": "Stop",
        "status": "ringing",
        "turns": [],
    }


def _recap(incident_id: str) -> dict:
    return {
        "incident_id": incident_id,
        "duration_s": 1,
        "timeline": [],
        "actions": [],
        "report_url": None,
        "billing": {"status": "unavailable"},
    }
