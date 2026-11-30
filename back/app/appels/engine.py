"""Calls engine: ringing -> active -> ended, driven by the front's commands.

Scripted turns come from audio/*/script.json. The front plays each turn (audio file or
live speech through Gladia) and reports `call.turn_ended`; the back only advances the
turn pointer. Outbound calls go `active` by themselves. Other modules attach side
effects with `on_turn_ended` / `on_call_ended` (see flows.py).

Everything is serialised by one lock so the same commands always give the same events.
Only an exact `call.turn_ended` for the current turn advances a call: duplicates and
stale indexes are ignored.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable

from .. import bus
from ..contract import Call
from .scripts import load_call

logger = logging.getLogger(__name__)

# call_id -> index of the turn being played (None once ended)
_current: dict[str, int | None] = {}
_final_sent: set[tuple[str, int]] = set()  # (call_id, turn index) whose final transcript went out
_lock = asyncio.Lock()

TurnHook = Callable[[str, int], Awaitable[None]]
EndHook = Callable[[str, bool], Awaitable[None]]  # (call_id, completed)
_turn_hooks: dict[tuple[str, int], list[TurnHook]] = {}
_end_hooks: dict[str, list[EndHook]] = {}


def on_turn_ended(call_id: str, index: int):
    """Run after turn `index` of the call finished and the pointer moved on."""

    def decorator(fn: TurnHook) -> TurnHook:
        _turn_hooks.setdefault((call_id, index), []).append(fn)
        return fn

    return decorator


def on_call_ended(call_id: str):
    """Run once the call is over. completed=False when the regulator hung up early."""

    def decorator(fn: EndHook) -> EndHook:
        _end_hooks.setdefault(call_id, []).append(fn)
        return fn

    return decorator


# ------------------------------------------------------------------ helpers


def _find(call_id: str) -> Call | None:
    return next((c for c in bus.get_state().calls if c.id == call_id), None)


def is_started(call_id: str) -> bool:
    return call_id in _current


def is_active(call_id: str) -> bool:
    call = _find(call_id)
    return call is not None and call.status == "active"


async def _run(hooks, *args) -> None:
    for hook in hooks:
        try:
            await hook(*args)
        except Exception:
            logger.exception("call hook failed (%s)", args)


async def _update(call_id: str, status: str, turn: int | None) -> None:
    _current[call_id] = turn
    await bus.publish(
        "call.updated", {"call_id": call_id, "status": status, "current_turn": turn}
    )


async def _end(call_id: str, completed: bool) -> None:
    await _update(call_id, "ended", None)
    await _run(_end_hooks.get(call_id, ()), call_id, completed)


# ------------------------------------------------------------------ starting


async def start_inbound(call_id: str) -> bool:
    """Ring an inbound call (once per demo run)."""
    async with _lock:
        if call_id in _current:
            return False
        call = load_call(call_id)
        if call is None:
            return False
        _current[call_id] = None
        await bus.publish("call.inbound", call)
        return True


async def start_outbound(call_id: str) -> bool:
    """Place an outbound call: it is announced, then active on turn 0 by itself."""
    async with _lock:
        if call_id in _current:
            return False
        call = load_call(call_id)
        if call is None:
            return False
        _current[call_id] = None
        await bus.publish("call.outbound", call)
        await _update(call_id, "active", 0)
        return True


# ------------------------------------------------------------------ commands


@bus.on_command("call.answer")
async def _on_answer(data) -> dict:
    async with _lock:
        call = _find(data.call_id)
        if call is None or call.status != "ringing" or call.direction != "inbound":
            return {"ignored": True}
        await _update(call.id, "active", 0)
        return {"status": "active"}


@bus.on_command("call.turn_ended")
async def _on_turn_ended(data) -> dict:
    async with _lock:
        call = _find(data.call_id)
        if call is None or call.status != "active" or _current.get(call.id) != data.index:
            return {"ignored": True}
        nxt = data.index + 1
        if nxt < len(call.turns):
            await _update(call.id, "active", nxt)
            await _run(_turn_hooks.get((call.id, data.index), ()), call.id, data.index)
            return {"status": "active", "current_turn": nxt}
        await _end(call.id, completed=True)
        return {"status": "ended"}


@bus.on_command("call.hangup")
async def _on_hangup(data) -> dict:
    return await hangup(data.call_id)


async def hangup(call_id: str) -> dict:
    async with _lock:
        call = _find(call_id)
        if call is None or call.status == "ended":
            return {"ignored": True}
        await _end(call_id, completed=False)
        return {"status": "ended"}


@bus.on_command("call.transcript")
async def _on_transcript(data) -> dict:
    """Gladia text of a controller turn (front -> back), republished as an event."""
    async with _lock:
        call = _find(data.call_id)
        turn = next((t for t in call.turns if t.index == data.index), None) if call else None
        if turn is None or turn.speaker != "controller":
            return {"ignored": True}
        if data.final:
            # the front can resend the final text of a turn (second STT result, reconnect): once only
            if (data.call_id, data.index) in _final_sent:
                return {"ignored": True}
            _final_sent.add((data.call_id, data.index))
        await bus.publish("call.transcript", data)
        return {"ok": True}


@bus.on_reset
async def _on_reset() -> None:
    global _lock
    _current.clear()
    _final_sent.clear()
    _lock = asyncio.Lock()  # a fresh lock per demo run (never tied to an old event loop)
