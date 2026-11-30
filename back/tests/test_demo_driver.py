"""Demo driver: POST /api/demo/start and the automatic 1015 request.

No network: the décors are the fake ones mounted by the app (MODE=simule), reached through an ASGI
transport that records every request; the reel-mode test uses a MockTransport.
"""

import asyncio

import httpx
import pytest

from app import bus, config, demo_driver
from app.appels import saeiv
from app.main import app
from app.reset import set_client as set_reset_client
from app.sim import decors

DELAY = 0.05  # DEMO_PASS_DELAY_S in the tests
WAIT = 0.3  # long enough for DELAY to run out


class Recorder(httpx.AsyncBaseTransport):
    """Delegates to the fake décors and records the paths (optionally failing or blocking some)."""

    def __init__(self):
        self.inner = httpx.ASGITransport(app=app)
        self.paths: list[str] = []
        self.fail: dict[str, int] = {}  # path suffix -> how many times to answer 500
        self.block_on: str | None = None  # path suffix to hold until `release` is set
        self.blocked = asyncio.Event()
        self.release = asyncio.Event()
        self.on_request = None

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.paths.append(path)
        if self.on_request:
            self.on_request(path)
        for suffix, left in self.fail.items():
            if path.endswith(suffix) and left > 0:
                self.fail[suffix] -= 1
                return httpx.Response(500, json={"error": "boom"})
        if self.block_on and path.endswith(self.block_on):
            self.blocked.set()
            await self.release.wait()
        return await self.inner.handle_async_request(request)

    def saeiv_steps(self) -> list[str]:
        return [p.rsplit("/", 1)[1] for p in self.paths if p.startswith("/sim/saeiv/api/scenario/")]


@pytest.fixture
def rec():
    recorder = Recorder()
    client = httpx.AsyncClient(transport=recorder)
    set_reset_client(client)
    saeiv.set_client(client)
    yield recorder
    saeiv.set_client(None)


@pytest.fixture
def api():
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


@pytest.fixture
def auto_on(monkeypatch):
    monkeypatch.setenv("DEMO_AUTO_PASS", "on")
    monkeypatch.setenv("DEMO_PASS_DELAY_S", str(DELAY))


# ------------------------------------------------------------------ POST /api/demo/start


async def test_start_resets_then_starts_the_breakdown(api, rec):
    decors.saeiv.scenario("panne_1022")  # a previous run left the fake SAEIV on the breakdown
    await bus.publish("incident.detected", _incident("inc_old"))

    response = await api.post("/api/demo/start")

    assert response.status_code == 200
    assert response.json() == {"ok": True}
    # the 3 décors are reset first, the breakdown comes last and only once
    assert sorted(p for p in rec.paths[:-1] if p.endswith("/reset")) == [
        "/sim/mc/api/scenario/reset",
        "/sim/saeiv/api/scenario/reset",
        "/sim/siv/api/scenario/reset",
    ]
    assert rec.paths[-1] == "/sim/saeiv/api/scenario/panne_1022"
    assert rec.saeiv_steps() == ["reset", "panne_1022"]
    assert bus.get_state().incident is None  # Senna's state is clean
    assert decors.saeiv.snapshot()["etape"] == "panne_1022"


async def test_second_call_during_the_first_is_ignored(api, rec):
    rec.block_on = "/panne_1022"
    first = asyncio.create_task(api.post("/api/demo/start"))
    await asyncio.wait_for(rec.blocked.wait(), 2)

    second = await api.post("/api/demo/start")
    assert second.status_code == 200
    assert second.json() == {"ok": True, "ignored": True}

    rec.release.set()
    assert (await first).json() == {"ok": True}
    assert rec.saeiv_steps().count("panne_1022") == 1
    assert rec.saeiv_steps().count("reset") == 1  # the ignored call did not reset again

    # once finished, the button works again
    rec.block_on = None
    third = await api.post("/api/demo/start")
    assert third.json() == {"ok": True}
    assert rec.saeiv_steps().count("panne_1022") == 2


async def test_one_failed_breakdown_call_is_retried(api, rec):
    rec.fail["/panne_1022"] = 1
    assert (await api.post("/api/demo/start")).json() == {"ok": True}
    assert rec.saeiv_steps().count("panne_1022") == 2


async def test_breakdown_failing_twice_returns_a_short_error(api, rec):
    rec.fail["/panne_1022"] = 2
    response = await api.post("/api/demo/start")
    assert response.status_code == 200  # the cockpit shows the error, it is not an HTTP failure
    body = response.json()
    assert body["ok"] is False
    assert body["error"] == "The SAEIV did not start the breakdown."
    assert rec.saeiv_steps().count("panne_1022") == 2  # one retry, no more

    # the guard was released: a new press works
    assert (await api.post("/api/demo/start")).json() == {"ok": True}


async def test_saeiv_reset_failing_stops_before_the_breakdown(api, rec):
    rec.fail["/sim/saeiv/api/scenario/reset"] = 3  # demo.reset's own POST + the two attempts of start
    body = (await api.post("/api/demo/start")).json()
    assert body == {"ok": False, "error": "The SAEIV did not answer the reset."}
    assert "panne_1022" not in rec.saeiv_steps()


async def test_failing_siv_reset_does_not_stop_the_demo(api, rec):
    rec.fail["/sim/siv/api/scenario/reset"] = 5
    assert (await api.post("/api/demo/start")).json() == {"ok": True}
    assert rec.saeiv_steps() == ["reset", "panne_1022"]


async def test_start_waits_for_the_observer_to_see_the_reset(api, rec):
    """A stale 'panne_1022' snapshot would swallow the next breakdown: the POST waits for 'reset'."""
    bus.set_decor_state("saeiv", {"etape": "panne_1022"})
    seen: list[str] = []
    rec.on_request = lambda path: path.endswith("/panne_1022") and seen.append(
        bus.decor_state("saeiv")["etape"]
    )

    async def observer():  # what the 1 s poll does once the SAEIV is reset
        await asyncio.sleep(0.25)
        bus.set_decor_state("saeiv", {"etape": "reset"})

    task = asyncio.create_task(observer())
    assert (await api.post("/api/demo/start")).json() == {"ok": True}
    await task
    assert seen == ["reset"]


async def test_start_goes_on_when_the_observer_never_catches_up(api, rec, monkeypatch):
    monkeypatch.setattr(demo_driver, "OBSERVER_SYNC_S", 0.2)
    bus.set_decor_state("saeiv", {"etape": "panne_1022"})
    assert (await api.post("/api/demo/start")).json() == {"ok": True}
    assert rec.saeiv_steps()[-1] == "panne_1022"


async def test_start_in_reel_mode_posts_to_the_live_saeiv_url(api, monkeypatch):
    monkeypatch.setattr(config, "MODE", "reel")
    monkeypatch.setattr(config, "SAEIV_URL", "https://saeiv.example")
    urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        urls.append(f"{request.method} {request.url}")
        return httpx.Response(200, json={"ok": True})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    set_reset_client(client)
    saeiv.set_client(client)
    try:
        assert (await api.post("/api/demo/start")).json() == {"ok": True}
    finally:
        saeiv.set_client(None)
    saeiv_urls = [u for u in urls if "saeiv.example" in u]
    assert saeiv_urls == [
        "POST https://saeiv.example/api/scenario/reset",
        "POST https://saeiv.example/api/scenario/panne_1022",
    ]


async def test_start_in_rejeu_mode_only_resets(api, rec, monkeypatch):
    monkeypatch.setattr(config, "MODE", "rejeu")
    assert (await api.post("/api/demo/start")).json() == {"ok": True}
    assert "panne_1022" not in rec.saeiv_steps()


# ------------------------------------------------------------------ automatic 1015 request

# The five actions of the demo flow: four H-agent actions + the supervisor call.
EXECUTOR_ACTIONS = {
    "act_hold_1003": "saeiv",
    "act_partial_terminus_t2": "saeiv",
    "act_passenger_message": "siv",
    "act_main_courante_event": "main_courante",
}
ALL_ACTIONS = ["act_hold_1003", "act_partial_terminus_t2", "act_passenger_message",
               "act_main_courante_event", "act_call_supervisor"]


def _incident(incident_id: str = "inc_1022") -> dict:
    return {
        "incident_id": incident_id,
        "title": "Tram 1022 immobilised",
        "vehicle": "1022",
        "location": "REP-DRA V1",
        "time": "18:42",
        "summary": "Traction fault.",
    }


async def _proposed(action_id: str, target: str) -> None:
    await bus.publish(
        "action.proposed",
        {
            "id": action_id,
            "target": target,
            "title": action_id,
            "reason": "test",
            "instruction": "test",
            "status": "proposed",
            "mode": "agent",
            "live_url": None,
            "verified": None,
        },
    )


async def _status(action_id: str, status: str) -> None:
    await bus.publish(
        "action.updated",
        {"action_id": action_id, "status": status, "mode": "agent", "live_url": None, "verified": None},
    )


async def _confirmed_incident(confirm: bool = True) -> None:
    """Incident, procedure (confirmed unless told otherwise), the executor actions + the call action."""
    await bus.publish("incident.detected", _incident())
    await bus.publish(
        "procedure.proposed",
        {"procedure_id": "proc_x", "title": "P", "summary": "S", "questions": [], "steps": []},
    )
    if confirm:
        await bus.publish("procedure.confirmed", {"procedure_id": "proc_x"})
    for action_id, target in EXECUTOR_ACTIONS.items():
        await _proposed(action_id, target)
    await _proposed("act_call_supervisor", "call")


async def _finish_all(status: str = "done") -> None:
    """The five actions run, then all end with `status` (the call action is done last)."""
    for action_id in ALL_ACTIONS:
        await _status(action_id, "running")
    for action_id in ALL_ACTIONS:
        await _status(action_id, status)


def _pass_requests(rec: Recorder) -> int:
    return rec.saeiv_steps().count("demande_franchissement_1015")


async def test_request_fires_once_after_the_last_action(rec, auto_on):
    await _confirmed_incident()
    for action_id in ALL_ACTIONS[:4]:
        await _status(action_id, "done")
    await _status("act_call_supervisor", "running")
    await asyncio.sleep(WAIT)
    assert _pass_requests(rec) == 0  # the supervisor call action is not done yet

    await _status("act_call_supervisor", "done")
    await asyncio.sleep(DELAY / 2)
    assert _pass_requests(rec) == 0  # the delay runs from the last `done`, not before
    await asyncio.sleep(WAIT)
    assert _pass_requests(rec) == 1
    assert rec.paths[-1] == "/sim/saeiv/api/scenario/demande_franchissement_1015"

    # later updates of the same incident never fire it again
    await _status("act_hold_1003", "done")
    await bus.publish("procedure.confirmed", {"procedure_id": "proc_x"})
    await asyncio.sleep(WAIT)
    assert _pass_requests(rec) == 1


@pytest.mark.parametrize("status", ["stopped", "failed", "rejected"])
async def test_stopped_failed_or_rejected_never_triggers_it(rec, auto_on, status):
    await _confirmed_incident()
    await _finish_all()
    await _status("act_main_courante_event", status)  # one action ends otherwise
    await asyncio.sleep(WAIT)
    assert _pass_requests(rec) == 0


async def test_only_stopped_and_rejected_actions_are_not_enough(rec, auto_on):
    await _confirmed_incident()
    for action_id in ALL_ACTIONS[:2]:
        await _status(action_id, "stopped")
    for action_id in ALL_ACTIONS[2:]:
        await _status(action_id, "rejected")
    await asyncio.sleep(WAIT)
    assert _pass_requests(rec) == 0


async def test_terminal_updates_do_not_restart_the_wait(rec, auto_on, monkeypatch):
    monkeypatch.setenv("DEMO_PASS_DELAY_S", "0.2")
    await _confirmed_incident()
    await _finish_all()
    for _ in range(4):  # `verified` updates keep arriving during the wait
        await asyncio.sleep(0.07)
        await _status("act_hold_1003", "done")
    await asyncio.sleep(0.1)
    assert _pass_requests(rec) == 1


async def test_no_request_without_a_confirmed_procedure(rec, auto_on):
    await _confirmed_incident(confirm=False)
    await _finish_all()
    await asyncio.sleep(WAIT)
    assert _pass_requests(rec) == 0


async def test_no_request_while_an_executor_action_is_running(rec, auto_on):
    await _confirmed_incident()
    await _status("act_hold_1003", "running")
    await _status("act_passenger_message", "running")
    await _status("act_main_courante_event", "running")
    await _status("act_passenger_message", "done")
    await _status("act_main_courante_event", "awaiting_confirmation")
    await asyncio.sleep(WAIT)
    assert _pass_requests(rec) == 0


async def test_an_action_never_approved_holds_the_request_back(rec, auto_on):
    await _confirmed_incident()
    await _status("act_hold_1003", "done")
    await _status("act_passenger_message", "done")  # act_main_courante_event stays "proposed"
    await asyncio.sleep(WAIT)
    assert _pass_requests(rec) == 0


async def test_the_supervisor_call_action_must_be_done_too(rec, auto_on):
    await _confirmed_incident()
    for action_id in EXECUTOR_ACTIONS:
        await _status(action_id, "done")
    await asyncio.sleep(WAIT)
    assert _pass_requests(rec) == 0  # act_call_supervisor is still `proposed`
    await _status("act_call_supervisor", "done")
    await asyncio.sleep(WAIT)
    assert _pass_requests(rec) == 1


async def test_a_relaunched_action_cancels_the_wait_then_rearms_it(rec, auto_on):
    await _confirmed_incident()
    await _finish_all()
    await _proposed("act_hold_1003", "saeiv")  # Retry: the action goes back to proposed
    await asyncio.sleep(WAIT)
    assert _pass_requests(rec) == 0

    await _status("act_hold_1003", "running")
    await asyncio.sleep(WAIT)
    assert _pass_requests(rec) == 0
    await _status("act_hold_1003", "done")
    await asyncio.sleep(WAIT)
    assert _pass_requests(rec) == 1


async def test_an_action_leaving_done_during_the_wait_cancels_it(rec, auto_on, monkeypatch):
    monkeypatch.setenv("DEMO_PASS_DELAY_S", "0.2")
    await _confirmed_incident()
    await _finish_all()
    await asyncio.sleep(0.08)
    await _proposed("act_passenger_message", "siv")  # Retry during the countdown
    await asyncio.sleep(0.3)
    assert _pass_requests(rec) == 0
    await _status("act_passenger_message", "running")
    await _status("act_passenger_message", "done")  # all done again: a fresh countdown
    await asyncio.sleep(0.1)
    assert _pass_requests(rec) == 0
    await asyncio.sleep(0.3)
    assert _pass_requests(rec) == 1


async def test_an_action_running_again_at_the_end_of_the_wait_blocks_it(rec, auto_on):
    """Safety net at fire time, even if no event cancelled the wait."""
    await _confirmed_incident()
    await _finish_all()
    bus.get_state().actions[0].status = "running"  # a state change that did not go through an event
    await asyncio.sleep(WAIT)
    assert _pass_requests(rec) == 0


async def test_a_reset_cancels_the_wait(rec, auto_on, monkeypatch):
    monkeypatch.setenv("DEMO_PASS_DELAY_S", "0.15")
    await _confirmed_incident()
    await _finish_all()
    await asyncio.sleep(0.05)
    await bus.reset_state()  # what demo.reset / demo start do
    await asyncio.sleep(0.4)
    assert _pass_requests(rec) == 0

    # and a new run is armed again, once per incident
    await _confirmed_incident()
    await _finish_all()
    await asyncio.sleep(0.4)
    assert _pass_requests(rec) == 1


async def test_a_new_incident_cancels_the_wait(rec, auto_on, monkeypatch):
    monkeypatch.setenv("DEMO_PASS_DELAY_S", "0.15")
    await _confirmed_incident()
    await _finish_all()
    await asyncio.sleep(0.05)
    await bus.publish("incident.detected", _incident("inc_other"))  # its procedure is not confirmed
    await asyncio.sleep(0.4)
    assert _pass_requests(rec) == 0


async def test_demo_auto_pass_off_does_nothing(rec, monkeypatch):
    monkeypatch.setenv("DEMO_AUTO_PASS", "off")
    monkeypatch.setenv("DEMO_PASS_DELAY_S", str(DELAY))
    await _confirmed_incident()
    await _finish_all()
    await asyncio.sleep(WAIT)
    assert _pass_requests(rec) == 0


async def test_default_is_on(monkeypatch):
    monkeypatch.delenv("DEMO_AUTO_PASS", raising=False)
    monkeypatch.delenv("DEMO_PASS_DELAY_S", raising=False)
    assert demo_driver.auto_pass_enabled() is True
    assert demo_driver.pass_delay_s() == 5.0
    monkeypatch.setenv("DEMO_PASS_DELAY_S", "oops")
    assert demo_driver.pass_delay_s() == 5.0


async def test_never_fires_in_rejeu_mode(rec, auto_on, monkeypatch):
    monkeypatch.setattr(config, "MODE", "rejeu")
    await _confirmed_incident()
    await _finish_all()
    await asyncio.sleep(WAIT)
    assert _pass_requests(rec) == 0


@pytest.mark.parametrize("by_hand", ["call", "block", "saeiv_step", "saeiv_pending"])
async def test_nothing_when_the_request_was_already_made_by_hand(rec, auto_on, by_hand):
    await _confirmed_incident()
    if by_hand == "call":
        await bus.publish(
            "call.inbound",
            {
                "id": "call_1015", "direction": "inbound", "caller": "Marie", "role": "driver",
                "vehicle": "1015", "service": "T210", "stop": "République", "status": "ringing",
                "turns": [{"index": 0, "speaker": "driver", "audio": None, "text": "Control, 1015."}],
            },
        )
    elif by_hand == "block":
        await bus.publish(
            "block.alert",
            {
                "block_id": "block_pass_1015", "title": "T", "explanation": "E", "vehicle": "1015",
                "section": "REP-DRA V1", "order": "O", "source": "radio", "status": "active",
            },
        )
    elif by_hand == "saeiv_step":
        bus.set_decor_state("saeiv", {"etape": "demande_franchissement_1015"})
    else:
        bus.set_decor_state("saeiv", {"etape": "panne_1022", "demande_1015_en_attente": True})
    await _finish_all()
    await asyncio.sleep(WAIT)
    assert _pass_requests(rec) == 0


async def test_failed_request_is_retried_once_then_a_later_event_rearms_it(rec, auto_on):
    rec.fail["/demande_franchissement_1015"] = 2
    await _confirmed_incident()
    await _finish_all()
    await asyncio.sleep(WAIT)
    assert _pass_requests(rec) == 2  # one retry, then it gives up (the /admin button still works)

    await _status("act_hold_1003", "done")  # a later update re-arms it
    await asyncio.sleep(WAIT)
    assert _pass_requests(rec) == 3
    await asyncio.sleep(WAIT)
    assert _pass_requests(rec) == 3  # and it is sent once it went through


# ------------------------------------------------------------------ never while a call is in progress


async def _supervisor_call(status: str = "ringing") -> None:
    await bus.publish(
        "call.outbound",
        {
            "id": "call_mercier", "direction": "outbound", "caller": "David MERCIER", "role": "supervisor",
            "vehicle": "1022", "service": "T209", "stop": "Drapeau", "status": "ringing",
            "turns": [{"index": 0, "speaker": "senna", "audio": None, "text": "David, Control."}],
        },
    )
    if status != "ringing":
        await _call_status("call_mercier", status)


async def _call_status(call_id: str, status: str) -> None:
    await bus.publish(
        "call.updated",
        {"call_id": call_id, "status": status, "current_turn": None if status == "ended" else 0},
    )


@pytest.mark.parametrize("call_status", ["ringing", "active"])
async def test_waits_for_the_supervisor_call_to_end_then_the_delay(rec, auto_on, monkeypatch, call_status):
    monkeypatch.setenv("DEMO_PASS_DELAY_S", "0.15")
    await _confirmed_incident()
    await _supervisor_call(call_status)
    await _finish_all()  # the executor actions end while the supervisor call is still on
    await asyncio.sleep(0.4)
    assert _pass_requests(rec) == 0  # not even after the delay

    await _call_status("call_mercier", "ended")
    await asyncio.sleep(0.07)
    assert _pass_requests(rec) == 0  # the full delay starts when the call ends
    await asyncio.sleep(0.3)
    assert _pass_requests(rec) == 1


async def test_a_call_starting_during_the_wait_cancels_it(rec, auto_on, monkeypatch):
    monkeypatch.setenv("DEMO_PASS_DELAY_S", "0.15")
    await _confirmed_incident()
    await _finish_all()
    await asyncio.sleep(0.05)
    await _supervisor_call("active")
    await asyncio.sleep(0.4)
    assert _pass_requests(rec) == 0
    await _call_status("call_mercier", "ended")
    await asyncio.sleep(0.4)
    assert _pass_requests(rec) == 1


async def test_a_reset_while_waiting_for_a_call_cancels_everything(rec, auto_on):
    await _confirmed_incident()
    await _supervisor_call("active")
    await _finish_all()
    await bus.reset_state()
    await asyncio.sleep(WAIT)
    assert _pass_requests(rec) == 0


async def test_last_check_postpones_while_a_call_is_active(rec, auto_on, monkeypatch):
    """A call that started without an event reaching the driver: postponed, not fired over it."""
    monkeypatch.setattr(demo_driver, "POSTPONE_S", 0.05)
    await _confirmed_incident()
    await _supervisor_call("ended")
    await _finish_all()
    bus.get_state().calls[0].status = "active"  # state change that did not go through an event
    await asyncio.sleep(0.3)
    assert _pass_requests(rec) == 0
    bus.get_state().calls[0].status = "ended"
    await asyncio.sleep(0.2)
    assert _pass_requests(rec) == 1


async def test_last_check_gives_up_after_the_cap(rec, auto_on, monkeypatch):
    monkeypatch.setattr(demo_driver, "POSTPONE_S", 0.05)
    monkeypatch.setattr(demo_driver, "MAX_POSTPONE_S", 0.2)
    await _confirmed_incident()
    await _supervisor_call("ended")
    await _finish_all()
    bus.get_state().calls[0].status = "active"  # never ends
    await asyncio.sleep(0.15)
    assert _pass_requests(rec) == 0
    await asyncio.sleep(0.4)
    assert _pass_requests(rec) == 1  # fired anyway


# ------------------------------------------------------------------ GET /api/demo/status


async def _get_status(api) -> dict:
    response = await api.get("/api/demo/status")
    assert response.status_code == 200
    return response.json()


async def test_status_idle_until_the_procedure_is_confirmed(api, rec, auto_on):
    assert await _get_status(api) == {"pass": "idle", "seconds_left": None, "done": 0, "total": 0, "blocked_by": []}
    await _confirmed_incident(confirm=False)
    body = await _get_status(api)
    assert body["pass"] == "idle" and body["blocked_by"] == []


async def test_status_waiting_actions_lists_what_blocks(api, rec, auto_on):
    await _confirmed_incident()
    for action_id in ALL_ACTIONS[:3]:
        await _status(action_id, "done")
    await _status("act_main_courante_event", "stopped")
    body = await _get_status(api)
    assert body["pass"] == "waiting_actions"
    assert (body["done"], body["total"]) == (3, 5)
    assert body["seconds_left"] is None
    assert body["blocked_by"] == [
        {"action_id": "act_main_courante_event", "status": "stopped"},
        {"action_id": "act_call_supervisor", "status": "proposed"},
    ]


async def test_status_waiting_call_then_countdown_then_fired(api, rec, auto_on, monkeypatch):
    monkeypatch.setenv("DEMO_PASS_DELAY_S", "0.4")
    await _confirmed_incident()
    await _supervisor_call("active")
    await _finish_all()
    body = await _get_status(api)
    assert body["pass"] == "waiting_call"
    assert (body["done"], body["total"], body["blocked_by"]) == (5, 5, [])

    await _call_status("call_mercier", "ended")
    body = await _get_status(api)
    assert body["pass"] == "countdown"
    assert 0 < body["seconds_left"] <= 0.4
    await asyncio.sleep(0.6)
    assert (await _get_status(api))["pass"] == "fired"
    assert _pass_requests(rec) == 1


async def test_status_off(api, rec, monkeypatch):
    monkeypatch.setenv("DEMO_AUTO_PASS", "off")
    await _confirmed_incident()
    await _finish_all()
    assert (await _get_status(api))["pass"] == "off"


async def test_status_fired_when_requested_by_hand(api, rec, auto_on):
    await _confirmed_incident()
    bus.set_decor_state("saeiv", {"etape": "demande_franchissement_1015"})
    assert (await _get_status(api))["pass"] == "fired"


async def test_status_cancelled_when_the_automatic_send_failed(api, rec, auto_on):
    rec.fail["/demande_franchissement_1015"] = 2
    await _confirmed_incident()
    await _finish_all()
    await asyncio.sleep(WAIT)
    assert (await _get_status(api))["pass"] == "cancelled"
    assert (await api.post("/api/demo/pass-now")).json() == {"ok": True}  # the manual way out
    assert (await _get_status(api))["pass"] == "fired"


async def test_status_back_to_idle_after_a_reset(api, rec, auto_on):
    await _confirmed_incident()
    await _finish_all()
    await bus.reset_state()
    assert (await _get_status(api))["pass"] == "idle"


# ------------------------------------------------------------------ POST /api/demo/pass-now


async def test_pass_now_fires_once_and_cancels_the_countdown(api, rec, auto_on, monkeypatch):
    monkeypatch.setenv("DEMO_PASS_DELAY_S", "0.2")
    await _confirmed_incident()
    await _finish_all()
    assert (await api.post("/api/demo/pass-now")).json() == {"ok": True}
    assert _pass_requests(rec) == 1
    await asyncio.sleep(0.4)
    assert _pass_requests(rec) == 1  # the armed countdown did not fire a second time

    again = await api.post("/api/demo/pass-now")
    assert again.status_code == 200
    assert again.json() == {"ok": False, "error": "The 1015 request was already made."}
    assert _pass_requests(rec) == 1


async def test_pass_now_works_when_actions_were_stopped_or_rejected(api, rec, auto_on):
    await _confirmed_incident()
    await _status("act_hold_1003", "stopped")
    await _status("act_partial_terminus_t2", "rejected")
    await _status("act_passenger_message", "failed")  # the others stay proposed: nothing is running
    assert (await api.post("/api/demo/pass-now")).json() == {"ok": True}
    assert _pass_requests(rec) == 1


async def test_pass_now_works_with_the_automatic_request_off(api, rec, monkeypatch):
    monkeypatch.setenv("DEMO_AUTO_PASS", "off")
    await _confirmed_incident()
    assert (await api.post("/api/demo/pass-now")).json() == {"ok": True}
    assert _pass_requests(rec) == 1


async def test_pass_now_refused_without_an_incident(api, rec):
    body = (await api.post("/api/demo/pass-now")).json()
    assert body == {"ok": False, "error": "No incident in progress."}
    assert _pass_requests(rec) == 0


async def test_pass_now_refused_while_a_call_is_active(api, rec):
    await _confirmed_incident()
    await _supervisor_call("active")
    body = (await api.post("/api/demo/pass-now")).json()
    assert body == {"ok": False, "error": "A call is in progress."}
    assert _pass_requests(rec) == 0


@pytest.mark.parametrize("running", ["approved", "running", "awaiting_confirmation"])
async def test_pass_now_refused_while_an_action_is_running(api, rec, running):
    await _confirmed_incident()
    await _status("act_hold_1003", running)
    body = (await api.post("/api/demo/pass-now")).json()
    assert body == {"ok": False, "error": "An action is still running."}
    assert _pass_requests(rec) == 0


async def test_pass_now_refused_when_made_by_hand(api, rec):
    await _confirmed_incident()
    bus.set_decor_state("saeiv", {"etape": "panne_1022", "demande_1015_en_attente": True})
    assert (await api.post("/api/demo/pass-now")).json()["ok"] is False
    assert _pass_requests(rec) == 0


async def test_pass_now_refused_in_rejeu_mode(api, rec, monkeypatch):
    monkeypatch.setattr(config, "MODE", "rejeu")
    await _confirmed_incident()
    assert (await api.post("/api/demo/pass-now")).json() == {"ok": False, "error": "Not available in replay mode."}
    assert _pass_requests(rec) == 0


async def test_pass_now_reports_a_saeiv_failure_and_can_be_pressed_again(api, rec):
    rec.fail["/demande_franchissement_1015"] = 2
    await _confirmed_incident()
    body = (await api.post("/api/demo/pass-now")).json()
    assert body == {"ok": False, "error": "The SAEIV did not answer."}
    assert _pass_requests(rec) == 2  # one retry
    assert (await api.post("/api/demo/pass-now")).json() == {"ok": True}
    assert _pass_requests(rec) == 3
