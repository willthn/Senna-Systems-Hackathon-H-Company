"""In-process event bus — the contract other chantiers (W2/W3/W4) code against.

- publish(): validate an event against contrat/types.py, fold it into the
  in-memory State, append it to the incident chronology, broadcast it to every
  WebSocket client, then run on_event() subscribers.
- on_event(): modules subscribe to published event envelopes ("*" = all).
- on_command()/dispatch_command(): front commands (POST /api/command).
- on_change(): observers report decor diffs here ("saeiv.etape", ...).
- on_reset(): modules clear their own state on demo.reset.
- decor_state()/decor_status(): last raw /api/state JSON and health per decor.
"""

import logging
import re
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any, Literal

from fastapi import WebSocket
from pydantic import BaseModel

from . import config
from .contract import EVENTS, EventAdapter, State, Thought, parse_command

logger = logging.getLogger(__name__)

MAX_THOUGHTS = 30  # Action.thoughts keeps the last 30 (contrat/events.md, action.thought)

DecorName = Literal["saeiv", "siv", "mc"]
DECOR_NAMES: tuple[str, ...] = ("saeiv", "siv", "mc")

# ------------------------------------------------------------------ store

_state = State()
_chronology: dict[str, list[dict]] = {}
_current_incident: str | None = None
_clock_override: str | None = None  # rejeu mode drives a virtual clock


def get_state() -> State:
    return _state


def get_chronology(incident_id: str) -> list[dict] | None:
    entries = _chronology.get(incident_id)
    return list(entries) if entries is not None else None


def set_clock(ts: str | None) -> None:
    """Force the ts used by publish() (rejeu replay). None = back to decor clock."""
    global _clock_override
    _clock_override = ts


def now_ts() -> str:
    """HH:MM:SS — last SAEIV `heure`, else the local clock."""
    if _clock_override:
        return _clock_override
    decor = decor_state("saeiv")
    if isinstance(decor, dict):
        heure = decor.get("heure")
        if isinstance(heure, str) and re.match(r"^\d{2}:\d{2}:\d{2}", heure):
            return heure[:8]
    return datetime.now().strftime("%H:%M:%S")


# ------------------------------------------------------------------ publish

_ws_clients: set[WebSocket] = set()


def add_ws(ws: WebSocket) -> None:
    _ws_clients.add(ws)


def remove_ws(ws: WebSocket) -> None:
    _ws_clients.discard(ws)


async def _broadcast(envelope: dict) -> None:
    dead = []
    for ws in list(_ws_clients):
        try:
            await ws.send_json(envelope)
        except Exception:
            dead.append(ws)
    for ws in dead:
        _ws_clients.discard(ws)


def _find_call(call_id: str):
    return next((c for c in _state.calls if c.id == call_id), None)


def _find_action(action_id: str):
    return next((a for a in _state.actions if a.id == action_id), None)


def _apply(event_type: str, data: BaseModel) -> None:
    """Fold a validated event payload into the in-memory State."""
    global _state
    if event_type == "state.full":
        _state = data  # type: ignore[assignment]
    elif event_type == "incident.detected":
        _state.incident = data  # type: ignore[assignment]
    elif event_type in ("call.inbound", "call.outbound"):
        idx = next((i for i, c in enumerate(_state.calls) if c.id == data.id), None)  # type: ignore[attr-defined]
        if idx is None:
            _state.calls.append(data)  # type: ignore[arg-type]
        else:
            _state.calls[idx] = data  # type: ignore[assignment]
    elif event_type == "call.updated":
        call = _find_call(data.call_id)  # type: ignore[attr-defined]
        if call is not None:
            call.status = data.status  # type: ignore[attr-defined]
    elif event_type == "call.transcript":
        if data.final:  # type: ignore[attr-defined]
            call = _find_call(data.call_id)  # type: ignore[attr-defined]
            turn = (
                next((t for t in call.turns if t.index == data.index), None)  # type: ignore[union-attr]
                if call is not None
                else None
            )
            if turn is not None:
                turn.transcript = data.text  # type: ignore[attr-defined]
    elif event_type == "procedure.proposed":
        _state.procedure = data  # type: ignore[assignment]
    elif event_type == "procedure.confirmed":
        if _state.procedure is not None and _state.procedure.procedure_id == data.procedure_id:  # type: ignore[attr-defined]
            _state.procedure.status = "confirmed"
    elif event_type == "procedure.question_answered":
        proc = _state.procedure
        if (
            proc is not None
            and proc.procedure_id == data.procedure_id  # type: ignore[attr-defined]
            and 0 <= data.index < len(proc.questions)  # type: ignore[attr-defined]
        ):
            # `answers` is always as long as `questions`, None until answered
            answers = [proc.answers[i] if i < len(proc.answers) else None for i in range(len(proc.questions))]
            answers[data.index] = data.answer  # type: ignore[attr-defined]
            proc.answers = answers
    elif event_type == "procedure.confidence_updated":
        proc = _state.procedure
        if proc is not None and proc.procedure_id == data.procedure_id:  # type: ignore[attr-defined]
            proc.confidence = data.confidence  # type: ignore[attr-defined]
            proc.confidence_why = data.confidence_why  # type: ignore[attr-defined]
    elif event_type == "procedure.step_updated":
        proc = _state.procedure
        if (
            proc is not None
            and proc.procedure_id == data.procedure_id  # type: ignore[attr-defined]
            and 0 <= data.index < len(proc.steps)  # type: ignore[attr-defined]
        ):
            ticked = {i for i in proc.steps_done if 0 <= i < len(proc.steps)}
            if data.done:  # type: ignore[attr-defined]
                ticked.add(data.index)  # type: ignore[attr-defined]
            else:
                ticked.discard(data.index)  # type: ignore[attr-defined]
            proc.steps_done = sorted(ticked)  # no duplicates, ascending
    elif event_type == "context.linkup":
        _state.linkup = data  # type: ignore[assignment]
    elif event_type == "action.proposed":
        idx = next((i for i, a in enumerate(_state.actions) if a.id == data.id), None)  # type: ignore[attr-defined]
        if idx is None:
            _state.actions.append(data)  # type: ignore[arg-type]
        else:
            _state.actions[idx] = data  # type: ignore[assignment]
    elif event_type == "action.updated":
        action = _find_action(data.action_id)  # type: ignore[attr-defined]
        if action is not None:
            action.status = data.status  # type: ignore[attr-defined]
            action.mode = data.mode  # type: ignore[attr-defined]
            action.live_url = data.live_url  # type: ignore[attr-defined]
            action.verified = data.verified  # type: ignore[attr-defined]
    elif event_type == "action.step":
        action = _find_action(data.action_id)  # type: ignore[attr-defined]
        if action is not None:
            action.steps.append(data.label)  # type: ignore[attr-defined]
    elif event_type == "action.thought":
        action = _find_action(data.action_id)  # type: ignore[attr-defined]
        if action is not None:
            action.thoughts.append(Thought(index=data.index, kind=data.kind, text=data.text))  # type: ignore[attr-defined]
            del action.thoughts[:-MAX_THOUGHTS]  # the last 30 are kept
    elif event_type == "action.confirmation_requested":
        pass  # no state change
    elif event_type == "block.alert":
        _state.block = data  # type: ignore[assignment]
    elif event_type == "block.cleared":
        if _state.block is not None and _state.block.block_id == data.block_id:  # type: ignore[attr-defined]
            _state.block.status = "cleared"
            _state.block.stopped_by = data.stopped_by  # type: ignore[attr-defined]
    elif event_type == "recap":
        _state.recap = data  # type: ignore[assignment]
    else:
        logger.debug("publish: no reducer for %s", event_type)


def _log_chronology(envelope: dict) -> None:
    """Every broadcast event is stored per incident_id.

    incident.detected sets the current incident; events carrying data.incident_id
    use it; events without one attach to the current incident; events before any
    incident and state.full are never logged.
    """
    global _current_incident
    event_type = envelope["type"]
    if event_type == "state.full":
        return
    data = envelope["data"]
    incident_id = data.get("incident_id") if isinstance(data, dict) else None
    if event_type == "incident.detected":
        _current_incident = incident_id
    if _current_incident is None:
        return
    key = incident_id or _current_incident
    _chronology.setdefault(key, []).append(envelope)


async def publish(type_: str, data: dict | BaseModel) -> dict:
    """Validate, fold into State, log to the chronology, broadcast to /ws."""
    raw = data.model_dump(mode="json") if isinstance(data, BaseModel) else data
    envelope = {"type": type_, "ts": now_ts(), "data": raw}
    # Raises pydantic ValidationError (a ValueError) on contract violations.
    validated = EventAdapter.validate_python(envelope)
    env = validated.model_dump(mode="json")
    _apply(validated.type, validated.data)
    _log_chronology(env)
    await _broadcast(env)
    await _fire_event_handlers(env)
    return env


# ------------------------------------------------------------------ event subscribers

_EventHandler = Callable[[dict], Awaitable[None]]
_event_handlers: dict[str, list[_EventHandler]] = {}


def on_event(type_: str) -> Callable[[_EventHandler], _EventHandler]:
    """@bus.on_event("call.inbound") — or "*" for every published event.

    The handler receives the validated envelope {type, ts, data} (data as a
    JSON dict). Several handlers per type run in registration order; a failing
    handler is logged and never breaks publish() or the other handlers.
    """

    def decorator(fn: _EventHandler) -> _EventHandler:
        _event_handlers.setdefault(type_, []).append(fn)
        return fn

    return decorator


async def _fire_event_handlers(envelope: dict) -> None:
    """Typed handlers first, then the "*" handlers, each isolated."""
    handlers = [
        *_event_handlers.get(envelope["type"], ()),
        *_event_handlers.get("*", ()),
    ]
    for handler in handlers:
        try:
            await handler(envelope)
        except Exception:
            logger.exception("on_event %s handler failed", envelope["type"])


# ------------------------------------------------------------------ commands

_CommandHandler = Callable[[BaseModel], Awaitable[dict | None]]
_command_handlers: dict[str, list[_CommandHandler]] = {}


def on_command(type_: str) -> Callable[[_CommandHandler], _CommandHandler]:
    def decorator(fn: _CommandHandler) -> _CommandHandler:
        _command_handlers.setdefault(type_, []).append(fn)
        return fn

    return decorator


async def dispatch_command(raw: dict) -> dict:
    """Validate a front command and run its handlers in registration order."""
    cmd = parse_command(raw)  # ValidationError -> 422 in the route
    if config.MODE == "rejeu" and cmd.type != "demo.reset":
        # Deterministic replay: commands are accepted and logged, with no effect.
        logger.info("rejeu: ignoring command %s %s", cmd.type, cmd.data)
        return {"ok": True, "type": cmd.type, "handled": 0, "results": []}
    handlers = _command_handlers.get(cmd.type, [])
    results = [await handler(cmd.data) for handler in handlers]
    return {"ok": True, "type": cmd.type, "handled": len(results), "results": results}


# ------------------------------------------------------------------ changes

_ChangeHandler = Callable[[Any, Any], Awaitable[None]]
_change_handlers: dict[str, list[_ChangeHandler]] = {}


def on_change(key: str) -> Callable[[_ChangeHandler], _ChangeHandler]:
    def decorator(fn: _ChangeHandler) -> _ChangeHandler:
        _change_handlers.setdefault(key, []).append(fn)
        return fn

    return decorator


async def fire_change(key: str, new: Any, old: Any) -> None:
    """Called by the observers when a watched decor value changed."""
    for handler in _change_handlers.get(key, []):
        try:
            await handler(new, old)
        except Exception:
            logger.exception("on_change %s handler failed", key)


# ------------------------------------------------------------------ reset

_ResetHandler = Callable[[], Awaitable[None]]
_reset_handlers: list[_ResetHandler] = []


def on_reset(handler: _ResetHandler) -> _ResetHandler:
    """@bus.on_reset — async handler with no args, run on demo.reset."""
    _reset_handlers.append(handler)
    return handler


async def reset_state() -> None:
    """Clear Senna's own state, then let modules clean up via on_reset."""
    global _state, _current_incident, _clock_override
    _state = State()
    _chronology.clear()
    _current_incident = None
    _clock_override = None
    for handler in _reset_handlers:
        try:
            await handler()
        except Exception:
            logger.exception("on_reset handler failed")


# ------------------------------------------------------------------ decors

_decor_states: dict[str, dict | None] = {name: None for name in DECOR_NAMES}
_decor_status: dict[str, dict] = {
    name: {"ok": False, "last_ok_ts": None, "error": None} for name in DECOR_NAMES
}

# Public/API key for the main courante decor is "main_courante" (internal: "mc").
_STATUS_KEYS = {"saeiv": "saeiv", "siv": "siv", "mc": "main_courante"}


def decor_state(name: DecorName) -> dict | None:
    """Last raw GET /api/state JSON seen for a decor (None until first poll)."""
    return _decor_states.get(name)


def set_decor_state(name: str, state: dict | None) -> None:
    _decor_states[name] = state


def decor_status() -> dict:
    """Decor health for GET /api/decors: keys saeiv / siv / main_courante."""
    return {
        _STATUS_KEYS[name]: dict(entry) for name, entry in _decor_status.items()
    }


def _decors_status_payload() -> dict:
    """decors.status event data shape: {ok, last_ok_ts} per decor."""
    return {
        key: {"ok": entry["ok"], "last_ok_ts": entry["last_ok_ts"]}
        for key, entry in decor_status().items()
    }


def decors_status_message() -> dict | None:
    """Envelope for the decors.status WS event, or None while the contract
    does not define it yet (auto-enables once contrat.types.EVENTS has it)."""
    if "decors.status" not in EVENTS:
        return None
    envelope = {
        "type": "decors.status",
        "ts": now_ts(),
        "data": _decors_status_payload(),
    }
    try:
        return EventAdapter.validate_python(envelope).model_dump(mode="json")
    except Exception:
        logger.exception("decors.status envelope rejected by the contract")
        return None


async def emit_decors_status() -> None:
    message = decors_status_message()
    if message is not None:
        await _broadcast(message)


async def report_decor_status(name: str, *, ok: bool, error: str | None = None) -> None:
    """Record a decor poll result; fires "decors.status" on ok/error transitions."""
    prev = _decor_status.get(name, {"ok": False, "last_ok_ts": None, "error": None})
    old_full = decor_status()
    last_ok_ts = now_ts() if ok else prev.get("last_ok_ts")
    entry = {"ok": ok, "last_ok_ts": last_ok_ts, "error": error}
    _decor_status[name] = entry
    if (prev.get("ok"), prev.get("error")) != (entry["ok"], entry["error"]):
        await fire_change("decors.status", decor_status(), old_full)
        await emit_decors_status()
