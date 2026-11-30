"""on_event(): typed and "*" subscribers see every envelope publish() emits."""

from app import bus

INCIDENT = {
    "incident_id": "inc_test",
    "title": "Test incident",
    "vehicle": "1022",
    "location": "REP-DRA V1 (République - Drapeau, track 1)",
    "time": "18:42",
    "summary": "test",
}


async def test_typed_handler_receives_validated_envelope():
    seen = []

    @bus.on_event("incident.detected")
    async def _handler(envelope):
        seen.append(envelope)

    env = await bus.publish("incident.detected", INCIDENT)

    assert seen == [env]
    assert seen[0]["type"] == "incident.detected"
    assert set(seen[0]) == {"type", "ts", "data"}
    assert seen[0]["data"]["incident_id"] == "inc_test"


async def test_star_handler_sees_every_event_and_order_is_typed_then_star():
    order = []

    @bus.on_event("*")
    async def _star(envelope):
        order.append(("*", envelope["type"]))

    @bus.on_event("call.inbound")
    async def _typed(envelope):
        order.append(("typed", envelope["type"]))

    call = {
        "id": "call_x",
        "direction": "inbound",
        "caller": "Test Driver",
        "role": "driver",
        "vehicle": "1022",
        "service": "T209",
        "stop": "Drapeau",
        "status": "ringing",
        "turns": [],
    }
    await bus.publish("call.inbound", call)
    await bus.publish("incident.detected", INCIDENT)

    # typed handler fires only for its type, before the "*" handler each time
    assert order == [
        ("typed", "call.inbound"),
        ("*", "call.inbound"),
        ("*", "incident.detected"),
    ]


async def test_failing_handler_does_not_break_publish_or_other_handlers():
    seen = []

    @bus.on_event("incident.detected")
    async def _boom(envelope):
        raise RuntimeError("handler exploded")

    @bus.on_event("incident.detected")
    async def _after(envelope):
        seen.append(envelope["type"])

    @bus.on_event("*")
    async def _star(envelope):
        seen.append(("*", envelope["type"]))

    env = await bus.publish("incident.detected", INCIDENT)  # must not raise
    assert env["type"] == "incident.detected"
    assert seen == ["incident.detected", ("*", "incident.detected")]


async def test_handler_may_publish_another_event():
    seen = []

    @bus.on_event("incident.detected")
    async def _react(envelope):
        await bus.publish(
            "block.alert",
            {
                "block_id": "blk_test",
                "title": "Test block",
                "explanation": "test",
                "vehicle": "1015",
                "section": "REP-DRA V1",
                "order": "test order",
                "source": "radio",
                "status": "active",
            },
        )

    @bus.on_event("block.alert")
    async def _watch(envelope):
        seen.append(envelope["type"])

    await bus.publish("incident.detected", INCIDENT)

    # the nested publish went through the full pipeline and reached subscribers
    assert seen == ["block.alert"]
    assert bus.get_state().block is not None
    assert bus.get_state().block.block_id == "blk_test"


async def test_state_full_published_by_reset_reaches_handlers():
    seen = []

    @bus.on_event("state.full")
    async def _watch(envelope):
        seen.append(envelope["type"])

    await bus.reset_state()
    await bus.publish("state.full", bus.get_state())  # what demo.reset does

    assert seen == ["state.full"]
