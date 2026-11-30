"""Bus publish(): the whole scenario_demo.jsonl folds into the expected State,
and contract violations raise ValueError."""

import json
from pathlib import Path

import pytest

from app import bus
from app.contract import REPO_ROOT

SCENARIO = REPO_ROOT / "contrat" / "scenario_demo.jsonl"


def _scenario_events() -> list[dict]:
    return [
        json.loads(line)
        for line in SCENARIO.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


async def test_scenario_demo_reduces_to_expected_state():
    for event in _scenario_events():
        await bus.publish(event["type"], event["data"])

    state = bus.get_state()

    # 6 actions, all done + verified
    assert len(state.actions) == 6
    assert all(a.status == "done" for a in state.actions)
    assert all(a.verified is True for a in state.actions)

    # 4 calls, all ended
    assert len(state.calls) == 4
    assert all(c.status == "ended" for c in state.calls)
    assert {c.id for c in state.calls} == {
        "call_1022",
        "call_mercier",
        "call_1015",
        "call_recall_1015",
    }

    # controller turns carry their final transcripts
    controller_turns = [
        turn for call in state.calls for turn in call.turns if turn.speaker == "controller"
    ]
    assert controller_turns, "expected controller turns"
    assert all(turn.transcript for turn in controller_turns)
    assert state.calls[0].turns[1].transcript == "1022, Control, go ahead."

    # block cleared, procedure confirmed, recap set, incident present
    # (linkup is not asserted: Linkup is dropped in contrat v1.1, context.linkup is never emitted)
    assert state.block is not None and state.block.status == "cleared"
    assert state.procedure is not None and state.procedure.status == "confirmed"
    assert state.recap is not None and state.recap.incident_id == "inc_1022"
    assert state.incident is not None and state.incident.incident_id == "inc_1022"


async def test_invalid_event_raises_value_error():
    with pytest.raises(ValueError):
        await bus.publish("incident.detected", {"unexpected": "shape"})
    with pytest.raises(ValueError):
        await bus.publish("not.a.real.event", {})
    # state untouched by the rejected events
    assert bus.get_state().incident is None
