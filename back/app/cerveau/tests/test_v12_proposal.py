"""Contract v1.2: Procedure.facts and Procedure.severity, written by Claude, validated, coded fallback."""

import asyncio
import json

import pytest

from app import bus
from app.cerveau import writer
from app.cerveau.procedures import load_secours
from conftest import tool_use
from test_brain_flow import NO_DRIVER_ANSWER_CONFIDENCE, SUMMARY, command, end_call_1022, seen  # noqa: F401  (seen is a fixture)

FACTS = ["About 80 passengers", "No injuries", "Doors closed", "Reset failed", "Section REP-DRA V1 occupied"]
SECOURS_FACTS = load_secours()["procedure"]["facts"]


def proposal(**over) -> dict:
    return {"summary": SUMMARY, "facts": FACTS, "severity": "critical", **over}


async def test_facts_and_severity_written_by_claude(saeiv_state, fake_claude):
    client = fake_claude(lambda kw: tool_use("submit_summary", proposal(facts=FACTS[:4])))
    await end_call_1022(saeiv_state)
    procedure = bus.get_state().procedure
    assert procedure.facts == FACTS[:4]
    assert procedure.severity == "critical"
    assert procedure.summary == SUMMARY
    assert len(client.calls) == 1  # one call writes summary, facts and severity
    schema = client.calls[0]["tools"][0]["input_schema"]
    assert schema["properties"]["severity"]["enum"] == ["low", "medium", "high", "critical"]


async def test_no_claude_uses_the_coded_facts_and_high_severity(saeiv_state):
    await end_call_1022(saeiv_state)
    procedure = bus.get_state().procedure
    assert procedure.facts == SECOURS_FACTS == FACTS
    assert procedure.severity == "high"


async def test_claude_timeout_falls_back(saeiv_state, fake_claude, monkeypatch):
    monkeypatch.setenv("BRAIN_TIMEOUT_S", "0.1")

    async def slow(kw):
        await asyncio.sleep(5)

    fake_claude(slow)
    await end_call_1022(saeiv_state)
    procedure = bus.get_state().procedure
    assert (procedure.facts, procedure.severity) == (SECOURS_FACTS, "high")


@pytest.mark.parametrize(
    "bad",
    [
        {"facts": FACTS[:3]},  # too few
        {"facts": FACTS + ["One more fact"]},  # too many
        {"facts": ["About 80 passengers"] * 4},  # duplicates
        {"facts": FACTS[:4] + [""]},  # empty
        {"facts": FACTS[:4] + ["x" * 61]},  # too long
        {"facts": FACTS[:4] + [7]},  # not a string
        {"facts": "About 80 passengers, No injuries"},  # not a list
        {"facts": None},
    ],
)
async def test_invalid_facts_fall_back_alone(saeiv_state, fake_claude, bad):
    fake_claude(lambda kw: tool_use("submit_summary", proposal(**bad)))
    await end_call_1022(saeiv_state)
    procedure = bus.get_state().procedure
    assert procedure.facts == SECOURS_FACTS  # coded facts
    assert procedure.severity == "critical" and procedure.summary == SUMMARY  # valid parts are kept


@pytest.mark.parametrize("bad", ["urgent", "HIGH", "", None, 3, ["high"]])
async def test_invalid_severity_falls_back_alone(saeiv_state, fake_claude, bad):
    fake_claude(lambda kw: tool_use("submit_summary", proposal(severity=bad)))
    await end_call_1022(saeiv_state)
    procedure = bus.get_state().procedure
    assert procedure.severity == "high"
    assert procedure.facts == FACTS and procedure.summary == SUMMARY


async def test_missing_fields_from_an_older_model_answer(saeiv_state, fake_claude):
    fake_claude(lambda kw: tool_use("submit_summary", {"summary": SUMMARY}))
    await end_call_1022(saeiv_state)
    procedure = bus.get_state().procedure
    assert procedure.summary == SUMMARY
    assert (procedure.facts, procedure.severity) == (SECOURS_FACTS, "high")


async def test_everything_invalid_is_the_secours_procedure(saeiv_state, fake_claude):
    fake_claude(lambda kw: tool_use("submit_summary", {"oops": 1}))
    await end_call_1022(saeiv_state)
    procedure = bus.get_state().procedure.model_dump(mode="json")
    expected = {
        **load_secours()["procedure"],
        "answers": [None] * 5,
        "steps_done": [],
        **NO_DRIVER_ANSWER_CONFIDENCE,
    }
    assert procedure == expected


async def test_published_event_is_valid_and_carries_the_fields(saeiv_state, fake_claude, seen):  # noqa: F811
    fake_claude(lambda kw: tool_use("submit_summary", proposal(severity="medium")))
    await end_call_1022(saeiv_state)
    (event,) = [e for e in seen if e["type"] == "procedure.proposed"]
    assert event["data"]["severity"] == "medium"
    assert event["data"]["facts"] == FACTS
    json.dumps(event)  # plain JSON


async def test_change_reproposes_with_the_same_facts(saeiv_state, fake_claude, seen):  # noqa: F811
    fake_claude(lambda kw: tool_use("submit_summary", proposal(facts=FACTS[:4], severity="low")))
    await end_call_1022(saeiv_state)
    await command("procedure.change", procedure_id="proc_tram_breakdown")
    first, second = [e["data"] for e in seen if e["type"] == "procedure.proposed"]
    assert first == second and second["severity"] == "low" and second["facts"] == FACTS[:4]


def test_clean_facts_trims_and_collapses_whitespace():
    assert writer.clean_facts([" About   80 passengers ", "No injuries", "Doors closed", "Reset failed"]) == [
        "About 80 passengers",
        "No injuries",
        "Doors closed",
        "Reset failed",
    ]
