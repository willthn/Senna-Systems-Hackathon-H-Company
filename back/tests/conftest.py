"""Test setup: force simule mode on a dead port before app modules import,
isolate the bus registries/state between tests, and allow httpx.MockTransport
injection for decor calls."""

import os

os.environ.setdefault("MODE", "simule")
os.environ.setdefault("PORT", "18999")  # nothing listens here; observers never start under ASGITransport anyway
os.environ.setdefault("SIM_SPEED", "1")
os.environ.setdefault("REPLAY_SPEED", "1")
os.environ.setdefault("AUTO_APPROVE", "off")  # proposed actions stay proposed in tests (test_auto_approve turns it on)
os.environ.setdefault("DEMO_AUTO_PASS", "off")  # no automatic 1015 request in tests (test_demo_driver turns it on)

import pytest  # noqa: E402

from app import bus  # noqa: E402
from app.reset import set_client  # noqa: E402


@pytest.fixture(autouse=True)
async def clean_bus():
    """Snapshot handler registries, reset state, restore everything after."""
    cmd_handlers = {k: list(v) for k, v in bus._command_handlers.items()}
    change_handlers = {k: list(v) for k, v in bus._change_handlers.items()}
    event_handlers = {k: list(v) for k, v in bus._event_handlers.items()}
    reset_handlers = list(bus._reset_handlers)
    set_client(None)
    # decor snapshots/status are observer-owned (not cleared by reset_state);
    # clear them here so each test starts with a clean observer slate.
    for name in bus.DECOR_NAMES:
        bus.set_decor_state(name, None)
        bus._decor_status[name] = {"ok": False, "last_ok_ts": None, "error": None}
    await bus.reset_state()
    yield
    bus._command_handlers.clear()
    bus._command_handlers.update(cmd_handlers)
    bus._change_handlers.clear()
    bus._change_handlers.update(change_handlers)
    bus._event_handlers.clear()
    bus._event_handlers.update(event_handlers)
    bus._reset_handlers[:] = reset_handlers
    bus._ws_clients.clear()
    set_client(None)
    await bus.reset_state()
