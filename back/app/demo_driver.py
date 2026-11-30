"""Demo driver: the jury only presses "Start the demo", nothing else needs a trigger outside Senna.

POST /api/demo/start
  Resets Senna and the three décors (the same path as demo.reset), makes sure the SAEIV scenario is
  reset, then starts the breakdown (SAEIV scenario `panne_1022`). Always HTTP 200:
  {"ok": true} or {"ok": false, "error": "<short English reason>"}. A second call while the first is
  still running is ignored ({"ok": true, "ignored": true}).

Automatic 1015 request (instead of the human clicking "Demande franchissement 1015" in /admin)
  Per incident, exactly once, only when the demo flow is truly complete: a confirmed procedure and ALL
  its actions `done` (the saeiv / siv / main_courante actions verified and the supervisor call action).
  `stopped`, `failed`, `rejected` or an action left unapproved never trigger it. Then, once no call is
  `ringing` / `active`, DEMO_PASS_DELAY_S seconds later (default 5) Senna POSTs the SAEIV scenario
  `demande_franchissement_1015`; a last check right before firing postpones by a few seconds while a call
  is active (up to 60 s, then it fires anyway). The countdown is cancelled by a demo reset, an incident
  change, an action that leaves `done` (Retry: re-armed when all are done again) or a call that starts.
  Nothing fires when the request was already made by hand (call_1015 or a block in the state, or the SAEIV
  already past the request). DEMO_AUTO_PASS=off switches it off, and it never fires in MODE=rejeu.

GET /api/demo/status   what the cockpit shows around the request (cheap, no side effect, always 200)
POST /api/demo/pass-now   "Continue anyway": fires the request now, with the same once-per-incident guards
"""

import asyncio
import logging
import os

from fastapi import APIRouter

from . import bus, config
from .appels import saeiv
from .reset import run_demo_reset

logger = logging.getLogger(__name__)

router = APIRouter()

BREAKDOWN_STEP = "panne_1022"
PASS_REQUEST_STEP = "demande_franchissement_1015"
PASS_CALL_ID = "call_1015"

# Actions of the demo flow: the three H-agent targets + the supervisor call ("passation" is not part of it).
DEMO_TARGETS = ("saeiv", "siv", "main_courante", "call")
CANCEL_ACTION_ID = "act_cancel_pass_1015"  # proposed after the 1015 block, not part of the flow
ACTIVE = ("approved", "running", "awaiting_confirmation")  # an agent (or the call) is working on it

# After a SAEIV step is already past the request, nothing more to trigger.
_PASS_STARTED_ETAPES = ("demande_franchissement_1015", "franchissement_1015", "arret_1015")

# How long start waits for the observer to see the reset SAEIV before posting the breakdown
# (a stale "panne_1022" snapshot would otherwise swallow the change and hide the new incident).
OBSERVER_SYNC_S = 3.0
_OBSERVER_POLL_S = 0.1

DEFAULT_PASS_DELAY_S = 5.0
# Last check before firing: a call is going on -> look again every POSTPONE_S, give up after MAX_POSTPONE_S.
POSTPONE_S = 3.0
MAX_POSTPONE_S = 60.0


# ------------------------------------------------------------------ settings (read at call time)


def auto_pass_enabled() -> bool:
    if config.MODE == "rejeu":
        return False
    return os.environ.get("DEMO_AUTO_PASS", "on").strip().lower() not in ("off", "0", "false", "no")


def pass_delay_s() -> float:
    try:
        return max(0.0, float(os.environ.get("DEMO_PASS_DELAY_S", DEFAULT_PASS_DELAY_S)))
    except ValueError:
        return DEFAULT_PASS_DELAY_S


# ------------------------------------------------------------------ POST /api/demo/start

_starting = False


async def _post_scenario(step: str) -> bool:
    """SAEIV scenario call: short timeout (appels.saeiv), one retry."""
    return await saeiv.post_scenario(step) or await saeiv.post_scenario(step)


async def _wait_observer_clean() -> None:
    """Wait until the observer's last SAEIV snapshot shows the reset step (no stale breakdown)."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + OBSERVER_SYNC_S
    while loop.time() < deadline:
        snapshot = bus.decor_state("saeiv")
        if not isinstance(snapshot, dict) or snapshot.get("etape") in (None, "reset"):
            return  # no observer running yet, or it saw the reset
        await asyncio.sleep(_OBSERVER_POLL_S)
    logger.warning("start: the observer still shows the previous SAEIV step, going on anyway")


async def start_demo() -> dict:
    global _starting
    if _starting:
        return {"ok": True, "ignored": True}
    _starting = True
    try:
        try:
            reset = await run_demo_reset()  # Senna + fake décors + POST reset on the 3 décors
        except Exception as exc:
            logger.exception("start: demo reset failed")
            return {"ok": False, "error": f"Senna reset failed: {type(exc).__name__}"}
        if config.MODE == "rejeu":
            return {"ok": True}  # the replay restarts by itself on reset, no décor to drive
        if (reset.get("decors") or {}).get("saeiv") != "ok" and not await _post_scenario("reset"):
            return {"ok": False, "error": "The SAEIV did not answer the reset."}
        await _wait_observer_clean()
        if not await _post_scenario(BREAKDOWN_STEP):
            return {"ok": False, "error": "The SAEIV did not start the breakdown."}
        return {"ok": True}
    finally:
        _starting = False


@router.post("/api/demo/start")
async def demo_start_endpoint() -> dict:
    return await start_demo()


# ------------------------------------------------------------------ automatic 1015 request

_task: asyncio.Task | None = None
_task_incident: str | None = None
_fired: set[str] = set()  # incident ids whose request was made (or found already made)
_confirmed_for: str | None = None  # incident whose procedure the regulator confirmed
_failed: set[str] = set()  # incidents whose automatic send failed (the SAEIV did not answer)
_deadline: float = 0.0  # loop time at which the armed countdown ends


def _cancel() -> None:
    global _task, _task_incident
    task, _task, _task_incident = _task, None, None
    if task is not None and not task.done() and task is not asyncio.current_task():
        task.cancel()


def _call_in_progress() -> bool:
    return any(c.status in ("ringing", "active") for c in bus.get_state().calls)


def _demo_actions() -> list:
    return [a for a in bus.get_state().actions if a.target in DEMO_TARGETS and a.id != CANCEL_ACTION_ID]


def _confirmed_incident() -> str | None:
    """The current incident id when its procedure is confirmed, else None."""
    state = bus.get_state()
    if state.incident is None or state.incident.incident_id != _confirmed_for:
        return None  # no incident, or its procedure is not confirmed (another incident's was)
    if state.procedure is None or state.procedure.status != "confirmed":
        return None
    return state.incident.incident_id


def _ready_incident(*, ignore_calls: bool = False) -> str | None:
    """The current incident id when the 1015 request may be scheduled, else None.

    A procedure is confirmed, there are actions and ALL are `done`, and no call is ringing or
    active (unless ignore_calls).
    """
    if not auto_pass_enabled():
        return None
    incident_id = _confirmed_incident()
    if incident_id is None:
        return None
    actions = _demo_actions()
    if not actions or any(a.status != "done" for a in actions):
        return None
    if not ignore_calls and _call_in_progress():
        return None
    return incident_id


def _already_requested() -> bool:
    """The 1015 request was made by hand (or is already further along)."""
    state = bus.get_state()
    if state.block is not None or any(c.id == PASS_CALL_ID for c in state.calls):
        return True
    snapshot = bus.decor_state("saeiv")
    if isinstance(snapshot, dict):
        return bool(snapshot.get("demande_1015_en_attente")) or snapshot.get("etape") in _PASS_STARTED_ETAPES
    return False


async def _send_pass(incident_id: str) -> str:
    """POST the 1015 request once per incident: "sent", "by_hand" (already made) or "failed"."""
    _fired.add(incident_id)  # before the await: a second caller sees it
    _failed.discard(incident_id)
    if _already_requested():
        return "by_hand"
    if await _post_scenario(PASS_REQUEST_STEP):
        return "sent"
    _fired.discard(incident_id)  # a later action event re-arms it; pass-now and /admin still work
    _failed.add(incident_id)
    return "failed"


async def _fire_after(incident_id: str, delay_s: float) -> None:
    await asyncio.sleep(delay_s)
    # Last check right before firing: a call may have started without an event reaching us.
    waited = 0.0
    while _call_in_progress() and waited < MAX_POSTPONE_S:
        await asyncio.sleep(POSTPONE_S)
        waited += POSTPONE_S
    # Re-check everything: the regulator may have relaunched an action or pressed the button.
    if _ready_incident(ignore_calls=True) != incident_id or incident_id in _fired:
        return
    outcome = await _send_pass(incident_id)
    if outcome == "sent":
        logger.info("auto 1015 request sent for %s", incident_id)
    elif outcome == "by_hand":
        logger.info("auto 1015 request skipped: already made by hand")
    else:
        logger.warning("auto 1015 request failed for %s: use Continue anyway or /admin", incident_id)


async def _evaluate(*_) -> None:
    """Arm, keep or cancel the wait, from the state after each relevant event."""
    global _task, _task_incident, _deadline
    incident_id = _ready_incident()
    if incident_id is None or incident_id in _fired:
        _cancel()
        return
    if _task is not None and not _task.done() and _task_incident == incident_id:
        return  # already counting down for this incident: `done` updates do not restart it
    _cancel()
    _task_incident = incident_id
    delay = pass_delay_s()
    _deadline = asyncio.get_running_loop().time() + delay
    _task = asyncio.create_task(_fire_after(incident_id, delay))


@bus.on_event("procedure.confirmed")
async def _on_confirmed(envelope: dict) -> None:
    global _confirmed_for
    incident = bus.get_state().incident
    _confirmed_for = incident.incident_id if incident is not None else None
    await _evaluate()


for _event in ("action.proposed", "action.updated", "incident.detected", "call.inbound", "call.outbound", "call.updated"):
    bus.on_event(_event)(_evaluate)


@bus.on_reset
async def _on_reset() -> None:
    global _confirmed_for
    _confirmed_for = None
    _cancel()
    _fired.clear()
    _failed.clear()


# ------------------------------------------------------------------ status + "Continue anyway"


def _countdown_live() -> bool:
    return _task is not None and not _task.done()


def demo_status() -> dict:
    """What the cockpit shows about the 1015 request (see the module docstring)."""
    state = bus.get_state()
    actions = _demo_actions()
    blocked = [{"action_id": a.id, "status": a.status} for a in actions if a.status != "done"]
    status = {
        "pass": "idle",
        "seconds_left": None,
        "done": len(actions) - len(blocked),
        "total": len(actions),
        "blocked_by": [],
    }
    incident_id = state.incident.incident_id if state.incident is not None else None
    if incident_id is not None and (incident_id in _fired or _already_requested()):
        status["pass"] = "fired"
    elif not auto_pass_enabled():
        status["pass"] = "off"
    elif _confirmed_incident() is None:
        status["pass"] = "idle"
    elif blocked or not actions:
        status["pass"] = "waiting_actions"
        status["blocked_by"] = blocked
    elif _call_in_progress():
        status["pass"] = "waiting_call"
    elif _countdown_live():
        status["pass"] = "countdown"
        status["seconds_left"] = round(max(0.0, _deadline - asyncio.get_running_loop().time()), 2)
    elif incident_id in _failed:
        status["pass"] = "cancelled"  # the automatic send failed: Continue anyway / /admin still work
    else:
        status["pass"] = "countdown"
        status["seconds_left"] = pass_delay_s()  # all done, the wait is about to be armed
    return status


@router.get("/api/demo/status")
async def demo_status_endpoint() -> dict:
    return demo_status()


async def pass_now() -> dict:
    state = bus.get_state()
    if config.MODE == "rejeu":
        return {"ok": False, "error": "Not available in replay mode."}
    if state.incident is None:
        return {"ok": False, "error": "No incident in progress."}
    incident_id = state.incident.incident_id
    if incident_id in _fired or _already_requested():
        return {"ok": False, "error": "The 1015 request was already made."}
    if _call_in_progress():
        return {"ok": False, "error": "A call is in progress."}
    if any(a.status in ACTIVE for a in _demo_actions()):
        return {"ok": False, "error": "An action is still running."}
    _cancel()  # the automatic countdown, if any: it is firing now
    if await _send_pass(incident_id) == "failed":
        return {"ok": False, "error": "The SAEIV did not answer."}
    return {"ok": True}


@router.post("/api/demo/pass-now")
async def demo_pass_now_endpoint() -> dict:
    return await pass_now()
