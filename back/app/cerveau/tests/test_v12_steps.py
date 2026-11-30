"""Contract v1.2: command procedure.step_toggle -> event procedure.step_updated."""

from app import bus
from test_brain_flow import command, end_call_1022, seen  # noqa: F401


def step_events(log):
    return [e["data"] for e in log if e["type"] == "procedure.step_updated"]


async def test_toggle_updates_steps_done_and_answers_with_the_event(saeiv_state, seen):  # noqa: F811
    await end_call_1022(saeiv_state)
    out = await command("procedure.step_toggle", procedure_id="proc_tram_breakdown", index=0, done=True)
    assert out["results"] == [{"ok": True}]
    assert step_events(seen) == [{"procedure_id": "proc_tram_breakdown", "index": 0, "done": True}]
    assert bus.get_state().procedure.steps_done == [0]


async def test_toggle_twice_and_untick(saeiv_state, seen):  # noqa: F811
    await end_call_1022(saeiv_state)
    for index, done in [(3, True), (1, True), (3, True), (1, False)]:
        await command("procedure.step_toggle", procedure_id="proc_tram_breakdown", index=index, done=done)
    assert bus.get_state().procedure.steps_done == [3]  # no duplicate
    assert len(step_events(seen)) == 4  # each toggle is confirmed


async def test_out_of_range_index_is_ignored(saeiv_state, seen):  # noqa: F811
    await end_call_1022(saeiv_state)
    for index in (7, 99, -1):  # the procedure has 7 steps: 0..6
        out = await command("procedure.step_toggle", procedure_id="proc_tram_breakdown", index=index, done=True)
        assert out["results"][0]["ok"] is False
    assert step_events(seen) == [] and bus.get_state().procedure.steps_done == []
    out = await command("procedure.step_toggle", procedure_id="proc_tram_breakdown", index=6, done=True)
    assert out["results"] == [{"ok": True}]  # the last step is valid


async def test_unknown_procedure_or_no_procedure(saeiv_state, seen):  # noqa: F811
    out = await command("procedure.step_toggle", procedure_id="proc_tram_breakdown", index=0, done=True)
    assert out["results"][0]["ok"] is False  # nothing proposed yet
    await end_call_1022(saeiv_state)
    out = await command("procedure.step_toggle", procedure_id="proc_other", index=0, done=True)
    assert out["results"][0]["ok"] is False
    assert step_events(seen) == []


async def test_toggle_survives_confirmation(saeiv_state):
    await end_call_1022(saeiv_state)
    await command("procedure.step_toggle", procedure_id="proc_tram_breakdown", index=0, done=True)
    await command("procedure.confirm", procedure_id="proc_tram_breakdown")
    assert bus.get_state().procedure.steps_done == [0]
    assert bus.get_state().procedure.status == "confirmed"


async def test_bad_payload_is_a_validation_error(saeiv_state):
    import pytest

    with pytest.raises(ValueError):
        await bus.dispatch_command({"type": "procedure.step_toggle", "data": {"procedure_id": "p", "index": "a", "done": True}})
