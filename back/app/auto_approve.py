"""Auto-approve: one validation per tool, at the agent's final click, nothing before.

Once the procedure is confirmed the five proposed actions start by themselves: on `action.proposed`
(an action still `proposed`), Senna sends the very same internal command as the cockpit's Accept
button, `action.approve`, through the bus (`bus.dispatch_command`, no HTTP). The regulator then only
validates what each agent actually filled, at its final click (`action.confirmation_requested`, 60 s
timeout, for every tool), and can still Stop an agent or Retry a stopped / failed one.

Rules
  * `AUTO_APPROVE` (env, default `on`; `off` / `0` / `false` / `no` for tests and manual runs, where
    the cockpit's Accept button is back). Never in MODE=rejeu (commands are ignored there).
  * Once per action id: an id already seen is never approved again. That covers the relaunch of a
    `stopped` / `failed` action (the executor re-proposes it as a fresh card, only the regulator's
    Retry restarts it) and an `action.edit` republish. `demo.reset` forgets the ids.
  * Executor targets (saeiv, siv, main_courante) start at once: the per-décor lock and the cap of
    H sessions (H_MAX_PARALLEL, 3) keep them in order, an action that waits stays `approved`.
  * Target `call` (the supervisor call 'call_mercier') waits until no call is ringing or active (the
    1022 call may still be playing when the proposal comes), `AUTO_APPROVE_CALL_SETTLE_S` seconds
    (default 1) of quiet, then starts. The regulator can still press Accept on it meanwhile.
  * The cancel-pass-order action (act_cancel_pass_1015, proposed once the block is cleared) is
    auto-approved like the others; its final click is still validated by the regulator.
"""

import asyncio
import logging
import os

from . import bus, config

logger = logging.getLogger(__name__)

# Targets an `action.approve` means something for: the H executor's and the supervisor call.
APPROVABLE_TARGETS = ("saeiv", "siv", "main_courante", "call")
CALL_TARGET = "call"
DEFAULT_CALL_SETTLE_S = 1.0
POLL_S = 0.25  # how often a waiting call action looks at the calls (module level: tests shorten it)

_handled: set[str] = set()  # action ids seen on a first proposal: never auto-approved twice
_waiters: dict[str, asyncio.Task] = {}  # call actions waiting for a quiet line


def enabled() -> bool:
    if config.MODE == "rejeu":
        return False
    return os.environ.get("AUTO_APPROVE", "on").strip().lower() not in ("off", "0", "false", "no")


def call_settle_s() -> float:
    try:
        return max(0.0, float(os.environ.get("AUTO_APPROVE_CALL_SETTLE_S", DEFAULT_CALL_SETTLE_S)))
    except ValueError:
        return DEFAULT_CALL_SETTLE_S


def _action(action_id: str):
    return next((a for a in bus.get_state().actions if a.id == action_id), None)


def _line_busy() -> bool:
    return any(c.status in ("ringing", "active") for c in bus.get_state().calls)


async def _approve(action_id: str) -> None:
    """The same path as the cockpit's Accept button."""
    try:
        result = await bus.dispatch_command({"type": "action.approve", "data": {"action_id": action_id}})
        logger.info("auto-approved %s: %s", action_id, result.get("results"))
    except Exception:  # noqa: BLE001 - a failed auto-approval must never break the proposal
        logger.exception("auto-approve of %s failed", action_id)


async def _approve_when_line_quiet(action_id: str) -> None:
    """Wait for no ringing / active call (for `call_settle_s`), then approve if still proposed."""
    try:
        quiet_since: float | None = None
        loop = asyncio.get_running_loop()
        while True:
            action = _action(action_id)
            if action is None or action.status != "proposed":
                return  # reset, or the regulator already accepted / rejected it by hand
            if _line_busy():
                quiet_since = None
            else:
                quiet_since = quiet_since if quiet_since is not None else loop.time()
                if loop.time() - quiet_since >= call_settle_s():
                    break
            await asyncio.sleep(POLL_S)
        await _approve(action_id)
    finally:
        if _waiters.get(action_id) is asyncio.current_task():
            del _waiters[action_id]


@bus.on_event("action.proposed")
async def _on_proposed(envelope: dict) -> None:
    if not enabled():
        return
    action_id = envelope["data"]["id"]
    if action_id in _handled:
        return  # a relaunch (Retry) or an edit: only the regulator restarts it
    action = _action(action_id)
    if action is None or action.status != "proposed" or action.target not in APPROVABLE_TARGETS:
        return
    _handled.add(action_id)
    if action.target == CALL_TARGET:
        _waiters[action_id] = asyncio.create_task(
            _approve_when_line_quiet(action_id), name=f"auto-approve-{action_id}"
        )
        return
    await _approve(action_id)


@bus.on_reset
async def _on_reset() -> None:
    for task in list(_waiters.values()):
        task.cancel()
    _waiters.clear()
    _handled.clear()
