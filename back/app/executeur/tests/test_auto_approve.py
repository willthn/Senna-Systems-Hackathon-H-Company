"""auto_approve: the proposed actions start by themselves, the regulator only validates final clicks."""

import asyncio
import contextvars

import pytest

from app import auto_approve, bus, config, demo_driver
from app.main import app  # noqa: F401  (registers every handler, auto_approve included)
from conftest import demo_actions
from test_executeur_runner import auto_confirm, cmd, propose, status_of, wait_status

H_ACTIONS = ("act_hold_1003", "act_partial_terminus_t2", "act_passenger_message", "act_main_courante_event")
FIVE = (*H_ACTIONS, "act_call_supervisor")


@pytest.fixture
def auto_on(monkeypatch):
    monkeypatch.setenv("AUTO_APPROVE", "on")
    monkeypatch.setenv("AUTO_APPROVE_CALL_SETTLE_S", "0")
    monkeypatch.setattr(auto_approve, "POLL_S", 0.01)


_WHO: contextvars.ContextVar[str] = contextvars.ContextVar("who", default="regulator")


@pytest.fixture
def approvals(monkeypatch):
    """Every action.approve that goes through the bus: (action_id, who), who = "auto" or "regulator"."""
    seen: list[tuple[str, str]] = []
    real_dispatch, real_approve = bus.dispatch_command, auto_approve._approve

    async def spy(raw):
        if raw.get("type") == "action.approve":
            seen.append((raw["data"]["action_id"], _WHO.get()))
        return await real_dispatch(raw)

    async def as_auto(action_id):
        token = _WHO.set("auto")
        try:
            await real_approve(action_id)
        finally:
            _WHO.reset(token)

    monkeypatch.setattr(bus, "dispatch_command", spy)
    monkeypatch.setattr(auto_approve, "_approve", as_auto)
    return seen


async def call_state(call_id: str, status: str) -> None:
    """A call in the state, as the calls engine would leave it."""
    await bus.publish(
        "call.inbound",
        {"id": call_id, "direction": "inbound", "caller": "X", "role": "driver", "vehicle": "1022",
         "service": "T209", "stop": "Drapeau", "status": "ringing",
         "turns": [{"index": 0, "speaker": "driver", "audio": None, "text": "hello"}]},
    )
    if status != "ringing":
        await bus.publish("call.updated", {"call_id": call_id, "status": status, "current_turn": 0 if status == "active" else None})


async def settle(seconds: float = 0.1) -> None:
    await asyncio.sleep(seconds)


# ------------------------------------------------------------------ on / off


async def test_off_leaves_the_actions_proposed(world, monkeypatch):
    monkeypatch.setenv("AUTO_APPROVE", "off")
    for aid in FIVE:
        await propose(aid)
    await settle()
    assert [status_of(aid) for aid in FIVE] == ["proposed"] * 5
    assert not [e for e in world.events if e["type"] == "action.updated"]


@pytest.mark.parametrize("value", ["off", "0", "false", "No", " OFF "])
def test_every_off_spelling_disables_it(monkeypatch, value):
    monkeypatch.setenv("AUTO_APPROVE", value)
    assert auto_approve.enabled() is False


def test_on_by_default_but_never_in_rejeu(monkeypatch):
    monkeypatch.delenv("AUTO_APPROVE", raising=False)
    assert auto_approve.enabled() is True  # the conftest only sets it with setdefault: the code default is on
    monkeypatch.setattr(config, "MODE", "rejeu")
    assert auto_approve.enabled() is False


async def test_on_the_executor_actions_start_at_once_and_only_the_saeiv_final_click_is_asked(world, auto_on, approvals):
    auto_confirm()  # the regulator's one click per tool
    for aid in H_ACTIONS:
        await propose(aid)  # no action.approve from the regulator
    for aid in H_ACTIONS:
        await wait_status(aid, "done")
        assert world.statuses(aid)[0] == "approved"  # straight from the proposal, then the run
    assert sorted(approvals) == sorted((aid, "auto") for aid in H_ACTIONS)
    asked = [e["data"]["action_id"] for e in world.events if e["type"] == "action.confirmation_requested"]
    # SAEIV tools still ask their final click; SIV and main courante are auto-confirmed
    assert sorted(set(asked)) == ["act_hold_1003", "act_partial_terminus_t2"]


async def test_nothing_runs_without_the_final_click_validation(world, auto_on):
    await propose("act_hold_1003")
    await wait_status("act_hold_1003", "awaiting_confirmation")
    await settle()
    assert status_of("act_hold_1003") == "awaiting_confirmation"  # waits for action.confirm_click
    assert not world.states["saeiv"].get("terminus_partiels")
    await cmd("action.confirm_click", action_id="act_hold_1003", approved=True)
    await wait_status("act_hold_1003", "done")


async def test_the_five_actions_of_the_demo_all_end_done_in_order_under_the_cap(world, auto_on, fast_settings):
    fast_settings.max_parallel = 3
    auto_confirm()
    for aid in FIVE:
        await propose(aid)
    for aid in H_ACTIONS:
        await wait_status(aid, "done")
    await wait_status("act_call_supervisor", "running", "done")  # the supervisor call is started

    # the two SAEIV actions share one décor: one session at a time, never overlapping
    def span(aid):
        marks = [(i, e["data"]["status"]) for i, e in enumerate(world.events)
                 if e["type"] == "action.updated" and e["data"]["action_id"] == aid]
        return (next(i for i, st in marks if st == "running"), max(i for i, st in marks if st == "done"))

    (a0, a1), (b0, b1) = span("act_hold_1003"), span("act_partial_terminus_t2")
    assert a1 < b0 or b1 < a0
    # the other two décors ran meanwhile (not behind the SAEIV queue): they started before the first SAEIV ended
    assert span("act_passenger_message")[0] < min(a1, b1) and span("act_main_courante_event")[0] < min(a1, b1)


# ------------------------------------------------------------------ once per action, relaunch, edit


async def test_once_per_action_id(world, auto_on, approvals):
    auto_confirm(approved=False)
    await propose("act_hold_1003")
    await wait_status("act_hold_1003", "stopped")
    assert approvals == [("act_hold_1003", "auto")]
    await propose("act_hold_1003")  # the same id proposed again (an edit republishes it)
    await settle()
    assert status_of("act_hold_1003") == "proposed"  # not started a second time
    assert approvals == [("act_hold_1003", "auto")]


async def test_a_stopped_action_is_relaunched_only_by_the_regulators_retry(world, auto_on, approvals):
    auto_confirm(approved=False)  # refused final click: stopped
    await propose("act_hold_1003")
    await wait_status("act_hold_1003", "stopped")
    runs = len([e for e in world.events if e["type"] == "action.confirmation_requested"])
    await settle()
    assert status_of("act_hold_1003") == "stopped" and runs == 1  # nobody restarts it

    await cmd("action.approve", action_id="act_hold_1003")  # Retry
    await wait_status("act_hold_1003", "stopped")
    asked = len([e for e in world.events if e["type"] == "action.confirmation_requested"])
    assert asked == 2  # exactly one new run, started by the regulator
    assert approvals == [("act_hold_1003", "auto"), ("act_hold_1003", "regulator")]
    # the relaunch re-proposed a clean card: that proposal was not auto-approved either
    await settle()
    assert approvals == [("act_hold_1003", "auto"), ("act_hold_1003", "regulator")]


async def test_a_failed_action_is_not_relaunched_by_itself(world, auto_on, approvals, fast_settings):
    fast_settings.h_mode = "real"  # no décor-API fallback for a hold
    from app.executeur import runner
    from app.executeur.fake_client import FakeHClient

    runner.set_client(FakeHClient(world.effect, step_delay_s=0, fail_attempts=9))
    await propose("act_hold_1003")
    await wait_status("act_hold_1003", "failed")
    await settle()
    assert status_of("act_hold_1003") == "failed"
    assert approvals == [("act_hold_1003", "auto")]


async def test_a_reset_forgets_the_ids(world, auto_on, approvals):
    auto_confirm(approved=False)
    await propose("act_hold_1003")
    await wait_status("act_hold_1003", "stopped")
    await bus.dispatch_command({"type": "demo.reset", "data": {}})
    assert auto_approve._handled == set()
    bus.set_decor_state("saeiv", world.states["saeiv"])
    await propose("act_hold_1003")  # a new demo run proposes it again
    await wait_status("act_hold_1003", "stopped")
    assert approvals == [("act_hold_1003", "auto")] * 2


async def test_an_action_not_proposed_or_of_another_target_is_left_alone(world, auto_on, approvals):
    await propose("act_hold_1003", status="rejected")
    await propose("act_passenger_message", target="passation")
    await settle()
    assert approvals == []


# ------------------------------------------------------------------ the supervisor call waits for the line


async def test_the_call_action_waits_until_no_call_is_ringing_or_active(world, auto_on, approvals):
    await call_state("call_1022", "active")  # the 1022 call is still playing
    await propose("act_call_supervisor")
    await settle(0.15)
    assert status_of("act_call_supervisor") == "proposed"  # waits, nothing started
    assert approvals == [] and "call_mercier" not in [c.id for c in bus.get_state().calls]

    await bus.publish("call.updated", {"call_id": "call_1022", "status": "ended", "current_turn": None})
    await wait_status("act_call_supervisor", "running")
    assert approvals == [("act_call_supervisor", "auto")]
    assert "call_mercier" in [c.id for c in bus.get_state().calls]
    assert world.statuses("act_call_supervisor")[:2] == ["approved", "running"]


async def test_a_ringing_call_holds_it_back_too(world, auto_on):
    await call_state("call_1022", "ringing")
    await propose("act_call_supervisor")
    await settle(0.1)
    assert status_of("act_call_supervisor") == "proposed"
    await bus.publish("call.updated", {"call_id": "call_1022", "status": "ended", "current_turn": None})
    await wait_status("act_call_supervisor", "running")


async def test_the_call_starts_at_once_when_the_line_is_quiet(world, auto_on):
    await propose("act_call_supervisor")
    await wait_status("act_call_supervisor", "running")


async def test_a_quiet_line_must_stay_quiet_for_the_settle_time(world, auto_on, monkeypatch):
    monkeypatch.setenv("AUTO_APPROVE_CALL_SETTLE_S", "0.2")
    await call_state("call_1022", "active")
    await propose("act_call_supervisor")
    await bus.publish("call.updated", {"call_id": "call_1022", "status": "ended", "current_turn": None})
    await settle(0.08)
    assert status_of("act_call_supervisor") == "proposed"  # not yet: the line has only just gone quiet
    await wait_status("act_call_supervisor", "running")


async def test_the_regulator_accepting_the_call_by_hand_while_it_waits_is_not_doubled(world, auto_on, approvals):
    await call_state("call_1022", "active")
    await propose("act_call_supervisor")
    await cmd("action.approve", action_id="act_call_supervisor")  # Accept pressed during the wait
    assert status_of("act_call_supervisor") == "running"
    await bus.publish("call.updated", {"call_id": "call_1022", "status": "ended", "current_turn": None})
    await settle(0.1)
    assert approvals == [("act_call_supervisor", "regulator")]
    assert auto_approve._waiters == {}


async def test_a_reset_cancels_a_waiting_call_action(world, auto_on, approvals):
    await call_state("call_1022", "active")
    await propose("act_call_supervisor")
    assert len(auto_approve._waiters) == 1
    await bus.dispatch_command({"type": "demo.reset", "data": {}})
    assert auto_approve._waiters == {}
    await settle(0.05)
    assert approvals == []


# ------------------------------------------------------------------ the cancel action


async def test_the_cancel_pass_order_action_is_auto_approved_and_its_final_click_still_asked(world, auto_on, approvals):
    assert "act_cancel_pass_1015" in demo_actions()
    await propose("act_cancel_pass_1015")
    await wait_status("act_cancel_pass_1015", "awaiting_confirmation")
    assert approvals == [("act_cancel_pass_1015", "auto")]
    asked = [e for e in world.events if e["type"] == "action.confirmation_requested"]
    assert asked and asked[-1]["data"]["action_id"] == "act_cancel_pass_1015"
    await cmd("action.confirm_click", action_id="act_cancel_pass_1015", approved=True)
    await wait_status("act_cancel_pass_1015", "done")
    assert [o["libelle"] for o in world.states["saeiv"]["ordres"] if "Franchissement" in o["libelle"]] == []


# ------------------------------------------------------------------ the demo driver's rule keeps working


async def test_demo_driver_rule_all_five_done_still_holds(world, auto_on, monkeypatch):
    monkeypatch.setenv("DEMO_AUTO_PASS", "on")
    auto_confirm()
    incident = {"incident_id": "inc_1022", "title": "Tram 1022 immobilised", "vehicle": "1022",
                "location": "REP-DRA V1", "time": "18:42", "summary": "Traction fault."}
    await bus.publish("incident.detected", incident)
    await bus.publish("procedure.proposed", {"procedure_id": "proc_x", "title": "P", "summary": "S",
                                             "questions": [], "steps": []})
    await bus.publish("procedure.confirmed", {"procedure_id": "proc_x"})
    for aid in FIVE:
        await propose(aid)
    for aid in H_ACTIONS:
        await wait_status(aid, "done")
    assert demo_driver._ready_incident(ignore_calls=True) is None  # the call action is not done yet
    assert [a.id for a in demo_driver._demo_actions()] == list(FIVE)
    # the supervisor call plays and ends (what the calls engine does), the five are done
    await bus.publish("action.updated", {"action_id": "act_call_supervisor", "status": "done", "mode": "agent",
                                         "live_url": None, "verified": True})
    assert demo_driver._ready_incident(ignore_calls=True) == "inc_1022"
    demo_driver._cancel()
