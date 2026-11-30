"""POST /api/question is grounded on the live situation: current incident + last SAEIV state."""

import json
from pathlib import Path

import httpx
import pytest

from app import bus
from app.cerveau import llm, writer
from app.main import app

CAP_4 = Path(__file__).resolve().parents[2] / "regles" / "tests" / "fixtures" / "cap_4_franchissement_1015.json"
QUESTION = "Can I authorise tram 1015 to pass the closed signal at République?"
INCIDENT = {
    "incident_id": "inc_1022",
    "title": "Tram 1022 immobilised between République and Drapeau",
    "vehicle": "1022",
    "location": "REP-DRA V1 (République - Drapeau, track 1)",
    "time": "18:42",
    "summary": "SAEIV alarm: tram 1022 (SV T209) traction fault.",
}
ANSWER = "No: the SAEIV shows section REP-DRA V1 occupied by tram 1022."


@pytest.fixture
def stub_call_tool(monkeypatch):
    """Replaces llm.call_tool; records its kwargs and answers like Claude would."""
    calls: list[dict] = []

    async def fake(**kwargs):
        calls.append(kwargs)
        return {"answer": ANSWER, "procedure_id": "proc_signal_pass_request", "reference": None}

    monkeypatch.setattr(llm, "call_tool", fake)
    return calls


def data_of(call: dict) -> dict:
    user = call["user"]
    assert user.startswith("<data>") and user.endswith("</data>")
    return json.loads(user[len("<data>"):-len("</data>")])


def test_occupied_sections_names_the_section_and_the_broken_down_tram():
    state = json.loads(CAP_4.read_text(encoding="utf-8"))
    # 1015 waits at the République signal (normal): only 1022 occupies the section
    assert writer.occupied_sections(state) == [
        {"section": "REP-DRA V1", "line": "T2", "occupied_by_trams": ["1022"]}
    ]
    assert writer.occupied_sections(None) == []


async def test_question_prompt_carries_the_occupied_section(stub_call_tool, saeiv_state):
    out = await writer.answer_question(QUESTION, None, INCIDENT, saeiv_state)
    assert (out.answer, out.fallback) == (ANSWER, False)
    (call,) = stub_call_tool
    data = data_of(call)
    assert data["question"] == QUESTION
    assert data["current_incident"]["vehicle"] == "1022"
    assert data["occupied_sections"][0]["section"] == "REP-DRA V1"
    assert "1022" in data["occupied_sections"][0]["occupied_by_trams"]
    assert data["saeiv"] == writer.saeiv_facts(saeiv_state)
    assert "REP-DRA V1" in call["user"]
    # Claude is told to rely on it and to never echo raw field names
    assert "live situation" in call["system"]
    assert "Never write raw data field names such as sections_occupees" in call["system"]
    assert call["timeout_s"] <= 10


async def test_question_without_live_situation_still_answers(stub_call_tool):
    out = await writer.answer_question("What if a passenger feels unwell?", None)
    assert out.fallback is False
    data = data_of(stub_call_tool[0])
    assert (data["current_incident"], data["occupied_sections"], data["saeiv"]) == (None, [], {})


async def test_route_passes_the_current_incident_and_saeiv_state(stub_call_tool, saeiv_state):
    bus.set_decor_state("saeiv", saeiv_state)
    await bus.publish("incident.detected", INCIDENT)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        response = await c.post("/api/question", json={"question": QUESTION})
    assert response.status_code == 200 and response.json()["answer"] == ANSWER
    data = data_of(stub_call_tool[0])
    assert data["current_incident"]["incident_id"] == "inc_1022"
    assert data["occupied_sections"][0]["section"] == "REP-DRA V1"


async def test_llm_failure_keeps_the_fixed_answer(monkeypatch, saeiv_state):
    async def boom(**kwargs):
        raise llm.LLMError("down")

    monkeypatch.setattr(llm, "call_tool", boom)
    out = await writer.answer_question(QUESTION, "proc_signal_pass_request", INCIDENT, saeiv_state)
    assert out.fallback is True and out.answer == writer.FIXED_ANSWER
