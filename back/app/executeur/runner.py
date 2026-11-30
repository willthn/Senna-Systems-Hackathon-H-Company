"""W3 H executor — handlers for action.approve / reject / stop / confirm_click.

Flow of one action (contrat/events.md "Action status flow"):

  proposed --approve--> approved --(décor free + slot free)--> running --> [awaiting_confirmation --> running]*
        --> verify in the décor state --> done (verified true)
                     \\--> retry once --> fallback (décor API, if any) --> done | failed
  action.stop / refused (or timed out) confirmation --> stopped ; action.reject --> rejected
  stopped | failed --approve--> relaunched as a fresh run (steps/live_url/verified reset by
        re-publishing the action as proposed, retry instruction + cleanup note from attempt 1)

Concurrency (H Free plan = 3 concurrent sessions): one session per décor at a time (a lock per
target) and at most `H_MAX_PARALLEL` (default 3) sessions overall. An approved action that has to
wait stays `approved` (contract: `running` means a session is really live), still answers
`action.stop` (-> `stopped`) and is dropped silently by `demo.reset`. Lock order is always
target lock then global slot, both held until the action ends (retries and fallback included).

`verified` always comes from `verify.py` (the décor state), never from the agent's answer.
Targets owned here: saeiv, siv, main_courante. Target "call" belongs to W4.

Every failed attempt leaves one short `action.step` saying why ("Agent could not start: H
refused the request (403). Check the H API key.", "Agent gave up after 7 steps.", "Agent ran
out of its time budget (90 s).", "Agent reported done, but the SAEIV shows no change."), so
the card never ends `failed` with an empty step list.
"""

import asyncio
import logging

from .. import bus
from . import fallback, verify
from .client import (
    ConcurrencyLimitError,
    HClient,
    RunResult,
    RunSpec,
    explain_client_error,
    split_start_url,
)
from .settings import EXECUTOR_TARGETS, settings
from .thoughts import clean_thought

logger = logging.getLogger(__name__)

RETRY_NOTE = (
    "\n\nNote: a previous attempt did not fully succeed and may have left something behind. "
    "Look at the current screen and at the software's own list first. "
    "If it already holds exactly what this task asks for, do not repeat it: just answer. "
    "If it holds a wrong or partial result of the earlier attempt (for example an active message "
    "with the wrong supports, or an event with missing information), correct it, or remove it "
    "with the software's own button before redoing the task (in the SIV: select that message's "
    "row in the table and click 'Supprimer'). "
    "Only touch the one item the earlier attempt created, the most recent one at the top of the "
    "list; never touch any other row. Never create a duplicate."
)

# Statuses action.approve accepts: a proposed action starts, a stopped or failed one is
# relaunched (otherwise the incident can never be closed). rejected and done stay final.
RELAUNCHABLE = ("stopped", "failed")

DECOR_LABEL = {"saeiv": "the SAEIV", "siv": "the SIV", "main_courante": "the main courante"}

_tasks: dict[str, asyncio.Task] = {}
_starting: set[str] = set()  # action.approve in progress (guards a double click)
_snapshots: dict[str, dict | None] = {}  # décor state before the action's first run
_last_attempt: dict[str, int] = {}  # attempts made so far, continuous across relaunches
_pending: dict[str, asyncio.Future] = {}  # action_id -> awaiting action.confirm_click
# action_id -> the action.confirmation_requested envelope as published (original ts), while it
# is pending: a cockpit that connects meanwhile gets it again right after state.full.
_pending_events: dict[str, dict] = {}
# action_id -> {"run": n, "frames": [{index, png, ts, next_action}]}: the last MAX_FRAMES screenshots of
# what the H agent sees, with what it did on each. Kept after the action ends (final state visible);
# a relaunch starts a new run (run + 1, fresh list) at its first screenshot; demo.reset clears all.
frames: dict[str, dict] = {}
MAX_FRAMES = 12
MAX_FRAME_BYTES = 1_500_000
_sem: asyncio.Semaphore | None = None
_target_locks: dict[str, asyncio.Lock] = {}  # one H session per décor at a time
_client_override: HClient | None = None


# ------------------------------------------------------------------ client + helpers


def set_client(client: HClient | None) -> None:
    """Inject the H client (tests). None = pick from H_MODE."""
    global _client_override
    _client_override = client


def get_client() -> HClient:
    if _client_override is not None:
        return _client_override
    if settings.h_mode == "fake":
        from .fake_client import FakeHClient

        return FakeHClient()
    from .hai_client import RealHClient

    return RealHClient()


def _slots() -> asyncio.Semaphore:
    global _sem
    if _sem is None:
        _sem = asyncio.Semaphore(max(1, settings.max_parallel))
    return _sem


def _target_lock(target: str) -> asyncio.Lock:
    lock = _target_locks.get(target)
    if lock is None:
        lock = _target_locks[target] = asyncio.Lock()
    return lock


def _find(action_id: str):
    return next((a for a in bus.get_state().actions if a.id == action_id), None)


def frames_of(action_id: str) -> dict | None:
    """{"run", "frames"} of an action, None when it has no frame."""
    entry = frames.get(action_id)
    return entry if entry and entry["frames"] else None


def latest_screenshot(action_id: str) -> bytes | None:
    """PNG bytes of the latest frame of an action, None when it has none."""
    entry = frames_of(action_id)
    return entry["frames"][-1]["png"] if entry else None


def frame_png(action_id: str, index: int, run: int | None = None) -> bytes | None:
    """PNG bytes of one frame; None when it is gone (or `run` is not the current run)."""
    entry = frames_of(action_id)
    if entry is None or (run is not None and run != entry["run"]):
        return None
    return next((f["png"] for f in entry["frames"] if f["index"] == index), None)


def pending_confirmations() -> list[dict]:
    """The action.confirmation_requested envelopes still awaiting action.confirm_click, in the
    order they were asked, exactly as first published (same summary, fields and ts). Not part of
    state.full: the WebSocket handler re-sends them to every client that connects."""
    return [dict(env) for env in _pending_events.values()]


# ------------------------------------------------------------------ one action


class ActionRun:
    """Per-action context; also the `RunHooks` handed to the H client."""

    def __init__(self, action_id: str, target: str, *, relaunch: bool = False):
        self.action_id = action_id
        self.target = target
        self.relaunch = relaunch
        self.n = 0  # step counter, continuous across retries
        self.live_url: str | None = None
        self.mode = "agent"
        self.refused = False
        self.silent = False  # set on demo.reset: publish nothing any more
        self.frame_run: int | None = None  # this run's number in `frames`, set at its first screenshot
        # action.thought: indexes stay continuous across the retries of one run (a session counts from 0)
        self._thought_offset = 0
        self._thought_next = 0
        self._thought_seen: set[str] = set()

    async def updated(self, status: str, *, verified: bool | None = None) -> None:
        if self.silent:
            return
        await bus.publish(
            "action.updated",
            {
                "action_id": self.action_id,
                "status": status,
                "mode": self.mode,
                "live_url": self.live_url,
                "verified": verified,
            },
        )

    # ---- RunHooks

    async def on_live_url(self, url: str) -> None:
        self.live_url = url
        await self.updated("running")

    async def on_step(self, label: str) -> None:
        self.n += 1
        if self.silent:
            return
        await bus.publish(
            "action.step", {"action_id": self.action_id, "n": self.n, "label": label}
        )

    def begin_attempt(self) -> None:
        """A new H session starts: its policy steps continue after the ones already shown."""
        self._thought_offset = self._thought_next

    async def on_thought(self, index: int, kind: str, text: str) -> None:
        """One thing the agent thought or said. Empty and exact duplicates (of this run) are dropped."""
        text = clean_thought(text)
        if self.silent or not text or text in self._thought_seen:
            return
        self._thought_seen.add(text)
        index = self._thought_offset + max(0, int(index))
        self._thought_next = max(self._thought_next, index + 1)
        await bus.publish(
            "action.thought",
            {"action_id": self.action_id, "index": index, "kind": kind, "text": text},
        )

    async def on_screenshot(self, png: bytes) -> None:
        if self.silent or not png:
            return
        if len(png) > MAX_FRAME_BYTES:
            logger.debug("%s: screenshot of %d bytes dropped (too large)", self.action_id, len(png))
            return
        if self.frame_run is None:  # first frame of this run: a relaunch replaces the old list
            previous = frames.get(self.action_id)
            self.frame_run = (previous["run"] if previous else 0) + 1
            frames[self.action_id] = {"run": self.frame_run, "frames": [], "next": 0}
        entry = frames[self.action_id]
        entry["frames"].append(
            {"index": entry["next"], "png": png, "ts": bus.now_ts(), "next_action": None}
        )
        entry["next"] += 1
        del entry["frames"][:-MAX_FRAMES]

    async def on_agent_action(self, action: dict) -> None:
        """What the agent did on the last frame (set once; later decisions without a new screenshot
        are ignored, so a missed screenshot never shifts the actions onto the wrong frame)."""
        entry = frames.get(self.action_id)
        if self.silent or self.frame_run is None or entry is None or entry["run"] != self.frame_run:
            return
        if entry["frames"] and entry["frames"][-1]["next_action"] is None:
            entry["frames"][-1]["next_action"] = dict(action)

    async def request_confirmation(self, summary: str, fields: dict[str, str]) -> bool:
        if self.target in settings.auto_confirm_targets:
            # low-risk target (AUTO_CONFIRM_TARGETS): no card, no awaiting_confirmation, no wait.
            # The status stays `running`; verification and the final status flow are untouched.
            await self.on_step("Senna checked the form and sent it")
            return True
        await self.on_step("Request confirmation")
        fut: asyncio.Future = asyncio.get_running_loop().create_future()
        _pending[self.action_id] = fut
        try:
            await self.updated("awaiting_confirmation")
            if not self.silent:
                _pending_events[self.action_id] = await bus.publish(
                    "action.confirmation_requested",
                    {"action_id": self.action_id, "summary": summary, "fields": fields},
                )
            timed_out = False
            try:
                approved = await asyncio.wait_for(fut, settings.confirm_timeout_s)
            except TimeoutError:
                logger.warning("%s: no confirm_click in %ss, treated as refused",
                               self.action_id, settings.confirm_timeout_s)
                approved, timed_out = False, True
        finally:
            if _pending.get(self.action_id) is fut:
                del _pending[self.action_id]
                _pending_events.pop(self.action_id, None)
        if approved:
            await self.updated("running")
            return True
        self.refused = True
        # say why the action ends "stopped": the regulator did not necessarily stop it
        if timed_out:
            await self.on_step(
                f"No answer in {_duration(settings.confirm_timeout_s)}: "
                "final click refused, agent stopped."
            )
        else:
            await self.on_step("Final click refused by the regulator.")
        return False


def _duration(seconds: float) -> str:
    """60 -> '1 min', 90 -> '90 s', 0.5 -> '0.5 s'."""
    if seconds >= 60 and seconds % 60 == 0:
        return f"{int(seconds // 60)} min"
    return f"{seconds:g} s"


async def _attempt(run: ActionRun, spec: RunSpec) -> RunResult:
    """One H session, under our own watchdog (max_time_s + grace). If H refuses to create it
    because the plan's concurrency limit is reached, wait and try again a few times: nothing ran,
    so that does not count as a failed attempt (only running out of tries does)."""
    tries = max(1, settings.concurrency_tries)
    for n in range(1, tries + 1):
        try:
            async with asyncio.timeout(spec.max_time_s + settings.watchdog_grace_s):
                return await get_client().run(spec, run)
        except TimeoutError:
            await run.on_step(f"Agent ran out of its time budget ({_duration(spec.max_time_s)}).")
            return RunResult("timed_out", error="watchdog", extra={"explained": True})
        except asyncio.CancelledError:
            raise
        except ConcurrencyLimitError as exc:
            logger.warning("%s: H concurrency limit, session try %d/%d (%s)",
                           run.action_id, n, tries, exc)
            if n == tries:
                await run.on_step(
                    "Agent could not start: H is already running its maximum number of sessions."
                )
                return RunResult("failed", error=f"H concurrency limit: {exc}", extra={"explained": True})
            await asyncio.sleep(settings.concurrency_wait_s)
        except Exception as exc:  # noqa: BLE001 - any client failure is just a failed attempt
            logger.exception("%s: H client error", run.action_id)
            await run.on_step(explain_client_error(exc))
            return RunResult("failed", error=repr(exc), extra={"explained": True})
    return RunResult("failed", error="H concurrency limit")  # unreachable


def _explain_result(run: ActionRun, result: RunResult, steps: int, max_time_s: float) -> str | None:
    """Why the attempt did not pass verification, for the card; None when `_attempt` said it."""
    if result.extra.get("explained"):
        return None
    decor = DECOR_LABEL.get(run.target, "the software")
    if result.status == "timed_out":
        return f"Agent ran out of its time budget ({_duration(max_time_s)})."
    if result.status == "completed":
        return f"Agent reported done, but {decor} shows no change."
    if result.status == "interrupted":
        return "Agent session was interrupted."
    if steps == 0:
        return "Agent gave up before its first step."
    return f"Agent gave up after {steps} step{'s' if steps != 1 else ''}."


def _attempt_instruction(action, fields: dict[str, str], attempt: int) -> str:
    """Attempt 1: the action's own instruction (for the SAEIV it already opens the pre-filled
    address). Later attempts: the action's retry variant when it has one (pre-filled address,
    after a check for what the earlier attempt left; still computer use), plus the cleanup note."""
    if attempt == 1:
        return action.instruction
    base = action.instruction
    try:
        from ..cerveau import plan  # lazy: the brain owns the instruction templates

        base = plan.render_retry_instruction(action.id, fields) or base
    except Exception:  # noqa: BLE001 - a retry variant is a nicety, never fatal
        logger.exception("%s: no retry variant, reusing the first instruction", action.id)
    return base + RETRY_NOTE


async def _execute(run: ActionRun) -> None:
    action = _find(run.action_id)
    if action is None:
        return
    fields = dict(action.fields)
    budget = settings.budget(run.target)
    first = _last_attempt.get(run.action_id, 0) + 1 if run.relaunch else 1

    # Waiting here, the action stays "approved". Target lock first, then the global slot: a
    # waiter never holds a slot another décor could use. Both are released on any exit
    # (done, failed, stopped, crash, demo.reset) by the `async with`.
    async with _target_lock(run.target), _slots():
        # Snapshot only once we own the décor: another action on it may have just changed it.
        # Kept across retries and relaunches (see RETRY_NOTE): what an earlier run left behind
        # (and what the agent may now leave untouched) still counts as this action's effect.
        if run.relaunch and run.action_id in _snapshots:
            before = _snapshots[run.action_id]
        else:
            before = _snapshots[run.action_id] = verify.snapshot(run.target)
        for attempt in range(first, first + 1 + max(0, settings.retries)):
            _last_attempt[run.action_id] = attempt
            if attempt > first:
                run.live_url = None
            await run.updated("running")
            run.begin_attempt()
            instruction = _attempt_instruction(action, fields, attempt)
            start_url = None
            if settings.h_profile == "fast":
                # the inline agent's browser opens on the first address; the catalogue agent (flash)
                # cannot be told where to start, so its instruction keeps the "Go to …" sentence
                start_url, instruction = split_start_url(instruction)
            spec = RunSpec(
                action_id=run.action_id,
                target=run.target,
                instruction=instruction,
                fields=fields,
                agent=settings.agent_for(run.target, start_url),
                max_steps=budget.max_steps,
                max_time_s=budget.max_time_s,
                attempt=attempt,
                start_url=start_url,
            )
            steps_before = run.n
            result = await _attempt(run, spec)
            if run.refused:
                await run.updated("stopped")
                return
            verdict = await verify.verify_action(run.target, before, fields)
            logger.info("%s attempt %d: agent=%s verify=%s (%s)", run.action_id, attempt,
                        result.status, verdict.ok, verdict.reason)
            if verdict.ok:
                await run.updated("done", verified=True)
                return
            # say why, on the card, before the retry / fallback / failure
            why = _explain_result(run, result, run.n - steps_before, budget.max_time_s)
            if why:
                await run.on_step(why)

        # agent failed twice: try the décor's own API, if one is known
        decor = DECOR_LABEL.get(run.target, "the software")
        route = fallback.get_fallback(run.target, fields)
        if route is not None:
            run.mode, run.live_url = "fallback", None
            await run.on_step(f"Agent failed twice: Senna applies the change through {decor}'s own API.")
            await run.updated("running")
            try:
                await route()
            except Exception:  # noqa: BLE001
                logger.exception("%s: fallback failed", run.action_id)
            verdict = await verify.verify_action(run.target, before, fields)
            logger.info("%s fallback: verify=%s (%s)", run.action_id, verdict.ok, verdict.reason)
            if verdict.ok:
                await run.updated("done", verified=True)
                return
        await run.on_step(f"Action failed: nothing verified in {decor}.")
        await run.updated("failed", verified=False)


async def _supervise(run: ActionRun) -> None:
    try:
        await _execute(run)
    except asyncio.CancelledError:
        # action.stop (or demo.reset, then silent): end cleanly as "stopped"
        await run.updated("stopped")
    except Exception:  # noqa: BLE001 - never leave an action hanging in "running"
        logger.exception("%s: executor crashed", run.action_id)
        await run.updated("failed", verified=False)


# ------------------------------------------------------------------ commands


@bus.on_command("action.approve")
async def _on_approve(data) -> dict:
    """Start a proposed action, or relaunch a stopped / failed one as a fresh run."""
    action = _find(data.action_id)
    if action is None:
        return {"ignored": "unknown action"}
    if action.target not in EXECUTOR_TARGETS:
        return {"ignored": f"target {action.target} is not run by the executor"}
    if action.status != "proposed" and action.status not in RELAUNCHABLE:
        return {"ignored": f"action is {action.status}"}
    task = _tasks.get(action.id)
    if action.id in _starting or (task is not None and not task.done()):
        return {"ignored": "a session is already running"}
    relaunch = action.status in RELAUNCHABLE
    _starting.add(action.id)
    try:
        if relaunch:
            # back to a clean card (contract: action.proposed replaces the action, as after
            # action.edit): no old steps, no old agent link, not verified yet
            fresh = action.model_copy(
                update={"status": "proposed", "mode": "agent", "live_url": None,
                        "steps": [], "thoughts": [], "verified": None}
            )
            await bus.publish("action.proposed", fresh)
        run = ActionRun(action.id, action.target, relaunch=relaunch)
        await run.updated("approved")
        task = asyncio.create_task(_supervise(run), name=f"h-exec-{action.id}")
        task.run = run  # type: ignore[attr-defined]
        _tasks[action.id] = task
        task.add_done_callback(
            lambda t, aid=action.id: _tasks.pop(aid, None) if _tasks.get(aid) is t else None
        )
    finally:
        _starting.discard(action.id)
    return {"relaunched" if relaunch else "started": action.id}


@bus.on_command("action.reject")
async def _on_reject(data) -> dict:
    action = _find(data.action_id)
    if action is None or action.target not in EXECUTOR_TARGETS:
        return {"ignored": "not an executor action"}
    if action.status != "proposed":
        return {"ignored": f"action is {action.status}"}
    await ActionRun(action.id, action.target).updated("rejected")
    return {"rejected": action.id}


@bus.on_command("action.stop")
async def _on_stop(data) -> dict:
    task = _tasks.get(data.action_id)
    if task is None or task.done():
        return {"ignored": "no running session"}
    task.cancel()  # _supervise publishes "stopped"
    return {"stopping": data.action_id}


@bus.on_command("action.confirm_click")
async def _on_confirm_click(data) -> dict:
    fut = _pending.get(data.action_id)
    if fut is None or fut.done():
        return {"ignored": "no confirmation pending"}
    fut.set_result(bool(data.approved))
    return {"approved": bool(data.approved)}


@bus.on_reset
async def _on_reset() -> None:
    global _sem
    for task in list(_tasks.values()):
        run = getattr(task, "run", None)
        if run is not None:
            run.silent = True
        task.cancel()
    _tasks.clear()
    _pending.clear()
    _pending_events.clear()
    _starting.clear()
    _snapshots.clear()
    _last_attempt.clear()
    frames.clear()
    _sem = None
    _target_locks.clear()
