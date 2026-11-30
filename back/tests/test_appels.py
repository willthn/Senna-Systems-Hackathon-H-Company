"""W4: calls engine, scenario flows (1022 / 1015 / recall / supervisor) and the safety wiring.

No network: the SAEIV is the fake one mounted by the app (MODE=simule), reached through an
ASGI transport; polling is simulated by feeding `ingest()` with its snapshots.
"""

import asyncio
import copy
import json

import httpx
import pytest

from app import bus
from app.appels import engine, flows, saeiv
from app.appels.scripts import load_call
from app.contract import REPO_ROOT, Action
from app.main import app
from app.observateurs import ingest
from app.sim import decors

SCENARIO = [
    json.loads(line)
    for line in (REPO_ROOT / "contrat" / "scenario_demo.jsonl").read_text(encoding="utf-8").splitlines()
    if line.strip()
]

CAPTURES = REPO_ROOT / "back" / "app" / "regles" / "tests" / "fixtures"

FRANCHISSEMENT = "Franchissement 1015 - République V1 - Reprise normale (radio)"


@pytest.fixture(autouse=True)
def fake_saeiv_client():
    """SAEIV POSTs go to the fake SAEIV mounted in the app (never the network)."""
    saeiv.set_client(httpx.AsyncClient(transport=httpx.ASGITransport(app=app)))
    yield
    saeiv.set_client(None)


@pytest.fixture
def load():
    """load("cap_4") -> the captured live SAEIV state (shared with the regles tests)."""

    def _load(prefix: str) -> dict:
        (path,) = CAPTURES.glob(f"{prefix}_*.json")
        return json.loads(path.read_text(encoding="utf-8"))

    return _load


@pytest.fixture
def events():
    seen: list[dict] = []

    @bus.on_event("*")
    async def _record(envelope):
        seen.append(envelope)

    return seen


async def poll() -> None:
    """One observer tick against the fake SAEIV."""
    await ingest("saeiv", copy.deepcopy(decors.saeiv.snapshot()))


async def cmd(type_: str, **data) -> dict:
    return await bus.dispatch_command({"type": type_, "data": data})


async def post(step: str) -> None:
    """What the human /admin page does on the fake SAEIV, then one poll."""
    decors.saeiv.scenario(step)
    await poll()


def types(events, *prefixes) -> list[str]:
    return [e["type"] for e in events if e["type"].startswith(prefixes)]


def of(events, type_, **match) -> list[dict]:
    return [
        e["data"]
        for e in events
        if e["type"] == type_ and all(e["data"].get(k) == v for k, v in match.items())
    ]


async def play_call(call_id: str, first: int = 0) -> None:
    """The front finishing every turn from `first` to the end."""
    call = next(c for c in bus.get_state().calls if c.id == call_id)
    for turn in call.turns[first:]:
        await cmd("call.turn_ended", call_id=call_id, index=turn.index)


async def reach_1015_request() -> None:
    await post("panne_1022")
    decors.saeiv.scenario("demande_franchissement_1015")
    decors.saeiv._sim += decors.FakeSaeiv.DEMANDE_ARRIVAL_S + 1
    await poll()


# ------------------------------------------------------------------ scripts


def test_scripts_match_the_audio_folders():
    for call_id, direction, n_turns in (
        ("call_1022", "inbound", 7),
        ("call_1015", "inbound", 3),
        ("call_recall_1015", "outbound", 2),
        ("call_mercier", "outbound", 2),
    ):
        call = load_call(call_id)
        assert call.direction == direction and call.status == "ringing"
        assert len(call.turns) == n_turns
        assert all(t.transcript is None for t in call.turns)
    assert [t.speaker for t in load_call("call_1015").turns] == ["driver", "controller", "driver"]
    assert load_call("call_nope") is None


# ------------------------------------------------------------------ 1022 call


async def test_1022_call_matches_the_scenario(events):
    await post("panne_1022")
    # incident.detected first, then the call rings
    assert types(events, "incident", "call") == ["incident.detected", "call.inbound"]
    (call,) = of(events, "call.inbound")
    expected = next(e["data"] for e in SCENARIO if e["type"] == "call.inbound" and e["data"]["id"] == "call_1022")
    assert call == expected

    await poll()  # same step again: no second ring
    assert len(of(events, "call.inbound")) == 1

    await cmd("call.answer", call_id="call_1022")
    await cmd("call.answer", call_id="call_1022")  # duplicate ignored
    await cmd("call.turn_ended", call_id="call_1022", index=3)  # stale / not current: ignored
    await play_call("call_1022")
    await cmd("call.turn_ended", call_id="call_1022", index=6)  # call over: ignored

    updates = of(events, "call.updated")
    expected_updates = [
        e["data"] for e in SCENARIO if e["type"] == "call.updated" and e["data"]["call_id"] == "call_1022"
    ]
    assert updates == expected_updates
    assert bus.get_state().calls[0].status == "ended"


async def test_transcript_is_republished_for_controller_turns_only(events):
    await post("panne_1022")
    await cmd("call.answer", call_id="call_1022")
    partial = {"call_id": "call_1022", "index": 1, "text": "1022, Control, go", "final": False}
    final = {**partial, "text": "1022, Control, go ahead.", "final": True}
    await cmd("call.transcript", **partial)
    await cmd("call.transcript", **final)
    await cmd("call.transcript", **{**final, "index": 0})  # driver turn: ignored
    await cmd("call.transcript", **{**final, "call_id": "call_unknown"})
    assert of(events, "call.transcript") == [partial, final]
    await cmd("call.transcript", **final)  # the same final text sent again: published once only
    await cmd("call.transcript", **{**final, "text": "1022, Control, go ahead!"})
    assert of(events, "call.transcript") == [partial, final]
    assert bus.get_state().calls[0].turns[1].transcript == "1022, Control, go ahead."
    assert bus.get_state().calls[0].turns[0].transcript is None


async def test_hangup_ends_the_call(events):
    await post("panne_1022")
    await cmd("call.answer", call_id="call_1022")
    await cmd("call.hangup", call_id="call_1022")
    await cmd("call.hangup", call_id="call_1022")
    assert of(events, "call.updated")[-1] == {"call_id": "call_1022", "status": "ended", "current_turn": None}
    assert len(of(events, "call.updated")) == 2


# ------------------------------------------------------------------ 1015 -> block -> recall


async def test_1015_call_block_recall_cancel_action(events):
    await reach_1015_request()
    assert [c["id"] for c in of(events, "call.inbound")] == ["call_1022", "call_1015"]
    assert not of(events, "block.alert")

    await cmd("call.answer", call_id="call_1015")
    # whatever the regulator said, the transcript changes nothing: the order is always sent
    await cmd("call.turn_ended", call_id="call_1015", index=0)
    await cmd("call.transcript", call_id="call_1015", index=1, text="1015, hold the signal.", final=True)
    await cmd("call.turn_ended", call_id="call_1015", index=1)
    assert decors.saeiv.state["ordres"] == []  # not yet: last turn still playing
    await cmd("call.turn_ended", call_id="call_1015", index=2)
    assert decors.saeiv.state["etape"] == "franchissement_1015"  # POST franchissement_1015 sent
    assert not of(events, "block.alert")  # the observer has not polled yet

    await poll()  # observer sees the order -> coded rule -> block.alert
    (block,) = of(events, "block.alert")
    assert block == next(e["data"] for e in SCENARIO if e["type"] == "block.alert")
    await poll()
    assert len(of(events, "block.alert")) == 1  # once per order

    # regulator clicks "Stop 1015"
    await cmd("block.stop", block_id="wrong")
    assert not of(events, "call.outbound", id="call_recall_1015")
    await cmd("block.stop", block_id="block_pass_1015")
    await cmd("block.stop", block_id="block_pass_1015")  # second click ignored
    (recall,) = of(events, "call.outbound", id="call_recall_1015")
    assert recall["status"] == "ringing" and recall["turns"][0]["speaker"] == "senna"
    assert of(events, "call.updated", call_id="call_recall_1015") == [
        {"call_id": "call_recall_1015", "status": "active", "current_turn": 0}
    ]
    assert not of(events, "block.cleared")

    # end of Senna's turn: arret_1015, block cleared, cancel action proposed
    await cmd("call.turn_ended", call_id="call_recall_1015", index=0)
    assert decors.saeiv.state["etape"] == "arret_1015"
    (cleared,) = of(events, "block.cleared")
    assert cleared == next(e["data"] for e in SCENARIO if e["type"] == "block.cleared")
    assert bus.get_state().block.status == "cleared"
    (cancel,) = of(events, "action.proposed")
    expected = next(
        e["data"] for e in SCENARIO if e["type"] == "action.proposed" and e["data"]["id"] == "act_cancel_pass_1015"
    )
    heure = decors.saeiv.state["ordres"][0]["heure"]
    assert cancel["fields"] == {"Ordre": f"{heure} - {FRANCHISSEMENT}"}
    assert cancel["reason"] == expected["reason"]
    assert cancel["title"] == expected["title"]
    assert cancel["target"] == "saeiv" and cancel["status"] == "proposed" and cancel["mode"] == "agent"
    assert f"reads 'PRÊT À VALIDER · Ordre {heure} - {FRANCHISSEMENT}'" in cancel["instruction"]
    assert "&action=annuler&ordre=" in cancel["instruction"] and "'Annuler un ordre…'" in cancel["instruction"]
    assert [a.id for a in bus.get_state().actions] == ["act_cancel_pass_1015"]

    await cmd("call.turn_ended", call_id="call_recall_1015", index=1)
    assert of(events, "call.updated", call_id="call_recall_1015")[-1]["status"] == "ended"
    # the order stays in the SAEIV after arret_1015: no second alert
    await poll()
    assert len(of(events, "block.alert")) == 1


class FlakySaeiv:
    """SAEIV client whose arret_1015 POSTs fail while `fail_arret` > 0 (decrements per call)."""

    def __init__(self, fail_arret: int = 0, fail_all: bool = False):
        self.fail_arret = fail_arret
        self.fail_all = fail_all
        self.arret_posts = 0
        asgi = httpx.ASGITransport(app=app)

        async def handler(request: httpx.Request) -> httpx.Response:
            if self.fail_all:
                raise httpx.ConnectTimeout("down")
            if request.url.path.endswith("/arret_1015"):
                self.arret_posts += 1
                if self.fail_arret > 0:
                    self.fail_arret -= 1
                    raise httpx.ConnectTimeout("down")
            return await asgi.handle_async_request(request)

        saeiv.set_client(httpx.AsyncClient(transport=httpx.MockTransport(handler)))


async def reach_block() -> None:
    """Up to an active block with the 1015 call over."""
    await reach_1015_request()
    await cmd("call.answer", call_id="call_1015")
    await play_call("call_1015")
    await poll()
    assert bus.get_state().block.status == "active"


async def test_saeiv_down_never_breaks_the_flow(events):
    FlakySaeiv(fail_all=True)
    await reach_1015_request()
    await cmd("call.answer", call_id="call_1015")
    await play_call("call_1015")  # franchissement POST fails: logged, call still ends
    assert of(events, "call.updated", call_id="call_1015")[-1]["status"] == "ended"


async def test_arret_fails_once_then_succeeds_nominal_events(events):
    flaky = FlakySaeiv(fail_arret=1)
    await reach_block()
    await cmd("block.stop", block_id="block_pass_1015")
    await play_call("call_recall_1015")
    assert flaky.arret_posts == 2  # one retry
    assert len(of(events, "block.cleared")) == 1
    assert [a["id"] for a in of(events, "action.proposed")] == ["act_cancel_pass_1015"]
    assert decors.saeiv.state["etape"] == "arret_1015"


async def test_arret_fails_twice_keeps_block_active_then_block_stop_retries(events):
    flaky = FlakySaeiv(fail_arret=2)
    await reach_block()
    await cmd("block.stop", block_id="block_pass_1015")
    await play_call("call_recall_1015")
    assert flaky.arret_posts == 2
    assert not of(events, "block.cleared") and not of(events, "action.proposed")
    assert bus.get_state().block.status == "active"
    assert decors.saeiv.state["etape"] == "franchissement_1015"  # tram not stopped in the SAEIV

    # recall call over, block still active: block.stop retries the POST, no new call
    await cmd("block.stop", block_id="block_pass_1015")
    assert flaky.arret_posts == 3
    assert len(of(events, "call.outbound", id="call_recall_1015")) == 1
    assert len(of(events, "block.cleared")) == 1
    assert [a["id"] for a in of(events, "action.proposed")] == ["act_cancel_pass_1015"]
    assert decors.saeiv.state["etape"] == "arret_1015"

    # never twice
    await cmd("block.stop", block_id="block_pass_1015")
    assert flaky.arret_posts == 3
    assert len(of(events, "block.cleared")) == 1 and len(of(events, "action.proposed")) == 1


async def test_block_stop_retry_can_fail_again_and_is_ignored_while_call_runs(events):
    flaky = FlakySaeiv(fail_arret=5)
    await reach_block()
    await cmd("block.stop", block_id="block_pass_1015")
    await cmd("block.stop", block_id="block_pass_1015")  # recall still active: ignored
    assert flaky.arret_posts == 0
    await play_call("call_recall_1015")
    assert flaky.arret_posts == 2
    await cmd("block.stop", block_id="block_pass_1015")  # retry fails twice more
    assert flaky.arret_posts == 4
    assert not of(events, "block.cleared") and not of(events, "action.proposed")
    flaky.fail_arret = 0
    await cmd("block.stop", block_id="block_pass_1015")
    assert len(of(events, "block.cleared")) == 1 and len(of(events, "action.proposed")) == 1


async def test_safety_rule_on_captured_states(load, events):
    await ingest("saeiv", load("cap_3b"))  # 1015 at the signal, no order yet
    assert not of(events, "block.alert")
    await ingest("saeiv", load("cap_4"))  # franchissement order
    (block,) = of(events, "block.alert")
    assert block["block_id"] == "block_pass_1015" and block["section"] == "REP-DRA V1"
    assert block["source"] == "radio" and block["order"] == FRANCHISSEMENT
    assert "about 80 passengers" in block["explanation"]  # {"1022": 80}
    await ingest("saeiv", load("cap_5"))
    assert len(of(events, "block.alert")) == 1


# ------------------------------------------------------------------ supervisor call action


def _supervisor_action(target: str = "call") -> Action:
    expected = next(
        e["data"] for e in SCENARIO if e["type"] == "action.proposed" and e["data"]["id"] == "act_call_supervisor"
    )
    return Action(**{**expected, "target": target})


async def test_supervisor_action_approve_call_done(events):
    await bus.publish("action.proposed", _supervisor_action())
    await cmd("action.approve", action_id="act_call_supervisor")
    await cmd("action.approve", action_id="act_call_supervisor")  # duplicate ignored
    assert [d["status"] for d in of(events, "action.updated")] == ["approved", "running"]
    (call,) = of(events, "call.outbound")
    assert call["id"] == "call_mercier"
    assert of(events, "call.updated") == [{"call_id": "call_mercier", "status": "active", "current_turn": 0}]

    await cmd("call.turn_ended", call_id="call_mercier", index=0)
    assert [d["status"] for d in of(events, "action.updated")] == ["approved", "running"]  # not over yet
    await cmd("call.turn_ended", call_id="call_mercier", index=1)
    last = of(events, "action.updated")[-1]
    assert last == {
        "action_id": "act_call_supervisor", "status": "done", "mode": "agent", "live_url": None, "verified": True,
    }
    assert bus.get_state().actions[0].status == "done"
    assert of(events, "call.updated")[-1]["status"] == "ended"


async def test_supervisor_action_reject_stop_and_hangup(events):
    await bus.publish("action.proposed", _supervisor_action())
    await cmd("action.stop", action_id="act_call_supervisor")  # nothing running yet
    await cmd("action.reject", action_id="act_call_supervisor")
    assert of(events, "action.updated")[-1]["status"] == "rejected"
    assert not of(events, "call.outbound")
    await cmd("action.approve", action_id="act_call_supervisor")  # no longer proposed
    assert not of(events, "call.outbound")

    # stop while the call runs: hung up, action "stopped" (not "failed")
    await bus.reset_state()
    await bus.publish("action.proposed", _supervisor_action())
    await cmd("action.approve", action_id="act_call_supervisor")
    await cmd("action.stop", action_id="act_call_supervisor")
    assert [d["status"] for d in of(events, "action.updated")][-3:] == ["approved", "running", "stopped"]
    assert of(events, "call.updated")[-1]["status"] == "ended"

    # regulator hangs up before the supervisor answered: failed, not verified
    await bus.reset_state()
    await bus.publish("action.proposed", _supervisor_action())
    await cmd("action.approve", action_id="act_call_supervisor")
    await cmd("call.hangup", call_id="call_mercier")
    last = of(events, "action.updated")[-1]
    assert (last["status"], last["verified"]) == ("failed", False)


async def test_actions_of_other_targets_are_left_to_w3(events):
    # W3's executor also listens on action.approve and would act on a saeiv action, so this
    # checks W4's own filter instead of dispatching the command: W4 never claims it.
    await bus.publish("action.proposed", _supervisor_action(target="saeiv"))
    assert flows._call_action("act_call_supervisor") == (None, None)
    assert flows._call_action("act_unknown") == (None, None)
    assert not of(events, "call.outbound") and not engine.is_started("call_mercier")


# ------------------------------------------------------------------ reset


async def test_demo_reset_clears_calls_and_rule(events):
    await reach_1015_request()
    await cmd("call.answer", call_id="call_1015")
    await play_call("call_1015")
    await poll()
    assert len(of(events, "block.alert")) == 1
    assert engine.is_started("call_1015") and flows.rule.alerted

    await cmd("demo.reset")
    assert not engine.is_started("call_1015") and not flows.rule.alerted
    assert bus.get_state().calls == []

    # a second run gives the same events again
    await reach_1015_request()
    assert len(of(events, "call.inbound", id="call_1015")) == 2
    await cmd("call.answer", call_id="call_1015")
    await play_call("call_1015")
    await poll()
    assert len(of(events, "block.alert")) == 2


# ------------------------------------------------------------------ automatic stop (BLOCK_AUTO_STOP_S)

RESOLUTION_REGULATOR = "Tram 1015 stopped by the regulator (driver recalled by radio)."
RESOLUTION_SENNA_10 = (
    "No decision within 10 s: Senna stopped tram 1015 by itself (driver recalled by radio)."
)


def _no_timer() -> bool:
    return flows._auto_stop_task is None


async def _settle(seconds: float) -> None:
    """Let a (tiny) auto-stop timer fire, and a bit more to prove nothing else happens."""
    await asyncio.sleep(seconds)


@pytest.mark.parametrize(
    "raw, expected",
    [
        (None, 10.0),
        ("", 10.0),
        ("10", 10.0),
        ("5", 5.0),
        ("2.5", 2.5),
        ("0", None),
        ("off", None),
        ("OFF", None),
        ("false", None),
        ("-3", None),
        ("soon", None),
    ],
)
def test_auto_stop_delay_setting(monkeypatch, raw, expected):
    if raw is None:
        monkeypatch.delenv("BLOCK_AUTO_STOP_S", raising=False)
    else:
        monkeypatch.setenv("BLOCK_AUTO_STOP_S", raw)
    assert flows.auto_stop_delay() == expected


def test_auto_stop_delay_is_never_set_in_rejeu(monkeypatch):
    monkeypatch.setenv("BLOCK_AUTO_STOP_S", "5")
    monkeypatch.setattr(flows.config, "MODE", "rejeu")
    assert flows.auto_stop_delay() is None


def test_resolution_texts():
    assert flows.block_resolution("1015", "regulator", 10.0) == RESOLUTION_REGULATOR
    assert flows.block_resolution("1015", "regulator", None) == RESOLUTION_REGULATOR
    assert flows.block_resolution("1015", "senna", 10.0) == RESOLUTION_SENNA_10
    assert flows.block_resolution("1015", "senna", 7.5).startswith("No decision within 7.5 s: Senna stopped")


async def test_block_alert_carries_the_countdown_and_arms_the_timer(events, monkeypatch):
    monkeypatch.delenv("BLOCK_AUTO_STOP_S", raising=False)
    await reach_block()
    (block,) = of(events, "block.alert")
    assert block["auto_stop_s"] == 10.0 and block["stopped_by"] is None
    assert flows._auto_stop_task is not None and not flows._auto_stop_task.done()


async def test_regulator_stops_in_time_nothing_happens_twice(events, monkeypatch):
    monkeypatch.setenv("BLOCK_AUTO_STOP_S", "0.15")
    await reach_block()
    await cmd("block.stop", block_id="block_pass_1015")
    assert _no_timer()  # the click cancelled the countdown
    await play_call("call_recall_1015")
    (cleared,) = of(events, "block.cleared")
    assert cleared["stopped_by"] == "regulator" and cleared["resolution"] == RESOLUTION_REGULATOR
    assert bus.get_state().block.stopped_by == "regulator"
    await _settle(0.4)  # well past the delay: the timer must not run anything
    assert len(of(events, "call.outbound", id="call_recall_1015")) == 1
    assert len(of(events, "block.cleared")) == 1 and len(of(events, "action.proposed")) == 1


async def test_timeout_stops_the_tram_through_the_same_path_once(events, monkeypatch):
    monkeypatch.setenv("BLOCK_AUTO_STOP_S", "0.05")
    flaky = FlakySaeiv()
    await reach_block()
    assert not of(events, "call.outbound", id="call_recall_1015")
    await _settle(0.25)  # no decision: the timer starts the recall call, exactly like block.stop
    (recall,) = of(events, "call.outbound", id="call_recall_1015")
    assert recall["turns"][0]["speaker"] == "senna"
    assert bus.get_state().block.status == "active"  # cleared only once the recall turn is played

    await cmd("block.stop", block_id="block_pass_1015")  # late click: the recall is already going on
    assert len(of(events, "call.outbound", id="call_recall_1015")) == 1

    await play_call("call_recall_1015")
    assert decors.saeiv.state["etape"] == "arret_1015" and flaky.arret_posts == 1
    (cleared,) = of(events, "block.cleared")
    assert cleared["stopped_by"] == "senna"
    assert cleared["resolution"].startswith("No decision within 0.05 s: Senna stopped tram 1015 by itself")
    assert bus.get_state().block.status == "cleared" and bus.get_state().block.stopped_by == "senna"
    assert [a["id"] for a in of(events, "action.proposed")] == ["act_cancel_pass_1015"]

    await _settle(0.2)
    assert len(of(events, "block.cleared")) == 1 and flaky.arret_posts == 1


async def test_timeout_resolution_text_for_the_default_ten_seconds(events, monkeypatch):
    monkeypatch.delenv("BLOCK_AUTO_STOP_S", raising=False)
    await reach_block()
    block_id = bus.get_state().block.block_id
    flows._cancel_auto_stop()  # fake timer: fire it now instead of waiting 10 s
    await flows._auto_stop_after(block_id, 0)
    await play_call("call_recall_1015")
    (cleared,) = of(events, "block.cleared")
    assert cleared["resolution"] == RESOLUTION_SENNA_10 and cleared["stopped_by"] == "senna"


async def test_timer_that_fires_on_a_block_no_longer_active_does_nothing(events, monkeypatch):
    monkeypatch.delenv("BLOCK_AUTO_STOP_S", raising=False)
    await reach_block()
    block = bus.get_state().block
    flows._cancel_auto_stop()
    block.status = "cleared"
    await flows._auto_stop_after(block.block_id, 0)
    await flows._auto_stop_after("another_block", 0)
    assert not of(events, "call.outbound", id="call_recall_1015")


async def test_reset_cancels_the_countdown(events, monkeypatch):
    monkeypatch.setenv("BLOCK_AUTO_STOP_S", "0.1")
    await reach_block()
    assert not _no_timer()
    await cmd("demo.reset")
    assert _no_timer()
    await _settle(0.3)
    assert not of(events, "call.outbound", id="call_recall_1015")
    assert bus.get_state().block is None and flows._stopped_by == "regulator"


@pytest.mark.parametrize("raw", ["off", "0"])
async def test_countdown_off_never_stops_by_itself(events, monkeypatch, raw):
    monkeypatch.setenv("BLOCK_AUTO_STOP_S", raw)
    await reach_block()
    (block,) = of(events, "block.alert")
    assert block["auto_stop_s"] is None
    assert _no_timer()
    await _settle(0.15)
    assert not of(events, "call.outbound", id="call_recall_1015")
    # the regulator's Stop still works and says so
    await cmd("block.stop", block_id="block_pass_1015")
    await play_call("call_recall_1015")
    assert of(events, "block.cleared")[-1]["stopped_by"] == "regulator"


async def test_rejeu_replay_never_arms_the_timer(events, monkeypatch):
    monkeypatch.setenv("BLOCK_AUTO_STOP_S", "0.05")
    monkeypatch.setattr(flows.config, "MODE", "rejeu")
    # the recorded alert carries auto_stop_s 10.0 for the cockpit, but nothing may act by itself
    await bus.publish("block.alert", next(e["data"] for e in SCENARIO if e["type"] == "block.alert"))
    assert _no_timer()
    await _settle(0.2)
    assert not of(events, "call.outbound", id="call_recall_1015")
    assert bus.get_state().block.status == "active"


async def test_auto_stop_that_fails_in_the_saeiv_keeps_the_block_and_regulator_can_retry(events, monkeypatch):
    monkeypatch.setenv("BLOCK_AUTO_STOP_S", "0.05")
    flaky = FlakySaeiv(fail_arret=2)
    await reach_block()
    await _settle(0.2)
    await play_call("call_recall_1015")
    assert flaky.arret_posts == 2 and not of(events, "block.cleared")
    assert bus.get_state().block.status == "active"
    await _settle(0.2)  # the timer is spent: it does not fire again
    assert flaky.arret_posts == 2
    await cmd("block.stop", block_id="block_pass_1015")  # the regulator retries, and is the one who decided
    assert flaky.arret_posts == 3
    (cleared,) = of(events, "block.cleared")
    assert cleared["stopped_by"] == "regulator" and cleared["resolution"] == RESOLUTION_REGULATOR
