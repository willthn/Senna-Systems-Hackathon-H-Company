"""Executor concurrency: global cap (H Free plan = 3 sessions), one session per décor, waiting
actions, slot release, and H's concurrency refusal. Fake client + fake décor states, no network."""

import asyncio
import sys
import types

import pytest

from app import bus
from app.executeur import runner
from app.executeur.client import (
    ConcurrencyLimitError,
    RunResult,
    classify_concurrency_refusal,
)
from app.executeur.fake_client import FakeHClient
from app.executeur.hai_client import RealHClient
from app.executeur.settings import Settings
from conftest import demo_actions

ALL = demo_actions()
SAEIV_HOLD, SAEIV_TERMINUS = "act_hold_1003", "act_partial_terminus_t2"
SIV, MC = "act_passenger_message", "act_main_courante_event"
FOUR = [SAEIV_HOLD, SAEIV_TERMINUS, SIV, MC]


async def propose(aid: str) -> None:
    await bus.publish("action.proposed", ALL[aid])


async def approve(aid: str) -> dict:
    return await bus.dispatch_command({"type": "action.approve", "data": {"action_id": aid}})


async def cmd(type_: str, **data) -> dict:
    return await bus.dispatch_command({"type": type_, "data": data})


def status_of(aid: str) -> str:
    return next(a for a in bus.get_state().actions if a.id == aid).status


async def wait_status(aid: str, *wanted: str, timeout: float = 3.0) -> str:
    loop = asyncio.get_running_loop()
    end = loop.time() + timeout
    while loop.time() < end:
        if status_of(aid) in wanted:
            return status_of(aid)
        await asyncio.sleep(0.005)
    raise AssertionError(f"{aid} is {status_of(aid)}, wanted {wanted}")


def auto_confirm() -> None:
    @bus.on_event("action.confirmation_requested")
    async def _confirm(envelope):
        await cmd("action.confirm_click", action_id=envelope["data"]["action_id"], approved=True)


class Tracking(FakeHClient):
    """FakeHClient that records who runs when, optionally held open by a per-action gate."""

    def __init__(self, effect, hold_s: float = 0.05):
        super().__init__(effect, step_delay_s=0)
        self.hold_s = hold_s
        self.gates: dict[str, asyncio.Event] = {}
        self.active: list[str] = []
        self.peak = 0
        self.intervals: list[tuple[str, str, float, float]] = []  # target, action, start, end
        self.calls: list[str] = []

    async def run(self, spec, hooks):
        loop = asyncio.get_running_loop()
        self.calls.append(spec.action_id)
        self.active.append(spec.action_id)
        self.peak = max(self.peak, len(self.active))
        start = loop.time()
        try:
            gate = self.gates.get(spec.action_id)
            if gate is not None:
                await gate.wait()
            else:
                await asyncio.sleep(self.hold_s)
            return await super().run(spec, hooks)
        finally:
            self.active.remove(spec.action_id)
            self.intervals.append((spec.target, spec.action_id, start, loop.time()))


def overlap(a, b) -> bool:
    return a[2] < b[3] and b[2] < a[3]


@pytest.fixture
def tracking(world):
    client = Tracking(world.effect)
    runner.set_client(client)
    return client


# ------------------------------------------------------------------ default cap


def test_default_cap_is_three_and_still_overridable(monkeypatch):
    monkeypatch.delenv("H_MAX_PARALLEL", raising=False)
    assert Settings().max_parallel == 3
    monkeypatch.setenv("H_MAX_PARALLEL", "2")
    assert Settings().max_parallel == 2


# ------------------------------------------------------------------ cap + one per décor


async def test_four_approved_actions_never_run_more_than_three_sessions(world, fast_settings, tracking):
    fast_settings.max_parallel = 3
    auto_confirm()
    for aid in FOUR:
        await propose(aid)
    for aid in FOUR:
        await approve(aid)
    for aid in FOUR:
        await wait_status(aid, "done")
    assert tracking.peak == 3  # 4 actions, but the two SAEIV ones take turns
    assert all(a.verified is True for a in bus.get_state().actions if a.id in FOUR)


async def test_the_two_saeiv_actions_never_overlap_but_siv_and_mc_overlap_with_them(
    world, fast_settings, tracking
):
    auto_confirm()
    for aid in FOUR:
        await propose(aid)
    for aid in FOUR:
        await approve(aid)
    for aid in FOUR:
        await wait_status(aid, "done")
    by_action = {i[1]: i for i in tracking.intervals}
    hold, terminus = by_action[SAEIV_HOLD], by_action[SAEIV_TERMINUS]
    siv, mc = by_action[SIV], by_action[MC]
    assert not overlap(hold, terminus)
    assert hold[3] <= terminus[2]  # approved first -> runs first (FIFO)
    assert overlap(siv, hold) and overlap(mc, hold) and overlap(siv, mc)


async def test_global_cap_still_applies_across_décors(world, fast_settings, tracking):
    fast_settings.max_parallel = 2
    auto_confirm()
    ids = [SAEIV_HOLD, SIV, MC]  # three different décors, cap 2
    for aid in ids:
        await propose(aid)
        await approve(aid)
    for aid in ids:
        await wait_status(aid, "done")
    assert tracking.peak == 2


async def test_a_waiting_action_stays_approved_until_its_session_really_starts(world, tracking):
    auto_confirm()
    tracking.gates[SAEIV_HOLD] = asyncio.Event()
    for aid in (SAEIV_HOLD, SAEIV_TERMINUS):
        await propose(aid)
        await approve(aid)
    await wait_status(SAEIV_HOLD, "running")
    await asyncio.sleep(0.1)
    assert status_of(SAEIV_TERMINUS) == "approved"
    assert world.statuses(SAEIV_TERMINUS) == ["approved"]  # no `running` published while waiting
    assert tracking.calls == [SAEIV_HOLD]
    tracking.gates[SAEIV_HOLD].set()
    await wait_status(SAEIV_HOLD, "done")
    await wait_status(SAEIV_TERMINUS, "done")
    assert world.statuses(SAEIV_TERMINUS)[:2] == ["approved", "running"]


# ------------------------------------------------------------------ stop / reset while waiting


async def test_stop_while_waiting_ends_stopped_without_ever_starting(world, tracking):
    auto_confirm()
    tracking.gates[SAEIV_HOLD] = asyncio.Event()
    for aid in (SAEIV_HOLD, SAEIV_TERMINUS):
        await propose(aid)
        await approve(aid)
    await wait_status(SAEIV_HOLD, "running")
    await asyncio.sleep(0.02)
    out = await cmd("action.stop", action_id=SAEIV_TERMINUS)
    assert {"stopping": SAEIV_TERMINUS} in out["results"]
    await wait_status(SAEIV_TERMINUS, "stopped")
    assert world.statuses(SAEIV_TERMINUS) == ["approved", "stopped"]
    assert SAEIV_TERMINUS not in tracking.calls
    # the running action is untouched and the décor is released cleanly
    tracking.gates[SAEIV_HOLD].set()
    await wait_status(SAEIV_HOLD, "done")
    assert not runner._target_lock("saeiv").locked()


async def test_reject_is_not_applicable_once_approved(world, tracking):
    tracking.gates[SAEIV_HOLD] = asyncio.Event()
    for aid in (SAEIV_HOLD, SAEIV_TERMINUS):
        await propose(aid)
        await approve(aid)
    out = await cmd("action.reject", action_id=SAEIV_TERMINUS)
    assert "ignored" in [r for r in out["results"] if r is not None][0]
    assert status_of(SAEIV_TERMINUS) == "approved"
    tracking.gates[SAEIV_HOLD].set()


async def test_demo_reset_cancels_waiters_silently_and_frees_the_décor(world, tracking):
    tracking.gates[SAEIV_HOLD] = asyncio.Event()
    for aid in (SAEIV_HOLD, SAEIV_TERMINUS):
        await propose(aid)
        await approve(aid)
    await wait_status(SAEIV_HOLD, "running")
    world.events.clear()
    await bus.reset_state()
    await asyncio.sleep(0.2)
    assert runner._tasks == {} and runner._target_locks == {}
    assert not [e for e in world.events if e["type"].startswith("action.")]
    assert tracking.calls == [SAEIV_HOLD]  # the waiter never started
    # a fresh action on the same décor is not blocked by the cancelled ones
    auto_confirm()
    tracking.gates.clear()
    await propose(SAEIV_TERMINUS)
    await approve(SAEIV_TERMINUS)
    await wait_status(SAEIV_TERMINUS, "done")


# ------------------------------------------------------------------ release


async def test_failure_releases_the_décor_and_the_slot(world, fast_settings):
    fast_settings.h_mode = "real"  # no fallback route: the first action ends failed
    fast_settings.max_parallel = 1  # a leaked slot would block everything after it
    fast_settings.retries = 1
    seen = []

    class FailsFirst(FakeHClient):
        async def run(self, spec, hooks):
            seen.append((spec.action_id, spec.attempt))
            if spec.action_id == SAEIV_HOLD:
                return RunResult("failed", error="boom")
            return await super().run(spec, hooks)

    runner.set_client(FailsFirst(world.effect, step_delay_s=0))
    auto_confirm()
    for aid in (SAEIV_HOLD, SAEIV_TERMINUS):
        await propose(aid)
        await approve(aid)
    await wait_status(SAEIV_HOLD, "failed")
    await wait_status(SAEIV_TERMINUS, "done")
    # both attempts of the failing action ran inside the same slots, before the waiter started
    assert seen[:2] == [(SAEIV_HOLD, 1), (SAEIV_HOLD, 2)]
    assert seen[2][0] == SAEIV_TERMINUS


async def test_a_crashing_client_releases_the_décor(world, fast_settings):
    fast_settings.h_mode = "real"
    fast_settings.max_parallel = 1

    class Boom(FakeHClient):
        async def run(self, spec, hooks):
            if spec.action_id == SAEIV_HOLD:
                raise RuntimeError("client crashed")
            return await super().run(spec, hooks)

    runner.set_client(Boom(world.effect, step_delay_s=0))
    auto_confirm()
    for aid in (SAEIV_HOLD, SAEIV_TERMINUS):
        await propose(aid)
        await approve(aid)
    await wait_status(SAEIV_HOLD, "failed")
    await wait_status(SAEIV_TERMINUS, "done")


async def test_stopping_the_running_action_lets_the_waiter_start(world, tracking):
    auto_confirm()
    tracking.gates[SAEIV_HOLD] = asyncio.Event()  # never opened: only a stop ends it
    for aid in (SAEIV_HOLD, SAEIV_TERMINUS):
        await propose(aid)
        await approve(aid)
    await wait_status(SAEIV_HOLD, "running")
    await cmd("action.stop", action_id=SAEIV_HOLD)
    await wait_status(SAEIV_HOLD, "stopped")
    await wait_status(SAEIV_TERMINUS, "done")


# ------------------------------------------------------------------ H concurrency refusal


class RefusesThenRuns(FakeHClient):
    def __init__(self, effect, refusals: int):
        super().__init__(effect, step_delay_s=0)
        self.refusals = refusals
        self.attempts_seen: list[int] = []

    async def run(self, spec, hooks):
        self.attempts_seen.append(spec.attempt)
        if len(self.attempts_seen) <= self.refusals:
            raise ConcurrencyLimitError("HTTP 429: too many concurrent sessions")
        return await super().run(spec, hooks)


async def test_concurrency_refusal_waits_and_retries_without_burning_the_attempt(
    world, fast_settings
):
    fast_settings.concurrency_wait_s = 0.01
    fast_settings.retries = 0  # a burnt attempt would mean `failed`, no second chance
    client = RefusesThenRuns(world.effect, refusals=2)
    runner.set_client(client)
    auto_confirm()
    await propose(SAEIV_HOLD)
    await approve(SAEIV_HOLD)
    await wait_status(SAEIV_HOLD, "done")
    assert client.attempts_seen == [1, 1, 1]  # three creation tries, still attempt 1
    assert next(a for a in bus.get_state().actions if a.id == SAEIV_HOLD).verified is True


async def test_concurrency_refusal_that_never_clears_counts_as_failed_attempts(world, fast_settings):
    fast_settings.h_mode = "real"  # no fallback
    fast_settings.concurrency_wait_s = 0.01
    fast_settings.concurrency_tries = 3
    fast_settings.retries = 1
    client = RefusesThenRuns(world.effect, refusals=10**6)
    runner.set_client(client)
    await propose(SAEIV_HOLD)
    await approve(SAEIV_HOLD)
    await wait_status(SAEIV_HOLD, "failed")
    assert client.attempts_seen == [1, 1, 1, 2, 2, 2]  # 3 tries per attempt, 2 attempts


async def test_concurrency_wait_does_not_hold_other_décors_back(world, fast_settings):
    fast_settings.concurrency_wait_s = 0.3
    client = RefusesThenRuns(world.effect, refusals=1)  # the first call (any action) is refused
    runner.set_client(client)
    auto_confirm()
    for aid in (SAEIV_HOLD, SIV):
        await propose(aid)
        await approve(aid)
    await wait_status(SIV, "done", timeout=2)
    await wait_status(SAEIV_HOLD, "done", timeout=2)


async def test_stop_during_the_concurrency_wait(world, fast_settings):
    fast_settings.concurrency_wait_s = 5
    runner.set_client(RefusesThenRuns(world.effect, refusals=10**6))
    await propose(SAEIV_HOLD)
    await approve(SAEIV_HOLD)
    await asyncio.sleep(0.05)
    await cmd("action.stop", action_id=SAEIV_HOLD)
    await wait_status(SAEIV_HOLD, "stopped")


class HttpError(Exception):
    def __init__(self, msg, status_code=None):
        super().__init__(msg)
        self.status_code = status_code


@pytest.mark.parametrize(
    "exc, expected",
    [
        (HttpError("boom", 429), "HTTP 429"),
        (types.SimpleNamespace(response=types.SimpleNamespace(status_code=429)), "HTTP 429"),
        (RuntimeError("Concurrent session limit reached"), "message contains 'concurren'"),
        (RuntimeError("Too many sessions"), "message contains 'too many'"),
        (RuntimeError("Plan limit exceeded"), "message contains 'limit'"),
        (HttpError("bad request", 400), None),
        (RuntimeError("HAI_API_KEY is not set"), None),
    ],
)
def test_classify_concurrency_refusal(exc, expected):
    if isinstance(exc, types.SimpleNamespace):  # a bare object with a response: wrap it in an exception
        err = RuntimeError("x")
        err.response = exc.response
        exc = err
    assert classify_concurrency_refusal(exc) == expected


async def test_real_client_turns_a_refused_start_session_into_concurrency_error(monkeypatch):
    class Client:
        def __init__(self, api_key=None):
            pass

        def start_session(self, **kwargs):
            raise HttpError("Too many concurrent sessions", 429)

    module = types.ModuleType("hai_agents")
    module.Client = Client
    monkeypatch.setitem(sys.modules, "hai_agents", module)
    spec = types.SimpleNamespace(
        action_id="a", agent="h/x", instruction="do", max_steps=1, max_time_s=1
    )
    with pytest.raises(ConcurrencyLimitError, match="HTTP 429"):
        await RealHClient(api_key="k").run(spec, types.SimpleNamespace(refused=False))


async def test_real_client_lets_other_start_errors_through(monkeypatch):
    class Client:
        def __init__(self, api_key=None):
            pass

        def start_session(self, **kwargs):
            raise HttpError("invalid agent", 404)

    module = types.ModuleType("hai_agents")
    module.Client = Client
    monkeypatch.setitem(sys.modules, "hai_agents", module)
    spec = types.SimpleNamespace(
        action_id="a", agent="h/x", instruction="do", max_steps=1, max_time_s=1
    )
    with pytest.raises(HttpError):
        await RealHClient(api_key="k").run(spec, types.SimpleNamespace(refused=False))
