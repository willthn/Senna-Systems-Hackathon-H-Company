"""Contract v1.2: incident.close with resume_time and handover_note -> recap timeline."""

import pytest

from app import bus
from app.cerveau import recap as recap_mod
from contrat.types import Recap
from test_brain_flow import approve_all_done, command, proposed, seen, types  # noqa: F401
from test_recap import propose_cancel, raise_and_clear_block, step

NOTE = "Tram 1022 towed to the depot. T2 back to normal at 19:05."


def labels(log) -> list[str]:
    return [t["label"] for t in types(log, "recap")[-1]["timeline"]]


async def test_close_with_resume_time_and_note_adds_two_english_lines(saeiv_state, seen):  # noqa: F811
    await proposed(saeiv_state)
    out = await command("incident.close", incident_id="inc_1022", resume_time="19:05", handover_note=NOTE)
    assert out["results"] == [{"ok": True}]
    (payload,) = types(seen, "recap")
    Recap.model_validate(payload)
    lines = labels(seen)
    assert lines[-3:] == ["Service resumed at 19:05", f"Handover note: {NOTE}", "Incident closed, recap generated"]
    stamps = {e["ts"] for e in payload["timeline"][-3:]}
    assert len(stamps) == 1  # recorded at the closing time


async def test_close_with_the_incident_id_alone_still_works(saeiv_state, seen):  # noqa: F811
    await proposed(saeiv_state)
    await command("incident.close", incident_id="inc_1022")
    lines = labels(seen)
    assert lines[-1] == "Incident closed, recap generated"
    assert not any(line.startswith(("Service resumed", "Handover note")) for line in lines)


@pytest.mark.parametrize(
    "kw, present, missing",
    [({"resume_time": "19:05"}, "Service resumed at 19:05", "Handover"), ({"handover_note": NOTE}, f"Handover note: {NOTE}", "Service")],
)
async def test_only_one_of_the_two_fields(saeiv_state, seen, kw, present, missing):  # noqa: F811
    await proposed(saeiv_state)
    await command("incident.close", incident_id="inc_1022", **kw)
    assert present in labels(seen)
    assert not any(line.startswith(missing) for line in labels(seen))


async def test_blank_and_null_fields_are_ignored(saeiv_state, seen):  # noqa: F811
    await proposed(saeiv_state)
    await command("incident.close", incident_id="inc_1022", resume_time="  ", handover_note=None)
    assert not any(line.startswith(("Service resumed", "Handover note")) for line in labels(seen))


async def test_note_is_one_line_and_bounded(saeiv_state, seen):  # noqa: F811
    await proposed(saeiv_state)
    await command("incident.close", incident_id="inc_1022", resume_time="19:05", handover_note="line one\nline   two " + "x" * 900)
    note = next(line for line in labels(seen) if line.startswith("Handover note"))
    assert "\n" not in note and note.startswith("Handover note: line one line two x")
    assert len(note) <= len("Handover note: ") + recap_mod.NOTE_MAX and note.endswith("…")


async def test_recap_already_sent_is_sent_again_with_the_note(saeiv_state, seen, monkeypatch):  # noqa: F811
    """With RECAP_AUTO=1 the automatic recap can win the race against the closing card: the note
    must not be lost."""
    monkeypatch.setenv("RECAP_AUTO", "1")
    await proposed(saeiv_state)
    await approve_all_done()
    await raise_and_clear_block()
    await propose_cancel()
    await bus.publish("action.updated", step("act_cancel_pass_1015", "done"))
    assert len(types(seen, "recap")) == 1  # automatic
    assert "Handover" not in " ".join(labels(seen))
    out = await command("incident.close", incident_id="inc_1022", resume_time="19:05", handover_note=NOTE)
    assert out["results"][0].get("updated")
    assert len(types(seen, "recap")) == 2
    assert labels(seen)[-3:-1] == ["Service resumed at 19:05", f"Handover note: {NOTE}"]
    assert bus.get_state().recap.timeline[-2].label == f"Handover note: {NOTE}"  # state.full consistent
    # same closing again, or a bare close: nothing more is sent
    again = await command("incident.close", incident_id="inc_1022", resume_time="19:05", handover_note=NOTE)
    bare = await command("incident.close", incident_id="inc_1022")
    assert again["results"][0].get("ignored") and bare["results"][0].get("ignored")
    assert len(types(seen, "recap")) == 2


async def test_bare_close_after_the_recap_is_ignored(saeiv_state, seen):  # noqa: F811
    await proposed(saeiv_state)
    await command("incident.close", incident_id="inc_1022")
    out = await command("incident.close", incident_id="inc_1022", resume_time="", handover_note="")
    assert out["results"][0].get("ignored")
    assert len(types(seen, "recap")) == 1


def test_clean_text():
    assert recap_mod.clean_text(None, 10) is None
    assert recap_mod.clean_text(" \n ", 10) is None
    assert recap_mod.clean_text(" a  b ", 10) == "a b"
    assert recap_mod.clean_text("abcdefghij", 5) == "abcd…"
