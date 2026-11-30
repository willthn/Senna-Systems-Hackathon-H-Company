"""Put the repo root on sys.path so `contrat.types` imports as a namespace package.

Never put contrat/ itself on sys.path: contrat/types.py would shadow the stdlib `types`.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]  # tests -> cerveau -> app -> back -> repo root
CONTRAT = ROOT / "contrat"

sys.path[:] = [p for p in sys.path if not p or Path(p).resolve() != CONTRAT]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


# ---------------------------------------------------------------- bus + fake Claude

import json  # noqa: E402
import os  # noqa: E402
from types import SimpleNamespace  # noqa: E402

os.environ.setdefault("MODE", "simule")
os.environ.setdefault("AUTO_APPROVE", "off")  # proposed actions stay proposed in these tests
os.environ.setdefault("PORT", "18999")  # nothing listens here

import pytest  # noqa: E402

from app import bus, config  # noqa: E402
from app.cerveau import brain, llm  # noqa: E402  (registers the brain's handlers)

FIXTURES = Path(__file__).parent / "fixtures"
LIVE_URLS = {
    "SAEIV_URL": "https://saeiv-production.up.railway.app",
    "SIV_URL": "https://information-voyageur-production.up.railway.app",
    "MC_URL": "https://main-courante-production.up.railway.app",
}


@pytest.fixture(autouse=True)
async def clean_bus(monkeypatch):
    """Fresh bus state per test, handler registries restored, Claude disabled by default."""
    cmd = {k: list(v) for k, v in bus._command_handlers.items()}
    change = {k: list(v) for k, v in bus._change_handlers.items()}
    event = {k: list(v) for k, v in bus._event_handlers.items()}
    reset = list(bus._reset_handlers)
    for name in bus.DECOR_NAMES:
        bus.set_decor_state(name, None)
    monkeypatch.setattr(config, "MODE", "simule")
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("HOLD_PIN", raising=False)  # default: the hold is pinned to 1003 at GOD
    for key, value in LIVE_URLS.items():  # the templates read the URLs at render time
        monkeypatch.setattr(config, key, value)
    llm.set_client(None)
    await bus.reset_state()
    yield
    await brain.wait_idle()
    bus._command_handlers.clear()
    bus._command_handlers.update(cmd)
    bus._change_handlers.clear()
    bus._change_handlers.update(change)
    bus._event_handlers.clear()
    bus._event_handlers.update(event)
    bus._reset_handlers[:] = reset
    bus._ws_clients.clear()
    llm.set_client(None)
    await bus.reset_state()


@pytest.fixture
def saeiv_state() -> dict:
    return json.loads((FIXTURES / "saeiv_panne_1022.json").read_text(encoding="utf-8"))


def tool_use(name: str, payload: dict):
    return SimpleNamespace(
        content=[SimpleNamespace(type="tool_use", name=name, input=payload)]
    )


class FakeClaude:
    """Stands in for AsyncAnthropic: `handler(kwargs)` returns a response or raises."""

    def __init__(self, handler):
        self.handler = handler
        self.calls: list[dict] = []
        self.messages = self

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        result = self.handler(kwargs)
        if hasattr(result, "__await__"):
            result = await result
        return result


@pytest.fixture
def fake_claude():
    """Install a FakeClaude; call it with the handler."""

    def install(handler) -> FakeClaude:
        client = FakeClaude(handler)
        llm.set_client(client)
        return client

    return install


@pytest.fixture
def live_hold(monkeypatch):
    """HOLD_PIN=off: the held tram is picked from the live SAEIV state."""
    monkeypatch.setenv("HOLD_PIN", "off")
