"""Scenario wiring of the calls and the safety rule (W4).

SAEIV step -> inbound call:
  panne_1022                   -> call_1022 rings
  demande_franchissement_1015  -> call_1015 rings
End of the last turn of call_1015 ("Copy, passing the signal.") -> POST franchissement_1015,
always, whatever the regulator said (deterministic demo).
SAEIV ordres/sections_occupees change -> coded SafetyRule -> block.alert (never the LLM).
block.stop -> recall call_recall_1015; at the end of Senna's turn (index 0):
  POST arret_1015 (one retry) -> block.cleared -> action.proposed act_cancel_pass_1015.
  If arret_1015 fails twice the block stays active; a new block.stop retries the POST.
block.alert -> auto-stop timer (BLOCK_AUTO_STOP_S, default 10 s, "0"/"off" = disabled, never in rejeu):
  if the regulator has not clicked Stop by then, Senna runs the very same path by itself
  (block.cleared stopped_by "senna"). block.stop, block.cleared and demo.reset cancel the timer.
act_call_supervisor (target "call"): action.approve -> call_mercier; its end -> done, verified.
"""

import asyncio
import logging
import os
import re

from .. import bus, config, saeiv_agent
from ..contract import Action
from ..observateurs import detection  # noqa: F401  (registered first: incident.detected precedes call.inbound)
from ..regles import SafetyRule
from . import engine, saeiv

logger = logging.getLogger(__name__)

# Passengers on board tram 1022 (from the call: "about 80 passengers"), used in the block text.
PASSENGERS = {"1022": 80}

BREAKDOWN_ETAPE = "panne_1022"
PASS_REQUEST_ETAPE = "demande_franchissement_1015"
ETAPE_CALLS = {BREAKDOWN_ETAPE: "call_1022", PASS_REQUEST_ETAPE: "call_1015"}

# Actions with target "call" -> the call they place. Others belong to W3 (H executor).
CALL_ACTIONS = {"act_call_supervisor": "call_mercier"}

RECALL_CALL = "call_recall_1015"
CANCEL_ACTION_ID = "act_cancel_pass_1015"
DEFAULT_AUTO_STOP_S = 10.0

rule = SafetyRule()
_resolve_lock = asyncio.Lock()
_auto_stop_task: asyncio.Task | None = None
_stopped_by: str = "regulator"  # who started the stop that is being resolved


def auto_stop_delay() -> float | None:
    """BLOCK_AUTO_STOP_S, read at call time: seconds before Senna stops the tram alone.

    None (disabled) for "0", "off", "false", "no", "none", a negative or an invalid value, and
    always in MODE=rejeu (the replay is a recording: nothing may act on its own).
    """
    if config.MODE == "rejeu":
        return None
    raw = os.environ.get("BLOCK_AUTO_STOP_S", "").strip().lower()
    if not raw:
        return DEFAULT_AUTO_STOP_S
    try:
        delay = float(raw)
    except ValueError:  # "off", "false", garbage
        return None
    return delay if delay > 0 else None


def _seconds(delay: float) -> str:
    return f"{delay:g}"


def block_resolution(vehicle: str, stopped_by: str, delay: float | None) -> str:
    """The text of block.cleared: who decided, in one short sentence.

    The pass order itself is cancelled later by the agent (action `act_cancel_pass_1015`, which
    carries its own time): this text only says the tram was stopped and the driver recalled by radio.
    """
    if stopped_by == "senna":
        within = f"{_seconds(delay)} s" if delay else "the delay"
        return (
            f"No decision within {within}: Senna stopped tram {vehicle} by itself "
            "(driver recalled by radio)."
        )
    return f"Tram {vehicle} stopped by the regulator (driver recalled by radio)."


# ------------------------------------------------------------------ inbound triggers


@bus.on_change("saeiv.etape")
async def _on_etape(new, old) -> None:
    call_id = ETAPE_CALLS.get(new)
    if call_id is not None:
        await engine.start_inbound(call_id)


@engine.on_call_ended("call_1015")
async def _after_1015_call(call_id: str, completed: bool) -> None:
    if completed:
        await saeiv.post_scenario("franchissement_1015")


# ------------------------------------------------------------------ safety rule


async def _check_rule(*_) -> None:
    state = bus.decor_state("saeiv")
    if not isinstance(state, dict):
        return
    for block in rule.check(state, PASSENGERS):
        await bus.publish("block.alert", {**block, "auto_stop_s": auto_stop_delay()})


bus.on_change("saeiv.ordres")(_check_rule)
bus.on_change("saeiv.sections_occupees")(_check_rule)


# ------------------------------------------------------------------ block.stop -> recall


@bus.on_command("block.stop")
async def _on_block_stop(data) -> dict:
    block = bus.get_state().block
    if block is None or block.block_id != data.block_id or block.status != "active":
        return {"ignored": True}
    return await _begin_stop(block, "regulator")


async def _begin_stop(block, stopped_by: str) -> dict:
    """The one path to stop the tram, taken by the regulator's Stop and by the auto-stop timer."""
    global _stopped_by
    if not engine.is_started(RECALL_CALL):
        _cancel_auto_stop()
        _stopped_by = stopped_by
        return {"recall": await engine.start_outbound(RECALL_CALL)}
    if engine.is_active(RECALL_CALL) or not _recall_ended():
        return {"ignored": True}  # the recall call is still going on
    # Recall over but the block is still active: arret_1015 failed earlier -> retry it
    # directly, without replaying the call.
    _cancel_auto_stop()
    _stopped_by = stopped_by
    return {"retry": await _resolve_block()}


# ------------------------------------------------------------------ automatic stop


@bus.on_event("block.alert")
async def _arm_auto_stop(envelope: dict) -> None:
    """Arm the timer for the delay the cockpit counts down (Block.auto_stop_s)."""
    _cancel_auto_stop()
    block = envelope["data"]
    delay = block.get("auto_stop_s")
    if config.MODE == "rejeu" or not delay or block.get("status") != "active":
        return
    global _auto_stop_task
    _auto_stop_task = asyncio.create_task(_auto_stop_after(block["block_id"], float(delay)))


@bus.on_event("block.cleared")
async def _disarm_auto_stop(envelope: dict) -> None:
    _cancel_auto_stop()


def _cancel_auto_stop() -> None:
    global _auto_stop_task
    task, _auto_stop_task = _auto_stop_task, None
    if task is not None and not task.done():
        try:
            task.cancel()
        except RuntimeError:  # its event loop is already closed (previous demo run / test)
            pass


async def _auto_stop_after(block_id: str, delay: float) -> None:
    """No decision within `delay` s and the block is still active: stop the tram by Senna."""
    global _auto_stop_task
    await asyncio.sleep(delay)
    _auto_stop_task = None  # firing now: a later cancel must not cancel this very run
    block = bus.get_state().block
    if block is None or block.block_id != block_id or block.status != "active":
        return
    logger.warning("No decision within %g s: Senna stops tram %s by itself", delay, block.vehicle)
    try:
        await _begin_stop(block, "senna")
    except Exception:
        logger.exception("automatic stop of block %s failed", block_id)


def _recall_ended() -> bool:
    call = next((c for c in bus.get_state().calls if c.id == RECALL_CALL), None)
    return call is not None and call.status == "ended"


@engine.on_turn_ended(RECALL_CALL, 0)
async def _after_senna_recall_turn(call_id: str, index: int) -> None:
    await _resolve_block()


async def _resolve_block() -> bool:
    """Stop 1015 in the SAEIV (one retry), then clear the block and propose the cancel action.

    If both attempts fail nothing is published: the block stays active (red banner) so the
    cockpit never claims the tram is stopped when the SAEIV may still have it running.
    A new block.stop retries. Never publishes block.cleared / the action twice.
    """
    async with _resolve_lock:
        block = bus.get_state().block
        if block is None or block.status != "active":
            return False
        if not (await saeiv.post_scenario("arret_1015") or await saeiv.post_scenario("arret_1015")):
            logger.warning(
                "arret_1015 failed twice: block %s stays active, press 'Stop' again to retry",
                block.block_id,
            )
            return False
        await bus.publish(
            "block.cleared",
            {
                "block_id": block.block_id,
                "resolution": block_resolution(block.vehicle, _stopped_by, block.auto_stop_s),
                "stopped_by": _stopped_by,
            },
        )
        if not any(a.id == CANCEL_ACTION_ID for a in bus.get_state().actions):
            await bus.publish("action.proposed", _cancel_action(block))
        return True


def _find_order(block) -> dict | None:
    """The franchissement order of the block's tram, read from the SAEIV state."""
    state = bus.decor_state("saeiv") or {}
    orders = [
        o
        for o in state.get("ordres") or []
        if isinstance(o, dict)
        and o.get("type") == "franchissement"
        and str((o.get("params") or {}).get("parc")) == block.vehicle
    ]
    return orders[-1] if orders else None


def _cancel_action(block) -> Action:
    order = _find_order(block)
    label = (order or {}).get("libelle") or block.order
    hhmm = (order or {}).get("heure") or bus.now_ts()[:5]
    option = f"{hhmm} - {label}"
    params = (order or {}).get("params") or {}
    place = re.sub(r"\s+V\d+$", "", str(params.get("signal") or "")) or "the signal"
    state = bus.decor_state("saeiv") or {}
    occupant = next(
        (
            str(r.get("parc"))
            for r in state.get("rames") or []
            if isinstance(r, dict) and r.get("etat") == "panne" and str(r.get("parc")) != block.vehicle
        ),
        "1022",
    )
    return Action(
        id=CANCEL_ACTION_ID,
        target="saeiv",
        title=f"Cancel the pass order for tram {block.vehicle}",
        reason=(
            f"The pass order given to {block.vehicle} at {place} conflicts with "
            f"section {block.section}, occupied by {occupant}."
        ),
        instruction=saeiv_agent.cancel_instruction(option),
        fields={"Ordre": option},
        status="proposed",
        mode="agent",
        live_url=None,
        steps=[],
        verified=None,
    )


# ------------------------------------------------------------------ call actions


def _call_action(action_id: str):
    """The proposed/running Action when it is one of ours (target "call"), else None."""
    call_id = CALL_ACTIONS.get(action_id)
    action = next((a for a in bus.get_state().actions if a.id == action_id), None)
    if call_id is None or action is None or action.target != "call":
        return None, None
    return action, call_id


async def _set_action(action_id: str, status: str, verified: bool | None = None) -> None:
    await bus.publish(
        "action.updated",
        {
            "action_id": action_id,
            "status": status,
            "mode": "agent",
            "live_url": None,
            "verified": verified,
        },
    )


@bus.on_command("action.approve")
async def _on_approve(data) -> dict | None:
    action, call_id = _call_action(data.action_id)
    if action is None or action.status != "proposed":
        return None
    await _set_action(action.id, "approved")
    await _set_action(action.id, "running")
    await engine.start_outbound(call_id)
    return {"call": call_id}


@bus.on_command("action.reject")
async def _on_reject(data) -> dict | None:
    action, _ = _call_action(data.action_id)
    if action is None or action.status != "proposed":
        return None
    await _set_action(action.id, "rejected")
    return {"rejected": action.id}


@bus.on_command("action.stop")
async def _on_stop(data) -> dict | None:
    """Stop button on a running call action: hang up, action ends "stopped"."""
    action, call_id = _call_action(data.action_id)
    if action is None or action.status != "running":
        return None
    await _set_action(action.id, "stopped")
    await engine.hangup(call_id)
    return {"stopped": action.id}


@engine.on_call_ended("call_mercier")
async def _after_supervisor_call(call_id: str, completed: bool) -> None:
    action, _ = _call_action("act_call_supervisor")
    if action is None or action.status != "running":
        return
    if completed:
        await _set_action(action.id, "done", verified=True)
    else:  # regulator hung up before the supervisor was briefed
        await _set_action(action.id, "failed", verified=False)


# ------------------------------------------------------------------ reset


@bus.on_reset
async def _on_reset() -> None:
    global _resolve_lock, _stopped_by
    _cancel_auto_stop()
    rule.reset()
    _resolve_lock = asyncio.Lock()
    _stopped_by = "regulator"
