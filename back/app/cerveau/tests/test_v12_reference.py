"""Contract v1.2: QuestionAnswer.reference, validated against procedures/*.md."""

import httpx
import pytest

from app.cerveau import procedures, writer
from app.main import app
from conftest import tool_use

TITLE = "Tram broken down on the line"


@pytest.fixture
async def client():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        yield c


def answer(**over) -> dict:
    return {"answer": "Keep the doors closed and send the field supervisor.", "procedure_id": "proc_tram_breakdown", **over}


async def ask(client) -> dict:
    return (await client.post("/api/question", json={"question": "What if a passenger feels unwell?"})).json()


async def test_reference_names_the_procedure_and_the_step(client, fake_claude):
    fake_claude(lambda kw: tool_use("submit_answer", answer(reference={"procedure_id": "proc_tram_breakdown", "step": 7})))
    body = await ask(client)
    assert body["reference"] == f"{TITLE} · step 7"
    assert body["fallback"] is False and body["procedure_id"] == "proc_tram_breakdown"


async def test_reference_schema_is_sent_to_claude(client, fake_claude):
    claude = fake_claude(lambda kw: tool_use("submit_answer", answer()))
    await ask(client)
    props = claude.calls[0]["tools"][0]["input_schema"]["properties"]
    assert set(props["reference"]["properties"]) == {"procedure_id", "step"}
    assert "Tram broken down" in claude.calls[0]["system"]  # procedures are in the prompt


async def test_procedure_without_a_step(client, fake_claude):
    fake_claude(lambda kw: tool_use("submit_answer", answer(reference={"procedure_id": "proc_tram_breakdown", "step": None})))
    assert (await ask(client))["reference"] == TITLE


async def test_second_procedure_steps_are_counted_too(client, fake_claude):
    fake_claude(lambda kw: tool_use("submit_answer", answer(reference={"procedure_id": "proc_signal_pass_request", "step": 3})))
    assert (await ask(client))["reference"] == "Request to pass a closed signal · step 3"


@pytest.mark.parametrize(
    "bad",
    [
        None,
        {"procedure_id": "proc_nope", "step": 1},  # not a real procedure
        {"procedure_id": "proc_tram_breakdown", "step": 8},  # not a real step (7 steps)
        {"procedure_id": "proc_tram_breakdown", "step": 0},
        {"procedure_id": "proc_tram_breakdown", "step": -2},
        {"procedure_id": "proc_tram_breakdown", "step": "7"},
        {"procedure_id": "proc_tram_breakdown", "step": True},
        {"procedure_id": "proc_signal_pass_request", "step": 4},
        {"procedure_id": 3, "step": 1},
        {"step": 1},
        "Invented procedure · step 2",
        "Tram broken down on the line · step 99",
        "",
        42,
        ["proc_tram_breakdown", 1],
    ],
)
async def test_invalid_reference_is_null_and_the_answer_is_kept(client, fake_claude, bad):
    fake_claude(lambda kw: tool_use("submit_answer", answer(reference=bad)))
    body = await ask(client)
    assert body["reference"] is None
    assert body["fallback"] is False and body["answer"].startswith("Keep the doors")


async def test_plain_string_reference_is_accepted_when_it_checks_out(client, fake_claude):
    fake_claude(lambda kw: tool_use("submit_answer", answer(reference=f"{TITLE} · step 6")))
    assert (await ask(client))["reference"] == f"{TITLE} · step 6"


async def test_fixed_answer_has_no_reference(client, fake_claude):
    def boom(kw):
        raise RuntimeError("down")

    fake_claude(boom)
    body = await ask(client)
    assert body["fallback"] is True and body["reference"] is None


async def test_no_key_has_no_reference(client):
    body = await ask(client)
    assert body["fallback"] is True and body["reference"] is None and "reference" in body


def test_procedure_index_reads_the_markdown():
    index = procedures.procedure_index()
    assert index["proc_tram_breakdown"] == {"title": TITLE, "steps": 7}
    assert index["proc_signal_pass_request"]["steps"] == 3


def test_clean_reference_direct():
    index = {"p": {"title": "A", "steps": 2}}
    assert writer.clean_reference({"procedure_id": "p", "step": 2}, index) == "A · step 2"
    assert writer.clean_reference({"procedure_id": "p", "step": 3}, index) is None
    assert writer.clean_reference("A · step 1", index) == "A · step 1"
    assert writer.clean_reference("A", index) == "A"
