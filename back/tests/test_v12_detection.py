"""Contract v1.2: Incident.line and Incident.saeiv_url in incident.detected."""

import json

from app import bus, config
from app.observateurs import detection, ingest
from app.sim import decors

FIXTURE = config.REPO_ROOT / "back" / "app" / "cerveau" / "tests" / "fixtures" / "saeiv_panne_1022.json"
LIVE = "https://saeiv-production.up.railway.app"


def panne_state() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


async def test_incident_carries_the_line_of_the_vehicle_and_the_saeiv_url(monkeypatch):
    monkeypatch.setattr(config, "SAEIV_URL", LIVE)
    await ingest("saeiv", panne_state())
    incident = bus.get_state().incident
    assert incident.line == "T2"
    assert incident.saeiv_url == LIVE  # real URL in MODE=reel
    data = bus.get_chronology("inc_1022")[0]["data"]
    assert data["line"] == "T2" and data["saeiv_url"] == LIVE


async def test_simule_mode_points_to_the_fake_saeiv():
    await ingest("saeiv", panne_state())
    assert bus.get_state().incident.saeiv_url == config.SAEIV_URL
    assert bus.get_state().incident.saeiv_url.startswith("http://localhost:")
    assert "/sim/saeiv" in bus.get_state().incident.saeiv_url


async def test_line_from_the_fake_saeiv_state():
    decors.saeiv._sim = decors.FakeSaeiv.PANNE_DELAY_S + 10
    await ingest("saeiv", decors.saeiv.snapshot())
    assert bus.get_state().incident.line == "T2"


def test_line_falls_back_on_the_occupied_section_then_none():
    state = panne_state()
    for rame in state["rames"]:
        rame.pop("ligne", None)
    assert detection._build_incident(state).line == "T2"  # section {ligne: T2}
    state["sections_occupees"] = []
    state["rames"] = []
    assert detection._build_incident(state).line is None  # nothing to read the line from: null


def test_empty_saeiv_url_is_null(monkeypatch):
    monkeypatch.setattr(config, "SAEIV_URL", "")
    assert detection._build_incident(panne_state()).saeiv_url is None
