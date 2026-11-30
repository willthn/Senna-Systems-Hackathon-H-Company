"""A cockpit that connects while a confirmation is pending gets action.confirmation_requested
again, unchanged (same summary, fields and original ts), right after state.full / decors.status."""

import asyncio

from fastapi.testclient import TestClient

from app import bus
from app.contract import EventAdapter
from app.executeur import pending_confirmations, runner
from app.main import app  # at import time: its handler registrations must survive clean_bus
from conftest import demo_actions

ALL = demo_actions()


def status_of(aid: str) -> str:
    return next(a for a in bus.get_state().actions if a.id == aid).status


async def wait_status(aid: str, wanted: str, timeout: float = 3.0) -> None:
    loop = asyncio.get_running_loop()
    end = loop.time() + timeout
    while loop.time() < end:
        if status_of(aid) == wanted:
            return
        await asyncio.sleep(0.005)
    raise AssertionError(f"{aid} is {status_of(aid)}, wanted {wanted}")


def connect_and_read(n: int) -> list[dict]:
    """Open /ws like the cockpit does and read the first n envelopes."""
    with TestClient(app) as client:
        with client.websocket_connect("/ws") as ws:
            return [ws.receive_json() for _ in range(n)]


async def test_pending_confirmation_is_replayed_to_a_client_that_connects(world, fast_settings):
    fast_settings.confirm_timeout_s = 5  # long enough to connect meanwhile
    bus.set_clock("18:43:23")  # the ts the confirmation is published with
    try:
        await bus.publish("action.proposed", ALL["act_hold_1003"])
        await bus.dispatch_command({"type": "action.approve", "data": {"action_id": "act_hold_1003"}})
        await wait_status("act_hold_1003", "awaiting_confirmation")
        published = next(
            e for e in world.events if e["type"] == "action.confirmation_requested"
        )
        assert pending_confirmations() == [published]
        bus.set_clock("18:43:41")  # time passes before the cockpit reloads

        first, second, third = connect_and_read(3)
    finally:
        bus.set_clock(None)
    assert first["type"] == "state.full"
    assert second["type"] == "decors.status"
    EventAdapter.validate_python(third)
    assert third == published  # same event, same ts: the countdown is not restarted
    assert third["ts"] == "18:43:23" and third["data"]["action_id"] == "act_hold_1003"
    assert third["data"]["fields"] == ALL["act_hold_1003"]["fields"]
    # the state the cockpit got says the action is still awaiting confirmation
    action = next(a for a in first["data"]["actions"] if a["id"] == "act_hold_1003")
    assert action["status"] == "awaiting_confirmation"

    # once answered, nothing is replayed any more
    await bus.dispatch_command(
        {"type": "action.confirm_click", "data": {"action_id": "act_hold_1003", "approved": True}}
    )
    await wait_status("act_hold_1003", "done")
    assert pending_confirmations() == []
    assert [e["type"] for e in connect_and_read(2)] == ["state.full", "decors.status"]


async def test_no_pending_confirmation_sends_nothing_extra(world):
    assert pending_confirmations() == []
    with TestClient(app) as client:
        with client.websocket_connect("/ws") as ws:
            ws.receive_json()  # state.full
            ws.receive_json()  # decors.status
            # nothing else arrives: a third receive would block, so check the bookkeeping instead
    assert runner._pending_events == {}


async def test_demo_reset_drops_the_pending_confirmation(world, fast_settings):
    fast_settings.confirm_timeout_s = 5
    await bus.publish("action.proposed", ALL["act_hold_1003"])
    await bus.dispatch_command({"type": "action.approve", "data": {"action_id": "act_hold_1003"}})
    await wait_status("act_hold_1003", "awaiting_confirmation")
    assert len(pending_confirmations()) == 1
    await bus.reset_state()
    await asyncio.sleep(0.02)
    assert pending_confirmations() == []
