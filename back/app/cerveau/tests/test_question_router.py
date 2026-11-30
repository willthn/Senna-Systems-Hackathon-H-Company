"""POST /api/question through the real FastAPI app (no network: Claude is mocked)."""

import asyncio

import httpx
import pytest

from app.cerveau import brain, writer
from app.main import app
from conftest import tool_use


@pytest.fixture
async def client():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def test_question_answered_by_claude(client, fake_claude):
    fake_claude(
        lambda kw: tool_use(
            "submit_answer",
            {"answer": "Tell the driver to keep the doors closed and send the field supervisor.", "procedure_id": "proc_tram_breakdown"},
        )
    )
    response = await client.post("/api/question", json={"question": "What if a passenger feels unwell?"})
    assert response.status_code == 200
    assert response.json() == {
        "answer": "Tell the driver to keep the doors closed and send the field supervisor.",
        "procedure_id": "proc_tram_breakdown",
        "fallback": False,
        "reference": None,  # Claude gave none: the field is present and null
    }


async def test_question_without_claude_is_a_fixed_answer_not_an_error(client):
    response = await client.post("/api/question", json={"question": "What now?"})
    assert response.status_code == 200
    body = response.json()
    assert body["fallback"] is True and body["answer"] == writer.FIXED_ANSWER
    assert set(body) == {"answer", "procedure_id", "fallback", "reference"}
    assert body["reference"] is None


async def test_question_timeout_stays_under_the_budget(client, fake_claude, monkeypatch):
    monkeypatch.setenv("QUESTION_TIMEOUT_S", "0.1")

    async def slow(kw):
        await asyncio.sleep(5)

    fake_claude(slow)
    response = await asyncio.wait_for(client.post("/api/question", json={"question": "What now?"}), 2)
    assert response.json()["fallback"] is True


async def test_question_invalid_model_json(client, fake_claude):
    fake_claude(lambda kw: tool_use("submit_answer", {"oops": 1}))
    assert (await client.post("/api/question", json={"question": "What now?"})).json()["fallback"] is True


async def test_malformed_request_is_a_422_like_any_other_route(client):
    assert (await client.post("/api/question", json={})).status_code == 422


async def test_fixed_answer_points_to_the_current_procedure(client, saeiv_state):
    from test_brain_flow import end_call_1022

    await end_call_1022(saeiv_state)
    body = (await client.post("/api/question", json={"question": "What now?"})).json()
    assert body["procedure_id"] == "proc_tram_breakdown"


async def test_full_flow_over_http(client, saeiv_state):
    """POST /api/command drives the brain exactly like the front does."""
    from test_brain_flow import end_call_1022

    await end_call_1022(saeiv_state)
    ok = await client.post(
        "/api/command", json={"type": "procedure.confirm", "data": {"procedure_id": "proc_tram_breakdown"}}
    )
    assert ok.status_code == 200
    await brain.wait_idle()
    state = (await client.get("/api/state")).json()
    assert state["procedure"]["status"] == "confirmed"
    assert len(state["actions"]) == 5
