"""Contract v1.2 on the bus reducer: procedure.question_answered and procedure.step_updated."""

from app import bus

STEPS = ["step a", "step b", "step c"]
QUESTIONS = ["Where?", "How many?", "Injuries?"]


async def propose(**over) -> None:
    await bus.publish(
        "procedure.proposed",
        {
            "procedure_id": "proc_x",
            "title": "T",
            "summary": "S",
            "questions": QUESTIONS,
            "steps": STEPS,
            **over,
        },
    )


async def answered(index: int, answer: str, procedure_id: str = "proc_x") -> None:
    await bus.publish(
        "procedure.question_answered", {"procedure_id": procedure_id, "index": index, "answer": answer}
    )


async def toggle(index: int, done: bool, procedure_id: str = "proc_x") -> None:
    await bus.publish("procedure.step_updated", {"procedure_id": procedure_id, "index": index, "done": done})


async def test_question_answered_fills_answers_from_an_empty_list():
    await propose()  # answers defaults to [] (a back that does not send them)
    await answered(1, "80 passengers")
    assert bus.get_state().procedure.answers == [None, "80 passengers", None]
    await answered(0, "Between A and B")
    assert bus.get_state().procedure.answers == ["Between A and B", "80 passengers", None]


async def test_question_answered_keeps_existing_answers_and_ignores_bad_targets():
    await propose(answers=["x", None, None])
    await answered(2, "none")
    await answered(3, "out of range")
    await answered(-1, "negative")
    await answered(1, "other procedure", procedure_id="proc_other")
    assert bus.get_state().procedure.answers == ["x", None, "none"]


async def test_question_answered_without_procedure_is_ignored():
    await answered(0, "no procedure yet")
    assert bus.get_state().procedure is None


async def test_step_updated_ticks_unticks_sorts_and_never_duplicates():
    await propose()
    await toggle(2, True)
    await toggle(0, True)
    await toggle(0, True)
    assert bus.get_state().procedure.steps_done == [0, 2]
    await toggle(2, False)
    await toggle(1, False)  # untick of something never ticked
    assert bus.get_state().procedure.steps_done == [0]


async def test_step_updated_ignores_out_of_range_and_unknown_procedure():
    await propose(steps_done=[1])
    await toggle(3, True)
    await toggle(-1, True)
    await toggle(0, True, procedure_id="proc_other")
    assert bus.get_state().procedure.steps_done == [1]


async def test_state_full_after_a_reload_carries_both():
    await propose(answers=[None, "80 passengers", None])
    await toggle(1, True)
    dumped = bus.get_state().model_dump(mode="json")["procedure"]
    assert dumped["answers"] == [None, "80 passengers", None] and dumped["steps_done"] == [1]
    await bus.publish("state.full", bus.get_state().model_dump(mode="json"))
    assert bus.get_state().procedure.steps_done == [1]


async def test_new_events_are_logged_in_the_chronology():
    await bus.publish(
        "incident.detected",
        {"incident_id": "inc_x", "title": "t", "vehicle": "1", "location": "l", "time": "18:42", "summary": "s"},
    )
    await propose()
    await answered(0, "here")
    await toggle(0, True)
    types = [e["type"] for e in bus.get_chronology("inc_x")]
    assert types[-2:] == ["procedure.question_answered", "procedure.step_updated"]
