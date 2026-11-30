"""Executor test setup: no network, fake décors states injected into the bus, tiny delays."""

import copy
import json
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
BACK = TESTS.parents[2]
ROOT = BACK.parent
for path in (ROOT, BACK):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from tests.conftest import clean_bus  # noqa: E402,F401  (same bus isolation as back/tests)

from app import bus  # noqa: E402
from app.executeur import fallback, runner  # noqa: E402
from app.executeur.fake_client import FakeHClient, apply_effect_to_state  # noqa: E402
from app.executeur.settings import DEFAULT_BUDGETS, Budget, settings  # noqa: E402
from app.executeur.verify import DECOR_OF_TARGET  # noqa: E402

SIM_FIXTURES = BACK / "app" / "sim" / "fixtures"
CAP_FIXTURES = BACK / "app" / "regles" / "tests" / "fixtures"
SCENARIO = ROOT / "contrat" / "scenario_demo.jsonl"


def load_json(path: Path) -> dict:
    return copy.deepcopy(json.loads(path.read_text(encoding="utf-8")))


def demo_actions() -> dict[str, dict]:
    """The `action.proposed` payloads of contrat/scenario_demo.jsonl, by id."""
    out = {}
    for line in SCENARIO.read_text(encoding="utf-8").splitlines():
        event = json.loads(line)
        if event["type"] == "action.proposed":
            out[event["data"]["id"]] = event["data"]
    return out


@pytest.fixture
def fast_settings():
    saved = (
        settings.h_mode, settings.fake_step_delay_s, settings.verify_poll_s,
        settings.confirm_timeout_s, settings.watchdog_grace_s, dict(settings.budgets),
        settings.max_parallel, settings.retries,
        settings.concurrency_tries, settings.concurrency_wait_s, settings.h_profile,
        settings.auto_confirm_targets,
    )
    settings.auto_confirm_targets = frozenset({"siv", "main_courante"})  # the code default
    settings.h_mode = "fake"
    settings.h_profile = "fast"
    settings.fake_step_delay_s = 0
    settings.verify_poll_s = 0.01
    settings.confirm_timeout_s = 0.5
    settings.watchdog_grace_s = 0.2
    settings.max_parallel = 3
    settings.concurrency_tries = 3
    settings.concurrency_wait_s = 0.01
    settings.retries = 1
    settings.budgets = {
        t: Budget(b.max_steps, b.max_time_s, 0.2) for t, b in DEFAULT_BUDGETS.items()
    }
    yield settings
    (settings.h_mode, settings.fake_step_delay_s, settings.verify_poll_s,
     settings.confirm_timeout_s, settings.watchdog_grace_s, settings.budgets,
     settings.max_parallel, settings.retries,
     settings.concurrency_tries, settings.concurrency_wait_s, settings.h_profile,
     settings.auto_confirm_targets) = saved


@pytest.fixture
def world(fast_settings):
    """Décor states in the bus (saeiv at cap_4: order o1 present), a FakeHClient whose
    effects mutate them in place, an event log, and helpers."""
    states = {
        "saeiv": load_json(CAP_FIXTURES / "cap_4_franchissement_1015.json"),
        "siv": load_json(SIM_FIXTURES / "siv.json"),
        "mc": load_json(SIM_FIXTURES / "mc.json"),
    }
    for name, state in states.items():
        bus.set_decor_state(name, state)

    def effect(target: str, fields: dict[str, str]) -> None:
        apply_effect_to_state(target, bus.decor_state(DECOR_OF_TARGET[target]), fields)

    events: list[dict] = []

    @bus.on_event("*")
    async def _log(envelope):
        events.append(envelope)

    old_fallback_effect = fallback.fake_effect
    fallback.fake_effect = effect
    runner.set_client(FakeHClient(effect, step_delay_s=0, fail_attempts=0))

    class World:
        pass

    w = World()
    w.states, w.events, w.effect = states, events, effect
    w.statuses = lambda aid: [
        e["data"]["status"] for e in events
        if e["type"] == "action.updated" and e["data"]["action_id"] == aid
    ]
    yield w
    runner.set_client(None)
    fallback.fake_effect = old_fallback_effect
