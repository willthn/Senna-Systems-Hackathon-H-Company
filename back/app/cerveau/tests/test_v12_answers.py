"""Contract v1.2: Procedure.answers + procedure.question_answered, found by coded rules."""

import pytest

from app import bus, config
from app.cerveau import answers, brain
from conftest import tool_use
from test_brain_flow import SUMMARY, command, scenario, seen  # noqa: F401

PROCEDURE_ID = "proc_tram_breakdown"
FULL_CALL = ["Between République and Drapeau", "80 passengers", "No injuries", "Doors closed", "Reset failed"]


async def play(saeiv_state, until: int | None = 6, *, ended: bool = True) -> None:
    """The 1022 call as the engine plays it: turn 0, 1, ... then ended (current_turn None)."""
    bus.set_decor_state("saeiv", saeiv_state)
    await bus.publish("incident.detected", scenario("incident.detected"))
    await bus.publish("call.inbound", scenario("call.inbound", "id", "call_1022"))
    for turn in range(0, (until if until is not None else -1) + 1):
        await bus.publish("call.updated", {"call_id": "call_1022", "status": "active", "current_turn": turn})
    if ended:
        await bus.publish("call.updated", {"call_id": "call_1022", "status": "ended", "current_turn": None})
    await brain.wait_idle()


def answered(log):
    return [e["data"] for e in log if e["type"] == "procedure.question_answered"]


# ---------------------------------------------------------------- the rules themselves


@pytest.mark.parametrize(
    "text, expected",
    [
        ("I'm stuck between République and Drapeau with about 80 passengers on board.",
         {"location": "Between République and Drapeau", "passengers": "80 passengers"}),
        ("No injuries, doors closed, passengers are calm. I tried a reset, it won't restart.",
         {"injuries": "No injuries", "doors": "Doors closed", "reset": "Reset failed"}),
        ("Nobody is hurt. The doors are still open. I haven't tried a reset yet.",
         {"injuries": "No injuries", "doors": "Doors open", "reset": "No reset attempted"}),
        ("Two passengers are injured, I did a reset and it worked.",
         {"injuries": "2 injured", "reset": "Reset attempted"}),
        ("We are between Foch Gare and Darcy, 120 people on board.",
         {"location": "Between Foch Gare and Darcy", "passengers": "120 passengers"}),
        ("Control, this is tram 1022, service T209.", {}),
        ("Copy Control, staying on board.", {}),
        ("", {}),
    ],
)
def test_detect(text, expected):
    assert answers.detect(text) == expected


def test_questions_are_matched_by_keyword_not_by_position():
    questions = ["Has a reset been attempted?", "Where exactly is the tram?", "Is the sky blue?"]
    found = {"location": "Between A and B", "reset": "Reset failed"}
    assert answers.for_questions(questions, found) == ["Reset failed", "Between A and B", None]


# ---------------------------------------------------------------- on the bus


async def test_full_call_fills_answers_and_emits_the_events_after_the_proposal(saeiv_state, seen):  # noqa: F811
    await play(saeiv_state)
    procedure = bus.get_state().procedure
    assert procedure.answers == FULL_CALL
    order = [e["type"] for e in seen if e["type"].startswith("procedure.")]
    assert order == ["procedure.proposed"] + ["procedure.question_answered"] * 5
    events = answered(seen)
    assert [(e["index"], e["answer"]) for e in events] == list(enumerate(FULL_CALL))
    assert {e["procedure_id"] for e in events} == {PROCEDURE_ID}
    # the proposal itself carries the answers: a reload shows the same thing
    (proposal,) = [e["data"] for e in seen if e["type"] == "procedure.proposed"]
    assert proposal["answers"] == FULL_CALL
    assert len(proposal["answers"]) == len(proposal["questions"])


async def test_unanswered_questions_stay_null_when_the_call_is_cut_short(saeiv_state, seen):  # noqa: F811
    await play(saeiv_state, until=2)  # the driver spoke turns 0 and 2, then the call ended
    assert bus.get_state().procedure.answers == [FULL_CALL[0], FULL_CALL[1], None, None, None]
    assert [e["index"] for e in answered(seen)] == [0, 1]


async def test_no_driver_answer_means_all_null_and_no_event(saeiv_state, seen):  # noqa: F811
    await play(saeiv_state, until=0)
    assert bus.get_state().procedure.answers == [None] * 5
    assert answered(seen) == []


async def test_turn_in_progress_is_not_heard_until_it_is_over(saeiv_state):
    bus.set_decor_state("saeiv", saeiv_state)
    await bus.publish("call.inbound", scenario("call.inbound", "id", "call_1022"))
    await bus.publish("call.updated", {"call_id": "call_1022", "status": "active", "current_turn": 2})
    assert brain._found == {}  # turn 2 (location, passengers) is playing, not finished
    await bus.publish("call.updated", {"call_id": "call_1022", "status": "active", "current_turn": 3})
    assert set(brain._found) == {"location", "passengers"}


async def test_each_question_is_answered_once_even_if_updates_repeat(saeiv_state, seen):  # noqa: F811
    bus.set_decor_state("saeiv", saeiv_state)
    await bus.publish("call.inbound", scenario("call.inbound", "id", "call_1022"))
    for turn in (0, 1, 2, 3, 3, 4, 3, 5, 6):
        await bus.publish("call.updated", {"call_id": "call_1022", "status": "active", "current_turn": turn})
    await bus.publish("call.updated", {"call_id": "call_1022", "status": "ended", "current_turn": None})
    await brain.wait_idle()
    indexes = [e["index"] for e in answered(seen)]
    assert indexes == sorted(set(indexes)) == [0, 1, 2, 3, 4]


async def test_first_answer_wins_when_the_driver_repeats_himself():
    brain._heard.clear()
    brain._found.clear()
    brain._found.setdefault("passengers", "80 passengers")
    for topic, text in answers.detect("About 95 passengers now").items():
        brain._found.setdefault(topic, text)
    assert brain._found["passengers"] == "80 passengers"


async def test_change_keeps_the_answers_and_does_not_repeat_the_events(saeiv_state, seen):  # noqa: F811
    await play(saeiv_state)
    await command("procedure.change", procedure_id=PROCEDURE_ID)
    first, second = [e["data"] for e in seen if e["type"] == "procedure.proposed"]
    assert first["answers"] == second["answers"] == FULL_CALL
    assert len(answered(seen)) == 5  # not emitted again


async def test_answers_do_not_depend_on_claude(saeiv_state, fake_claude):
    fake_claude(lambda kw: tool_use("submit_summary", {"summary": SUMMARY, "facts": ["a b", "c d", "e f", "g h"], "severity": "low"}))
    await play(saeiv_state)
    assert bus.get_state().procedure.answers == FULL_CALL


async def test_reset_forgets_the_answers(saeiv_state):
    await play(saeiv_state)
    await bus.reset_state()
    assert brain._found == {} and brain._heard == set() and brain._last_turn is None
    await play(saeiv_state, until=0)
    assert bus.get_state().procedure.answers == [None] * 5


async def test_other_calls_are_not_listened_to(seen):  # noqa: F811
    await bus.publish("call.outbound", scenario("call.outbound"))
    for turn in (0, 1):
        await bus.publish("call.updated", {"call_id": "call_mercier", "status": "active", "current_turn": turn})
    assert brain._found == {}


async def test_replay_mode_stays_passive(saeiv_state, monkeypatch, seen):  # noqa: F811
    monkeypatch.setattr(config, "MODE", "rejeu")
    await play(saeiv_state)
    assert bus.get_state().procedure is None and answered(seen) == []
