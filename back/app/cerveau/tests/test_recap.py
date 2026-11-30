"""Recap: when it fires (once per incident), what it contains.

Default (William, UI test): manual close only, the recap goes out on `incident.close`.
The automatic recap is kept behind RECAP_AUTO=1; the `auto` fixture turns it on.
"""

import pytest

from app import bus
from app.cerveau import brain
from contrat.types import Recap
from test_brain_flow import approve_all_done, command, end_call_1022, proposed, scenario, seen, types  # noqa: F401


def step(action_id: str, status: str, verified=True, mode="agent") -> dict:
    return {"action_id": action_id, "status": status, "mode": mode, "live_url": None, "verified": verified}


async def raise_and_clear_block() -> None:
    await bus.publish("block.alert", scenario("block.alert"))
    await bus.publish("block.cleared", scenario("block.cleared"))


async def propose_cancel() -> None:
    await bus.publish("action.proposed", scenario("action.proposed", "id", "act_cancel_pass_1015"))


@pytest.fixture
def auto(monkeypatch):
    monkeypatch.setenv("RECAP_AUTO", "1")


async def test_no_automatic_recap_by_default_until_incident_close(saeiv_state, seen):
    """Everything done and the block cleared: the cockpit keeps its closing card, no recap."""
    await proposed(saeiv_state)
    await approve_all_done()
    await raise_and_clear_block()
    await propose_cancel()
    await bus.publish("action.updated", step("act_cancel_pass_1015", "done"))
    assert types(seen, "recap") == [] and bus.get_state().recap is None
    out = await command("incident.close", incident_id="inc_1022", resume_time="19:05")
    assert out["results"] == [{"ok": True}]
    (payload,) = types(seen, "recap")
    assert Recap.model_validate(payload).timeline[-2].label == "Service resumed at 19:05"


async def test_no_recap_while_actions_are_pending(saeiv_state, seen, auto):
    await proposed(saeiv_state)
    await approve_all_done(ids={"act_hold_1003", "act_passenger_message"})
    assert types(seen, "recap") == []


async def test_no_recap_before_the_block_even_if_all_actions_are_done(saeiv_state, seen, auto):
    """The demo raises its block after the five actions: no early recap."""
    await proposed(saeiv_state)
    await approve_all_done()
    assert types(seen, "recap") == []


async def test_no_recap_at_block_cleared_before_the_cancel_action_exists(saeiv_state, seen, auto):
    await proposed(saeiv_state)
    await approve_all_done()
    await raise_and_clear_block()
    assert types(seen, "recap") == []  # W4 has not proposed act_cancel_pass_1015 yet
    await propose_cancel()
    assert types(seen, "recap") == []  # proposed is not terminal
    await bus.publish("action.updated", step("act_cancel_pass_1015", "running", None))
    assert types(seen, "recap") == []


async def test_automatic_recap_once_the_cancel_action_is_done(saeiv_state, seen, auto):
    await proposed(saeiv_state)
    await approve_all_done()
    await raise_and_clear_block()
    await propose_cancel()
    await bus.publish("action.updated", step("act_cancel_pass_1015", "done"))
    recaps = types(seen, "recap")
    assert len(recaps) == 1
    recap = Recap.model_validate(recaps[0])
    assert recap.incident_id == "inc_1022"
    assert recap.report_url == "/api/report/inc_1022"
    assert recap.billing.status == "unavailable"
    assert bus.get_state().recap is not None
    # further events never send a second one
    await bus.publish("action.updated", step("act_cancel_pass_1015", "done"))
    await command("incident.close", incident_id="inc_1022")
    assert len(types(seen, "recap")) == 1


async def test_cancel_action_failed_or_stopped_still_counts_as_terminal(saeiv_state, seen, auto):
    await proposed(saeiv_state)
    await approve_all_done()
    await raise_and_clear_block()
    await propose_cancel()
    await bus.publish("action.updated", step("act_cancel_pass_1015", "failed", False))
    assert len(types(seen, "recap")) == 1


async def test_rejected_and_stopped_actions_are_terminal_too(saeiv_state, seen, auto):
    await proposed(saeiv_state)
    await bus.publish("action.updated", step("act_hold_1003", "rejected", None))
    await bus.publish("action.updated", step("act_partial_terminus_t2", "stopped", None))
    await approve_all_done(ids={"act_passenger_message", "act_main_courante_event", "act_call_supervisor"})
    await raise_and_clear_block()
    await propose_cancel()
    await bus.publish("action.updated", step("act_cancel_pass_1015", "done"))
    assert len(types(seen, "recap")) == 1


async def test_recap_content(saeiv_state, seen):
    await proposed(saeiv_state)
    await approve_all_done()
    await raise_and_clear_block()
    await propose_cancel()
    await bus.publish("action.updated", step("act_cancel_pass_1015", "done"))
    await command("incident.close", incident_id="inc_1022")
    recap = Recap.model_validate(types(seen, "recap")[0])
    labels = [t.label for t in recap.timeline]
    assert labels[0].startswith("Incident detected: Tram 1022 immobilised")
    assert "Call answered: driver Julien MARCHAND (tram 1022)" in labels
    assert "Call with driver Julien MARCHAND ended" in labels
    assert "Procedure 'Tram broken down on the line' confirmed" in labels
    assert "Action done: Hold tram 1003 at Godrans Les Halles (verified in SAEIV)" in labels
    assert "Action done: Passenger message on T2 stops (verified in SIV)" in labels
    assert "Action done: Log the incident in the main courante (verified in main courante)" in labels
    assert "Action done: Call field supervisor David MERCIER" in labels
    assert any(label.startswith("Dangerous order detected for tram 1015") for label in labels)
    assert any(label.startswith("Block cleared:") for label in labels)
    assert labels[-1] == "Incident closed, recap generated"
    assert [a.action_id for a in recap.actions] == [
        "act_hold_1003",
        "act_partial_terminus_t2",
        "act_passenger_message",
        "act_main_courante_event",
        "act_call_supervisor",
        "act_cancel_pass_1015",
    ]
    assert all(a.status == "done" for a in recap.actions)
    assert [e.ts for e in recap.timeline] == sorted(e.ts for e in recap.timeline)


async def test_duration_runs_from_incident_detected(saeiv_state, seen):
    await proposed(saeiv_state)
    bus.set_clock("18:52:00")
    await command("incident.close", incident_id="inc_1022")
    recap = Recap.model_validate(types(seen, "recap")[0])
    start = next(e["ts"] for e in seen if e["type"] == "incident.detected")
    h, m, s = (int(x) for x in start.split(":"))
    assert recap.duration_s == 18 * 3600 + 52 * 60 - (h * 3600 + m * 60 + s)
    assert recap.timeline[-1].ts == "18:52:00"


async def test_incident_close_recaps_even_with_actions_pending(saeiv_state, seen):
    await proposed(saeiv_state)
    out = await command("incident.close", incident_id="inc_1022")
    assert out["results"] == [{"ok": True}]
    recap = Recap.model_validate(types(seen, "recap")[0])
    assert all(a.status == "proposed" for a in recap.actions)  # running actions are left as they are
    assert (await command("incident.close", incident_id="inc_1022"))["results"][0].get("ignored")
    assert len(types(seen, "recap")) == 1


async def test_incident_close_unknown_incident(seen):
    assert (await command("incident.close", incident_id="inc_1022"))["results"][0]["ok"] is False
    await bus.publish("incident.detected", scenario("incident.detected"))
    assert (await command("incident.close", incident_id="inc_other"))["results"][0]["ok"] is False
    assert types(seen, "recap") == []


async def test_after_reset_a_new_incident_gets_its_own_recap(saeiv_state, seen):
    await proposed(saeiv_state)
    await command("incident.close", incident_id="inc_1022")
    await bus.reset_state()
    await proposed(saeiv_state)
    await command("incident.close", incident_id="inc_1022")
    assert len(types(seen, "recap")) == 2


async def test_incident_without_block_recaps_automatically_when_configured(saeiv_state, seen, monkeypatch, auto):
    monkeypatch.setenv("RECAP_REQUIRE_BLOCK", "0")
    await proposed(saeiv_state)
    await approve_all_done()
    assert len(types(seen, "recap")) == 1


async def test_recap_is_passive_in_rejeu_mode(saeiv_state, seen, monkeypatch, auto):
    from app import config

    await proposed(saeiv_state)
    monkeypatch.setattr(config, "MODE", "rejeu")
    await approve_all_done()
    await raise_and_clear_block()
    await propose_cancel()
    await bus.publish("action.updated", step("act_cancel_pass_1015", "done"))
    assert types(seen, "recap") == []


def test_block_timeline_line_says_who_stopped_the_tram():
    from app.cerveau.recap import build_timeline

    alert = {"type": "block.alert", "ts": "18:44:20", "data": scenario("block.alert")}

    def label(cleared: dict) -> str:
        chronology = [alert, {"type": "block.cleared", "ts": "18:44:37", "data": cleared}]
        return next(t.label for t in build_timeline(chronology, "18:52:00") if t.label.startswith("Block cleared"))

    base = {"block_id": "block_pass_1015", "resolution": "Whatever the back wrote."}
    assert label({**base, "stopped_by": "regulator"}) == "Block cleared: tram 1015 stopped by the regulator"
    assert (
        label({**base, "stopped_by": "senna"})
        == "Block cleared: tram 1015 stopped by Senna after 10 s without a decision"
    )
    # an older back (no stopped_by): the resolution text, as before
    assert label({**base, "stopped_by": None}) == "Block cleared: Whatever the back wrote."
