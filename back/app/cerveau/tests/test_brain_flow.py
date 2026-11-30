"""Full flow on the bus with fake call / action events and a mocked Claude."""

import asyncio
import json
from pathlib import Path

import pytest

from app import bus, config
from app.cerveau import brain, plan
from app.cerveau.procedures import load_secours
from conftest import tool_use

SCENARIO = Path(__file__).resolve().parents[4] / "contrat" / "scenario_demo.jsonl"
SUMMARY = "Tram 1022 lost traction between République and Drapeau, about 80 passengers, no injuries, reset failed."
# coded fallback when Claude gave no score and the driver answered nothing yet (60 = the floor of the rule)
NO_DRIVER_ANSWER_CONFIDENCE = {
    "confidence": 60,
    "confidence_why": "Chosen from the SAEIV alarm only, nothing confirmed by the driver yet",
    "alternatives": [
        {"procedure_id": "proc_signal_pass_request", "title": "Request to pass a closed signal", "confidence": 10}
    ],
}
HOLD_REASON = "Tram 1003 would queue behind the breakdown; hold it at a platform so passengers can get off."


def scenario(event_type: str, key: str | None = None, value=None) -> dict:
    for line in SCENARIO.read_text(encoding="utf-8").splitlines():
        event = json.loads(line)
        if event["type"] == event_type and (key is None or event["data"].get(key) == value):
            return event["data"]
    raise KeyError(event_type)


@pytest.fixture
def seen():
    """Every published envelope, in order."""
    log: list[dict] = []

    async def record(event: dict) -> None:
        log.append(event)

    bus.on_event("*")(record)
    return log


def types(log: list[dict], event_type: str) -> list[dict]:
    return [e["data"] for e in log if e["type"] == event_type]


async def end_call_1022(saeiv_state) -> None:
    bus.set_decor_state("saeiv", saeiv_state)
    await bus.publish("incident.detected", scenario("incident.detected"))
    await bus.publish("call.inbound", scenario("call.inbound", "id", "call_1022"))
    await bus.publish("call.updated", {"call_id": "call_1022", "status": "active", "current_turn": 0})
    await bus.publish("call.updated", {"call_id": "call_1022", "status": "ended", "current_turn": None})
    await brain.wait_idle()


async def command(type_: str, **data) -> dict:
    return await bus.dispatch_command({"type": type_, "data": data})


async def approve_all_done(ids=None) -> None:
    """What W3 / W4 would do: every action goes to `done`, verified."""
    for action in list(bus.get_state().actions):
        if ids and action.id not in ids:
            continue
        verified = None if action.target == "call" else True
        await bus.publish(
            "action.updated",
            {"action_id": action.id, "status": "done", "mode": "agent", "live_url": None, "verified": verified},
        )


# ---------------------------------------------------------------- procedure


async def test_procedure_proposed_when_call_1022_ends_no_key(saeiv_state, seen):
    await end_call_1022(saeiv_state)
    procedure = bus.get_state().procedure
    assert procedure.status == "proposed"
    # fallback: secours.json, plus the fields the brain always sets (answers sized like the questions)
    expected = {
        **load_secours()["procedure"],
        "answers": [None] * 5,
        "steps_done": [],
        **NO_DRIVER_ANSWER_CONFIDENCE,
    }
    assert procedure.model_dump(mode="json") == expected
    assert procedure.severity == "high" and len(procedure.facts) == 5
    assert len(types(seen, "procedure.proposed")) == 1


async def test_procedure_summary_written_by_claude(saeiv_state, fake_claude):
    client = fake_claude(lambda kw: tool_use("submit_summary", {"summary": SUMMARY}))
    await end_call_1022(saeiv_state)
    procedure = bus.get_state().procedure
    assert procedure.summary == SUMMARY
    # questions and steps stay verbatim from the markdown / scenario
    expected = scenario("procedure.proposed")
    assert procedure.questions == expected["questions"]
    assert procedure.steps == expected["steps"]
    assert procedure.title == expected["title"]
    # Claude got the call transcript and SAEIV facts, not the whole state
    prompt = client.calls[0]["messages"][0]["content"]
    assert "Driver: Control, this is tram 1022" in prompt
    assert "occupied_sections" in prompt and "Chenôve" not in prompt


async def test_gladia_transcript_replaces_scripted_text_in_the_prompt(saeiv_state, fake_claude):
    client = fake_claude(lambda kw: tool_use("submit_summary", {"summary": SUMMARY}))
    bus.set_decor_state("saeiv", saeiv_state)
    await bus.publish("incident.detected", scenario("incident.detected"))
    await bus.publish("call.inbound", scenario("call.inbound", "id", "call_1022"))
    await bus.publish("call.transcript", {"call_id": "call_1022", "index": 1, "text": "1022, go ahead please.", "final": True})
    await bus.publish("call.updated", {"call_id": "call_1022", "status": "active", "current_turn": 0})
    await bus.publish("call.updated", {"call_id": "call_1022", "status": "ended", "current_turn": None})
    await brain.wait_idle()
    assert "Regulator: 1022, go ahead please." in client.calls[0]["messages"][0]["content"]


async def test_procedure_proposed_once_even_if_the_call_ends_twice(saeiv_state, seen):
    await bus.publish("call.inbound", scenario("call.inbound", "id", "call_1022"))
    await bus.publish("call.updated", {"call_id": "call_1022", "status": "active", "current_turn": 0})
    await bus.publish("call.updated", {"call_id": "call_1022", "status": "ended", "current_turn": None})
    await bus.publish("call.updated", {"call_id": "call_1022", "status": "ended", "current_turn": None})
    await brain.wait_idle()
    assert len(types(seen, "procedure.proposed")) == 1


async def test_declined_call_still_proposes_the_procedure_from_saeiv_facts(saeiv_state, seen, fake_claude):
    """"Decline" while it rings: call.hangup on a ringing call ends it without ever being active.
    The procedure must still come, with nothing heard from the driver."""
    client = fake_claude(lambda kw: tool_use("submit_summary", {"summary": SUMMARY}))
    bus.set_decor_state("saeiv", saeiv_state)
    await bus.publish("incident.detected", scenario("incident.detected"))
    await bus.publish("call.inbound", scenario("call.inbound", "id", "call_1022"))
    await bus.publish("call.updated", {"call_id": "call_1022", "status": "ended", "current_turn": None})
    await brain.wait_idle()
    proposed = types(seen, "procedure.proposed")
    assert len(proposed) == 1 and proposed[0]["procedure_id"] == "proc_tram_breakdown"
    # no driver turn was heard: no answers, no transcript for Claude, SAEIV facts only
    assert proposed[0]["answers"] == [None] * len(proposed[0]["questions"])
    assert types(seen, "procedure.question_answered") == []
    prompt = client.calls[0]["messages"][0]["content"]
    assert '"call_transcript": ""' in prompt
    assert "Driver:" not in prompt and "occupied_sections" in prompt
    # the declined call does not block the rest of the flow
    assert (await command("procedure.confirm", procedure_id="proc_tram_breakdown"))["results"][0] == {"ok": True}
    await brain.wait_idle()
    assert len(bus.get_state().actions) == 5


async def test_other_calls_do_not_propose_anything(seen):
    await bus.publish("call.outbound", scenario("call.outbound"))
    await bus.publish("call.updated", {"call_id": "call_mercier", "status": "active", "current_turn": 0})
    await bus.publish("call.updated", {"call_id": "call_mercier", "status": "ended", "current_turn": None})
    await brain.wait_idle()
    assert types(seen, "procedure.proposed") == []


async def test_publisher_is_not_blocked_by_a_slow_claude(saeiv_state, fake_claude):
    release = asyncio.Event()

    async def slow(kw):
        await release.wait()
        return tool_use("submit_summary", {"summary": SUMMARY})

    fake_claude(slow)
    bus.set_decor_state("saeiv", saeiv_state)
    await bus.publish("call.inbound", scenario("call.inbound", "id", "call_1022"))
    await bus.publish("call.updated", {"call_id": "call_1022", "status": "active", "current_turn": 0})
    await asyncio.wait_for(
        bus.publish("call.updated", {"call_id": "call_1022", "status": "ended", "current_turn": None}), 1
    )
    assert bus.get_state().procedure is None  # Claude still thinking
    release.set()
    await brain.wait_idle()
    assert bus.get_state().procedure.summary == SUMMARY


async def test_procedure_change_reproposes_the_same_procedure(saeiv_state, seen):
    await end_call_1022(saeiv_state)
    out = await command("procedure.change", procedure_id="proc_tram_breakdown")
    assert out["results"] == [{"ok": True}]
    assert len(types(seen, "procedure.proposed")) == 2
    assert types(seen, "procedure.proposed")[0] == types(seen, "procedure.proposed")[1]


# ---------------------------------------------------------------- confirm -> actions


async def test_confirm_publishes_confirmed_then_five_actions_in_order(saeiv_state, seen):
    await end_call_1022(saeiv_state)
    await command("procedure.confirm", procedure_id="proc_tram_breakdown")
    await brain.wait_idle()
    kinds = [e["type"] for e in seen if e["type"].startswith(("procedure.", "action."))]
    assert kinds == ["procedure.proposed", "procedure.confirmed"] + ["action.proposed"] * 5
    assert bus.get_state().procedure.status == "confirmed"
    actions = bus.get_state().actions
    assert [a.id for a in actions] == [
        "act_hold_1003",
        "act_partial_terminus_t2",
        "act_passenger_message",
        "act_main_courante_event",
        "act_call_supervisor",
    ]
    assert [a.target for a in actions] == ["saeiv", "saeiv", "siv", "main_courante", "call"]
    # no Claude: coded reasons; every payload equals the scenario's actions
    assert [a.model_dump(mode="json") for a in actions] == load_secours()["actions"]


async def test_confirm_with_claude_reasons(saeiv_state, fake_claude):
    def handler(kw):
        if kw["tool_choice"]["name"] == "submit_summary":
            return tool_use("submit_summary", {"summary": SUMMARY})
        ids = [i for i in kw["tools"][0]["input_schema"]["properties"]["reasons"]["properties"]]
        return tool_use("submit_reasons", {"reasons": {"act_hold_1003": HOLD_REASON, **{i: "short" for i in ids[1:]}}})

    client = fake_claude(handler)
    await end_call_1022(saeiv_state)
    await command("procedure.confirm", procedure_id="proc_tram_breakdown")
    await brain.wait_idle()
    by_id = {a.id: a for a in bus.get_state().actions}
    assert by_id["act_hold_1003"].reason == HOLD_REASON  # valid reason kept
    assert by_id["act_partial_terminus_t2"].reason.startswith("T2 is cut between")  # invalid -> coded
    # Claude never touches the exact H-agent text
    assert [a.instruction for a in by_id.values()] == [a["instruction"] for a in load_secours()["actions"]]
    assert len(client.calls) == 2  # summary, reasons


async def test_confirm_when_claude_fails_uses_coded_actions(saeiv_state, fake_claude):
    def boom(kw):
        raise RuntimeError("down")

    fake_claude(boom)
    await end_call_1022(saeiv_state)
    await command("procedure.confirm", procedure_id="proc_tram_breakdown")
    await brain.wait_idle()
    assert [a.model_dump(mode="json") for a in bus.get_state().actions] == load_secours()["actions"]


async def test_held_tram_comes_from_the_state_at_proposal_time(saeiv_state, live_hold):
    for r in saeiv_state["rames"]:
        if r["parc"] == "1003":
            r["position"], r["vers"] = "FOC", "DAR"
    await end_call_1022(saeiv_state)
    await command("procedure.confirm", procedure_id="proc_tram_breakdown")
    await brain.wait_idle()
    hold = bus.get_state().actions[0]
    assert hold.id == "act_hold_1003" and hold.fields["Arrêt"] == "DAR - Darcy"


async def test_held_tram_is_pinned_by_default(saeiv_state):
    for r in saeiv_state["rames"]:
        if r["parc"] == "1003":
            r["position"], r["vers"] = "FOC", "DAR"
    await end_call_1022(saeiv_state)
    await command("procedure.confirm", procedure_id="proc_tram_breakdown")
    await brain.wait_idle()
    hold = bus.get_state().actions[0]
    assert hold.id == "act_hold_1003" and hold.fields["Arrêt"] == "GOD - Godrans Les Halles"


async def test_confirm_without_state_or_twice(saeiv_state, seen):
    assert (await command("procedure.confirm", procedure_id="proc_tram_breakdown"))["results"][0]["ok"] is False
    await end_call_1022(saeiv_state)
    assert (await command("procedure.confirm", procedure_id="proc_other"))["results"][0]["ok"] is False
    await command("procedure.confirm", procedure_id="proc_tram_breakdown")
    await command("procedure.confirm", procedure_id="proc_tram_breakdown")
    await brain.wait_idle()
    assert len(types(seen, "action.proposed")) == 5
    assert len(types(seen, "procedure.confirmed")) == 1
    # the regulator can no longer change a confirmed procedure
    assert "ignored" in (await command("procedure.change", procedure_id="proc_tram_breakdown"))["results"][0]


async def test_no_saeiv_state_still_proposes_the_readme_fallback():
    # decor_state("saeiv") is None (observer down): 1003 at GOD
    await bus.publish("incident.detected", scenario("incident.detected"))
    await bus.publish("call.inbound", scenario("call.inbound", "id", "call_1022"))
    await bus.publish("call.updated", {"call_id": "call_1022", "status": "active", "current_turn": 0})
    await bus.publish("call.updated", {"call_id": "call_1022", "status": "ended", "current_turn": None})
    await brain.wait_idle()
    await command("procedure.confirm", procedure_id="proc_tram_breakdown")
    await brain.wait_idle()
    assert bus.get_state().actions[0].fields["Arrêt"] == "GOD - Godrans Les Halles"


# ---------------------------------------------------------------- action.edit


async def proposed(saeiv_state) -> None:
    await end_call_1022(saeiv_state)
    await command("procedure.confirm", procedure_id="proc_tram_breakdown")
    await brain.wait_idle()


async def test_edit_republishes_the_same_action_id(saeiv_state, seen):
    await proposed(saeiv_state)
    out = await command("action.edit", action_id="act_hold_1003", fields={"Durée (mn)": "15"})
    assert out["results"] == [{"ok": True}]
    actions = bus.get_state().actions
    assert len(actions) == 5  # replaced, not appended
    hold = actions[0]
    assert hold.fields["Durée (mn)"] == "15" and "Durée 15 mn" in hold.instruction
    assert types(seen, "action.proposed")[-1]["instruction"] == hold.instruction


async def test_edit_only_while_proposed(saeiv_state):
    await proposed(saeiv_state)
    await bus.publish(
        "action.updated",
        {"action_id": "act_hold_1003", "status": "running", "mode": "agent", "live_url": None, "verified": None},
    )
    out = await command("action.edit", action_id="act_hold_1003", fields={"Durée (mn)": "15"})
    assert out["results"][0]["ok"] is False
    assert bus.get_state().actions[0].fields["Durée (mn)"] == "10"


async def test_edit_rejects_bad_input_and_foreign_actions(saeiv_state, seen):
    await proposed(saeiv_state)
    before = len(types(seen, "action.proposed"))
    bad = [
        ("act_hold_1003", {"Durée (mn)": "abc"}),
        ("act_hold_1003", {"Unknown": "x"}),
        ("act_call_supervisor", {"Talky": "70"}),
        ("act_cancel_pass_1015", {"Ordre": "x"}),  # W3/W4's action, not ours
        ("act_missing", {"a": "b"}),
    ]
    for action_id, fields in bad:
        assert (await command("action.edit", action_id=action_id, fields=fields))["results"][0]["ok"] is False
    assert len(types(seen, "action.proposed")) == before


# ---------------------------------------------------------------- reset / rejeu


async def test_reset_clears_everything_and_allows_a_second_run(saeiv_state, seen):
    await proposed(saeiv_state)
    await bus.reset_state()
    assert bus.get_state().procedure is None and bus.get_state().actions == []
    await end_call_1022(saeiv_state)  # a fresh demo works again
    assert bus.get_state().procedure.status == "proposed"
    await command("procedure.confirm", procedure_id="proc_tram_breakdown")
    await brain.wait_idle()
    assert len(bus.get_state().actions) == 5


async def test_reset_cancels_a_pending_claude_call(saeiv_state, fake_claude):
    started = asyncio.Event()

    async def hang(kw):
        started.set()
        await asyncio.sleep(30)

    fake_claude(hang)
    bus.set_decor_state("saeiv", saeiv_state)
    await bus.publish("call.inbound", scenario("call.inbound", "id", "call_1022"))
    await bus.publish("call.updated", {"call_id": "call_1022", "status": "active", "current_turn": 0})
    await bus.publish("call.updated", {"call_id": "call_1022", "status": "ended", "current_turn": None})
    await started.wait()
    await bus.reset_state()
    await asyncio.wait_for(brain.wait_idle(), 1)
    assert bus.get_state().procedure is None


async def test_brain_is_passive_in_rejeu_mode(saeiv_state, monkeypatch, seen):
    """The replayed scenario already carries the brain's events."""
    monkeypatch.setattr(config, "MODE", "rejeu")
    await end_call_1022(saeiv_state)
    assert types(seen, "procedure.proposed") == []
