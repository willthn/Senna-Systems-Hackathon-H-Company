"""Early proposal (driver's 2nd message over), progressive answers, Claude's confidence + coded growth."""

import json

import pytest
from pydantic import ValidationError

from app import bus
from app.cerveau import brain, confidence, writer
from app.cerveau.procedures import procedure_index
from conftest import tool_use
from contrat.types import State
from test_brain_flow import SUMMARY, command, scenario, seen  # noqa: F401

PID = "proc_tram_breakdown"
OTHER = "proc_signal_pass_request"
EARLY = ["Between République and Drapeau", "80 passengers", None, None, None]
FULL = ["Between République and Drapeau", "80 passengers", "No injuries", "Doors closed", "Reset failed"]
WHY = "Traction loss reported, 80 passengers, tram stopped between two stops"


async def start(saeiv_state) -> None:
    bus.set_decor_state("saeiv", saeiv_state)
    await bus.publish("incident.detected", scenario("incident.detected"))
    await bus.publish("call.inbound", scenario("call.inbound", "id", "call_1022"))


async def turn(n: int | None, status: str = "active") -> None:
    await bus.publish("call.updated", {"call_id": "call_1022", "status": status, "current_turn": n})
    await brain.wait_idle()


async def play_to(saeiv_state, last: int) -> None:
    await start(saeiv_state)
    for n in range(last + 1):
        await turn(n)


def of(log, kind):
    return [e["data"] for e in log if e["type"] == kind]


def claude_says(**over):
    payload = {
        "summary": SUMMARY,
        "facts": ["Tram 1022 stopped", "Traction lost", "About 80 passengers", "Section REP-DRA V1 occupied"],
        "severity": "high",
        "confidence": 82,
        "confidence_why": WHY,
        "alternatives": [{"procedure_id": OTHER, "confidence": 7}],
        **over,
    }
    return lambda kw: tool_use("submit_summary", payload)


# ---------------------------------------------------------------- early proposal


async def test_proposed_when_the_second_driver_message_is_over_not_before(saeiv_state, seen, fake_claude):  # noqa: F811
    fake_claude(claude_says())
    await start(saeiv_state)
    for n in (0, 1, 2):
        await turn(n)
        assert bus.get_state().procedure is None  # turn 2 is still playing
    await turn(3)
    procedure = bus.get_state().procedure
    assert procedure is not None and procedure.status == "proposed"
    assert procedure.answers == EARLY  # what is known at that moment
    assert [e["type"] for e in seen if e["type"].startswith("procedure.")] == (
        ["procedure.proposed"] + ["procedure.question_answered"] * 2
    )
    assert bus.get_state().calls[0].status == "active"  # the call is still going on


async def test_claude_only_gets_what_has_been_heard_so_far(saeiv_state, fake_claude):
    client = fake_claude(claude_says())
    await play_to(saeiv_state, 3)
    prompt = client.calls[0]["messages"][0]["content"]
    assert "about 80 passengers" in prompt  # driver turn 2
    assert "No injuries" not in prompt and "tried a reset" not in prompt  # driver turn 4: not heard yet
    assert "Any injuries? Doors?" not in prompt  # turn 3: the regulator is speaking now
    assert '"call_in_progress": true' in prompt


async def test_proposed_once_per_incident(saeiv_state, seen, fake_claude):  # noqa: F811
    fake_claude(claude_says())
    await start(saeiv_state)
    for n in (0, 1, 2, 3, 3, 4, 3, 5, 6):
        await turn(n)
    await turn(None, "ended")
    await turn(None, "ended")
    assert len(of(seen, "procedure.proposed")) == 1


async def test_early_proposal_while_claude_is_still_thinking_is_not_doubled(saeiv_state, seen, fake_claude):  # noqa: F811
    import asyncio

    release = asyncio.Event()

    async def slow(kw):
        await release.wait()
        return tool_use("submit_summary", {"summary": SUMMARY})

    fake_claude(slow)
    await start(saeiv_state)
    for n in (0, 1, 2, 3, 4, 5, 6):  # the call goes on while Claude thinks
        await bus.publish("call.updated", {"call_id": "call_1022", "status": "active", "current_turn": n})
    await bus.publish("call.updated", {"call_id": "call_1022", "status": "ended", "current_turn": None})
    assert bus.get_state().procedure is None
    release.set()
    await brain.wait_idle()
    assert len(of(seen, "procedure.proposed")) == 1
    assert bus.get_state().procedure.answers == FULL  # everything heard by then is in the proposal
    assert sorted(e["index"] for e in of(seen, "procedure.question_answered")) == [0, 1, 2, 3, 4]  # once each


async def test_fallback_a_call_that_ends_before_turn_3_proposes_at_the_end(saeiv_state, seen):  # noqa: F811
    await play_to(saeiv_state, 2)
    assert bus.get_state().procedure is None
    await turn(None, "ended")
    assert len(of(seen, "procedure.proposed")) == 1
    assert bus.get_state().procedure.answers == EARLY  # turn 2 was over when the call ended


async def test_fallback_declined_call_proposes_at_the_end(saeiv_state, seen):  # noqa: F811
    await start(saeiv_state)
    await turn(None, "ended")
    assert len(of(seen, "procedure.proposed")) == 1
    assert bus.get_state().procedure.answers == [None] * 5


async def test_proposal_turn_zero_means_only_at_the_end(saeiv_state, seen, monkeypatch):  # noqa: F811
    monkeypatch.setenv("PROPOSAL_TURN", "0")
    await play_to(saeiv_state, 6)
    assert bus.get_state().procedure is None
    await turn(None, "ended")
    assert len(of(seen, "procedure.proposed")) == 1
    assert bus.get_state().procedure.answers == FULL


async def test_early_proposal_when_claude_fails_uses_secours_text_and_coded_confidence(saeiv_state):
    await play_to(saeiv_state, 3)  # no API key: Claude unavailable
    procedure = bus.get_state().procedure
    assert procedure.summary.startswith("Tram 1022 (SV T209) lost traction")  # secours.json
    assert procedure.confidence == 74  # 60 + 35 x 2/5
    assert procedure.confidence_why == "2 of 5 facts confirmed: Between République and Drapeau, 80 passengers"
    assert [(a.procedure_id, a.confidence) for a in procedure.alternatives] == [(OTHER, 10)]


# ---------------------------------------------------------------- progressive answers


async def test_answers_arrive_with_their_turn_and_end_at_five(saeiv_state, seen, fake_claude):  # noqa: F811
    fake_claude(claude_says())
    await play_to(saeiv_state, 3)
    assert len(of(seen, "procedure.question_answered")) == 2
    await turn(4)  # driver turn 4 is playing: its answers are not known yet
    assert len(of(seen, "procedure.question_answered")) == 2
    await turn(5)
    assert bus.get_state().procedure.answers == FULL
    await turn(6)
    await turn(None, "ended")
    events = of(seen, "procedure.question_answered")
    assert [(e["index"], e["answer"]) for e in events] == list(enumerate(FULL))  # each once, in order
    assert bus.get_state().procedure.answers == FULL  # 5/5 after the call, as before


async def test_a_client_that_reloads_mid_call_gets_the_partial_answers_and_score(saeiv_state, fake_claude):
    fake_claude(claude_says())
    await play_to(saeiv_state, 3)
    snapshot = json.loads(bus.get_state().model_dump_json())  # what state.full would carry
    restored = State.model_validate(snapshot).procedure
    assert restored.answers == EARLY
    assert (restored.confidence, restored.confidence_why) == (82, WHY)
    await turn(4)
    await turn(5)  # more answers arrive after the reload
    snapshot = json.loads(bus.get_state().model_dump_json())
    restored = State.model_validate(snapshot).procedure
    assert restored.answers == FULL and restored.confidence == 95


async def test_procedure_change_mid_call_keeps_answers_and_score_and_repeats_nothing(saeiv_state, seen, fake_claude):  # noqa: F811
    fake_claude(claude_says())
    await play_to(saeiv_state, 5)
    before = len(of(seen, "procedure.question_answered"))
    await command("procedure.change", procedure_id=PID)
    first, second = of(seen, "procedure.proposed")
    assert second["answers"] == FULL and second["confidence"] == 95 and first["answers"] == EARLY
    assert len(of(seen, "procedure.question_answered")) == before


# ---------------------------------------------------------------- confidence


async def test_claude_confidence_is_published_with_the_proposal(saeiv_state, seen, fake_claude):  # noqa: F811
    client = fake_claude(claude_says())
    await play_to(saeiv_state, 3)
    (proposal,) = of(seen, "procedure.proposed")
    assert proposal["procedure_id"] == PID  # the proposed procedure stays the one with a plan
    assert (proposal["confidence"], proposal["confidence_why"]) == (82, WHY)
    assert proposal["alternatives"] == [{"procedure_id": OTHER, "title": "Request to pass a closed signal", "confidence": 7}]
    assert len(client.calls) == 1  # one call: text + score
    payload = json.loads(client.calls[0]["messages"][0]["content"].removeprefix("<data>").removesuffix("</data>"))
    assert {p["procedure_id"] for p in payload["available_procedures"]} == set(procedure_index())
    assert all(p["summary"] for p in payload["available_procedures"])


async def test_confidence_grows_with_the_answers_by_the_coded_rule_without_a_new_llm_call(saeiv_state, seen, fake_claude):  # noqa: F811
    client = fake_claude(claude_says(confidence=82))
    await play_to(saeiv_state, 3)
    assert of(seen, "procedure.confidence_updated") == []  # coded 74 < Claude's 82: nothing to raise
    await turn(4)
    assert of(seen, "procedure.confidence_updated") == []  # turn 4 is not over
    await turn(5)  # injuries, doors, reset
    (update,) = of(seen, "procedure.confidence_updated")
    assert update["procedure_id"] == PID and update["confidence"] == 95
    assert update["confidence_why"].startswith("5 of 5 facts confirmed: Between République and Drapeau")
    assert len(of(seen, "procedure.proposed")) == 1  # the cockpit never has to reset its choice
    assert len(client.calls) == 1
    procedure = bus.get_state().procedure
    assert (procedure.confidence, procedure.confidence_why) == (update["confidence"], update["confidence_why"])
    await turn(6)
    await turn(None, "ended")
    assert len(of(seen, "procedure.confidence_updated")) == 1  # nothing more to raise


async def test_confidence_never_goes_down(saeiv_state, seen, fake_claude):  # noqa: F811
    fake_claude(claude_says(confidence=97))
    await play_to(saeiv_state, 6)
    await turn(None, "ended")
    assert of(seen, "procedure.confidence_updated") == []
    assert bus.get_state().procedure.confidence == 97


async def test_coded_fallback_grows_step_by_step(saeiv_state, seen):  # noqa: F811
    await play_to(saeiv_state, 3)
    assert bus.get_state().procedure.confidence == 74
    await turn(4)
    await turn(5)
    await turn(6)
    await turn(None, "ended")
    updates = of(seen, "procedure.confidence_updated")
    assert [u["confidence"] for u in updates] == [95]
    assert bus.get_state().procedure.confidence == 95


async def test_declined_call_confidence_is_the_floor_of_the_rule(saeiv_state):
    await start(saeiv_state)
    await turn(None, "ended")
    procedure = bus.get_state().procedure
    assert procedure.confidence == 60 and "SAEIV" in procedure.confidence_why


async def test_reset_forgets_the_confidence(saeiv_state, fake_claude):
    fake_claude(claude_says(confidence=90))
    await play_to(saeiv_state, 3)
    await bus.reset_state()
    assert brain._confidence is None and brain._announced == set()
    await play_to(saeiv_state, 3)
    assert bus.get_state().procedure.confidence == 90


# ---------------------------------------------------------------- Claude's output is validated


@pytest.mark.parametrize(
    "bad, expected",
    [
        (150, 100), (-5, 0), (85.0, 85), (0, 0), (100, 100),
        (85.5, None), ("85", None), (True, None), (None, None), ([85], None),
    ],
)
def test_clean_confidence(bad, expected):
    assert writer.clean_confidence(bad) == expected


def test_clean_why_is_one_line_capped_at_140():
    assert writer.clean_why("  Traction   loss\nreported ") == "Traction loss reported"
    long = writer.clean_why("evidence " * 40)
    assert long is not None and len(long) <= 140 and long.endswith("…")
    assert writer.clean_why("") is None and writer.clean_why("  ") is None and writer.clean_why(5) is None


def test_clean_alternatives_checks_ids_and_reads_titles_from_the_markdown():
    index = procedure_index()
    ok = writer.clean_alternatives([{"procedure_id": OTHER, "confidence": 250, "title": "made up"}], index)
    assert ok == [{"procedure_id": OTHER, "title": "Request to pass a closed signal", "confidence": 100}]
    for bad in (
        [{"procedure_id": "proc_unknown", "confidence": 5}],
        [{"procedure_id": PID, "confidence": 5}],  # the proposed one is not an alternative
        [{"procedure_id": OTHER, "confidence": 5}, {"procedure_id": OTHER, "confidence": 6}],
        [{"procedure_id": OTHER, "confidence": "high"}],
        [{"procedure_id": OTHER}],
        ["proc_signal_pass_request"],
        "none",
        None,
    ):
        assert writer.clean_alternatives(bad, index) is None
    assert writer.clean_alternatives([], index) == []


@pytest.mark.parametrize(
    "bad",
    [
        {"confidence": "very high"},
        {"confidence": None},
        {"confidence": 55.5},
    ],
)
async def test_invalid_confidence_falls_back_to_the_coded_rule(saeiv_state, fake_claude, bad):
    fake_claude(claude_says(**bad))
    await play_to(saeiv_state, 3)
    procedure = bus.get_state().procedure
    assert procedure.confidence == 74 and procedure.confidence_why.startswith("2 of 5 facts confirmed")
    assert procedure.summary == SUMMARY  # the valid parts are kept


async def test_invalid_why_uses_the_coded_sentence_but_keeps_claudes_score(saeiv_state, fake_claude):
    fake_claude(claude_says(confidence=90, confidence_why=""))
    await play_to(saeiv_state, 3)
    procedure = bus.get_state().procedure
    assert procedure.confidence == 90 and procedure.confidence_why.startswith("2 of 5 facts confirmed")


async def test_out_of_range_score_is_clamped(saeiv_state, fake_claude):
    fake_claude(claude_says(confidence=180))
    await play_to(saeiv_state, 3)
    assert bus.get_state().procedure.confidence == 100


async def test_invalid_alternatives_use_the_fixed_low_score(saeiv_state, fake_claude):
    fake_claude(claude_says(alternatives=[{"procedure_id": "proc_unknown", "confidence": 50}]))
    await play_to(saeiv_state, 3)
    procedure = bus.get_state().procedure
    assert procedure.confidence == 82  # the score is kept
    assert [(a.procedure_id, a.confidence) for a in procedure.alternatives] == [(OTHER, 10)]


async def test_long_why_from_claude_is_capped(saeiv_state, fake_claude):
    fake_claude(claude_says(confidence_why="Traction loss reported, " * 30))
    await play_to(saeiv_state, 3)
    assert len(bus.get_state().procedure.confidence_why) <= 140


async def test_schema_asks_for_the_score_and_only_other_procedures_as_alternatives(saeiv_state, fake_claude):
    client = fake_claude(claude_says())
    await play_to(saeiv_state, 3)
    schema = client.calls[0]["tools"][0]["input_schema"]
    for key in ("confidence", "confidence_why", "alternatives"):
        assert key in schema["required"]
    assert schema["properties"]["alternatives"]["items"]["properties"]["procedure_id"]["enum"] == [OTHER]


# ---------------------------------------------------------------- the coded rule


def test_coded_rule_scales_from_60_to_95_and_is_monotonic():
    scores = [confidence.coded_confidence([("x" if i < n else None) for i in range(5)])[0] for n in range(6)]
    assert scores == [60, 67, 74, 81, 88, 95]


def test_coded_why_names_the_known_facts_within_140_chars():
    _, why = confidence.coded_confidence(FULL)
    assert why.startswith("5 of 5 facts confirmed: ") and len(why) <= 140
    assert confidence.coded_confidence([None] * 5) == (60, "Chosen from the SAEIV alarm only, nothing confirmed by the driver yet")


# ---------------------------------------------------------------- contract


async def test_confidence_updated_event_is_validated_and_folded_into_the_state(saeiv_state):
    await play_to(saeiv_state, 3)
    await bus.publish("procedure.confidence_updated", {"procedure_id": PID, "confidence": 99, "confidence_why": "ok"})
    assert bus.get_state().procedure.confidence == 99
    await bus.publish("procedure.confidence_updated", {"procedure_id": "proc_other", "confidence": 10, "confidence_why": "no"})
    assert bus.get_state().procedure.confidence == 99  # another procedure: ignored
    for bad in (101, -1):
        with pytest.raises(ValidationError):
            await bus.publish("procedure.confidence_updated", {"procedure_id": PID, "confidence": bad, "confidence_why": "x"})


async def test_old_procedure_without_the_new_fields_is_still_valid():
    await bus.publish("procedure.proposed", {**scenario("procedure.proposed")})  # replay-style
    procedure = bus.get_state().procedure
    assert procedure.confidence == 88 and procedure.alternatives[0].procedure_id == OTHER
    legacy = {k: v for k, v in scenario("procedure.proposed").items() if k not in ("confidence", "confidence_why", "alternatives")}
    await bus.publish("procedure.proposed", legacy)
    procedure = bus.get_state().procedure
    assert (procedure.confidence, procedure.confidence_why, procedure.alternatives) == (None, None, [])


# ------------------------------------------------- a slow Claude must not hold the popup back


async def test_a_slow_claude_does_not_delay_the_early_proposal(saeiv_state, seen, fake_claude, monkeypatch):  # noqa: F811
    import asyncio

    monkeypatch.setenv("PROPOSAL_WAIT_S", "0.05")
    release = asyncio.Event()

    async def slow(kw):
        await release.wait()
        return claude_says(confidence=99)(kw)

    fake_claude(slow)
    await start(saeiv_state)
    for n in (0, 1, 2, 3):
        await bus.publish("call.updated", {"call_id": "call_1022", "status": "active", "current_turn": n})
    await asyncio.sleep(0.3)  # Claude is still thinking, but the proposal must be out
    procedure = bus.get_state().procedure
    assert procedure is not None and procedure.status == "proposed"
    assert procedure.confidence == 74  # the coded rule on the 2 answers known at that moment
    assert len(of(seen, "procedure.proposed")) == 1
    release.set()
    await brain.wait_idle()
    assert len(of(seen, "procedure.proposed")) == 1  # never sent twice
    assert bus.get_state().procedure.confidence == 99  # Claude's score arrives as an update
    assert of(seen, "procedure.confidence_updated")[-1]["confidence"] == 99
