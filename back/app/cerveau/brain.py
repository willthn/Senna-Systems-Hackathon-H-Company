"""The brain: procedure proposal, action proposals, edits, recap. Wired on the bus.

Flow (contrat/events.md):
  call.updated current_turn 3 (call_1022, the driver's second message is over)
                                  -> procedure.proposed, with Claude's confidence (early, mid-call)
  every later driver turn         -> procedure.question_answered per new answer, and
                                     procedure.confidence_updated (coded rule) when the score goes up
  call.updated ended (call_1022)  -> procedure.proposed only if not proposed yet (call declined or
                                     ended before turn 3: a declined call proposes it from the SAEIV
                                     facts alone, no driver turn heard)
  procedure.confirm               -> procedure.confirmed -> 5 x action.proposed
  procedure.change                -> procedure.proposed again (one procedure in the demo)
  action.edit                     -> action.proposed again (same id), only while "proposed"
  incident.close (every event too if RECAP_AUTO=1) -> recap, once per incident

Claude calls (up to 15 s) run in background tasks so they never block the publisher
of the triggering event or the POST /api/command response. Nothing raised here may
break the bus: every failure falls back to secours.json or is logged and dropped.
"""

import asyncio
import logging

from pydantic import BaseModel

from .. import bus, config
from . import answers, confidence, plan, recap, settings, writer
from ..contract import Procedure, ProcedureAlternative
from .procedures import base_procedure, fallback_procedure

logger = logging.getLogger(__name__)

INBOUND_CALL_ID = "call_1022"
EDITABLE_IDS = {plan.TERMINUS_ID, plan.SIV_ID, plan.MC_ID}  # + act_hold_<parc>

_tasks: set[asyncio.Task] = set()
_active_calls: set[str] = set()  # calls the regulator answered (a declined call is never in it)
_cached_text: writer.ProposalText | None = None  # what Claude wrote (re-used by procedure.change)
_proposal_started = False
_actions_started = False
_recapped: set[str] = set()
_closing: dict[str, tuple[str | None, str | None]] = {}  # incident -> (resume_time, handover_note) in its recap
_found: dict[str, str] = {}  # topic -> short answer picked out of the driver's turns (answers.py)
_heard: set[int] = set()  # driver turn indexes already scanned
_last_turn: int | None = None  # turn of call_1022 playing at the last call.updated
_announced: set[str] = set()  # topics whose procedure.question_answered went out (never twice)
_confidence: tuple[int, str] | None = None  # (score, why) of the procedure shown; only ever goes up


def _spawn(coro) -> None:
    task = asyncio.get_running_loop().create_task(coro)
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


async def wait_idle() -> None:
    """Wait for the background Claude tasks (tests, graceful shutdown)."""
    while _tasks:
        await asyncio.gather(*list(_tasks), return_exceptions=True)


def _passive() -> bool:
    """MODE=rejeu replays the scenario file, which already carries the brain's events."""
    return config.MODE == "rejeu"


def _is_editable(action_id: str) -> bool:
    return action_id in EDITABLE_IDS or action_id.startswith(plan.HOLD_PREFIX)


# ------------------------------------------------------------------ procedure


def _build_procedure() -> Procedure:
    """proc_tram_breakdown from the cached Claude text; secours.json for anything missing.

    `answers` is filled from what the driver said during the call (coded rules), one entry per
    question, so the proposal and state.full are consistent after a reload.
    """
    global _confidence
    text = _cached_text or writer.ProposalText()
    try:
        procedure = base_procedure(text.summary, text.facts, text.severity)
    except Exception:
        logger.exception("procedure build failed, publishing secours.json")
        procedure = fallback_procedure()
    procedure.answers = answers.for_questions(procedure.questions, _found)
    if _confidence is None:  # first proposal: Claude's score, else the coded rule on what is known
        coded = confidence.coded_confidence(procedure.answers)
        if text.confidence is None:
            _confidence = coded
        else:
            _confidence = (text.confidence, text.confidence_why or coded[1])
    procedure.confidence, procedure.confidence_why = _confidence
    # Claude's scores of the other procedures, else the fixed low coded score
    try:
        procedure.alternatives = [
            ProcedureAlternative.model_validate(a)
            for a in (text.alternatives if text.alternatives is not None else confidence.coded_alternatives())
        ]
    except Exception:
        logger.exception("alternatives invalid, none published")
        procedure.alternatives = []
    return procedure


def _hear(call_id: str, upto: int) -> None:
    """Scan the driver turns of call_1022 up to `upto` (included) once each for answers."""
    call = next((c for c in bus.get_state().calls if c.id == call_id), None)
    if call is None:
        return
    for turn in call.turns:
        if turn.index > upto or turn.index in _heard or turn.speaker != "driver":
            continue
        _heard.add(turn.index)
        for topic, answer in answers.detect(turn.text).items():
            _found.setdefault(topic, answer)  # at most once per question: the first answer wins


async def _sync_answers() -> None:
    """Publish what the driver said that the cockpit has not been told yet, once per answer.

    Runs after every heard turn, and right after the proposal (the cockpit ignores
    question_answered while no procedure exists; the proposal itself already carries `answers`,
    the events are for the live ticking). The reducer keeps Procedure.answers in state.full current.
    Then, if the new answers raise the coded confidence, procedure.confidence_updated goes out
    (no new LLM call, and procedure.proposed is not sent again: the cockpit keeps its choice).
    """
    global _confidence
    procedure = bus.get_state().procedure
    if procedure is None:
        return
    for index, answer in enumerate(answers.for_questions(procedure.questions, _found)):
        topic = answers.topic_of(procedure.questions[index])
        if answer is None or topic is None or topic in _announced:
            continue
        _announced.add(topic)  # before awaiting: another task must not send it again
        await bus.publish(
            "procedure.question_answered",
            {"procedure_id": procedure.procedure_id, "index": index, "answer": answer},
        )
    if _confidence is None:
        return
    score, why = confidence.coded_confidence(answers.for_questions(procedure.questions, _found))
    if score > _confidence[0]:
        _confidence = (score, why)
        await bus.publish(
            "procedure.confidence_updated",
            {"procedure_id": procedure.procedure_id, "confidence": score, "confidence_why": why},
        )


async def _upgrade_from_claude(claude: "asyncio.Future[writer.ProposalText]") -> None:
    """Claude answered after the proposal went out: keep its text for procedure.change and, when it
    scores the procedure higher than what is shown, publish procedure.confidence_updated."""
    global _cached_text, _confidence
    try:
        text = await claude
    except Exception:
        logger.exception("late Claude proposal failed")
        return
    _cached_text = text
    procedure = bus.get_state().procedure
    if procedure is None or _confidence is None or text.confidence is None:
        return
    if text.confidence > _confidence[0]:
        _confidence = (text.confidence, text.confidence_why or _confidence[1])
        await bus.publish(
            "procedure.confidence_updated",
            {"procedure_id": procedure.procedure_id, "confidence": _confidence[0], "confidence_why": _confidence[1]},
        )


async def _propose_procedure(heard: bool = True, upto: int | None = None) -> None:
    """Build and publish procedure.proposed (Claude text, secours.json on any failure).

    `heard` is False when the regulator declined the call: nobody heard the driver, so Claude
    gets no transcript and the summary rests on the SAEIV facts alone. `upto` is the last turn
    heard so far when the call is still going on (early proposal), None once it has ended.
    An early proposal waits at most PROPOSAL_WAIT_S for Claude: the popup must appear right after
    the driver's second message, so a slow Claude no longer holds it back (see settings.proposal_wait_s).
    """
    global _cached_text
    state = bus.get_state()
    incident = state.incident.model_dump(mode="json") if state.incident else None
    transcript = writer.transcript_lines(state.calls, upto) if heard else ""
    claude = asyncio.ensure_future(
        writer.write_proposal(incident, transcript, bus.decor_state("saeiv"), in_progress=upto is not None)
    )
    wait = settings.proposal_wait_s()
    late = False
    if upto is not None and wait > 0:
        done, _ = await asyncio.wait({claude}, timeout=wait)
        late = not done
    else:
        await asyncio.wait({claude})
    if not late:
        _cached_text = claude.result()
    await bus.publish("procedure.proposed", _build_procedure())
    await _sync_answers()
    if late:
        _spawn(_upgrade_from_claude(claude))


@bus.on_event("call.updated")
async def _on_call_updated(event: dict) -> None:
    global _proposal_started, _last_turn
    if _passive():
        return
    data = event["data"]
    if data["call_id"] != INBOUND_CALL_ID:
        return
    if data["status"] == "active":
        _active_calls.add(data["call_id"])
        turn = data["current_turn"]
        if turn is None:
            return
        _last_turn = turn
        _hear(data["call_id"], turn - 1)  # the turns before this one are over
        early = settings.proposal_turn()
        if not _proposal_started and 0 < early <= turn:
            _proposal_started = True  # once per incident, set before the Claude task starts
            _spawn(_propose_procedure(True, turn - 1))
        else:
            await _sync_answers()
    elif data["status"] == "ended":
        # Answered or declined ("Decline" while it rings ends the call too): the procedure is
        # proposed either way, or the demo would stall on a mis-click.
        heard = data["call_id"] in _active_calls
        if heard and _last_turn is not None:
            _hear(data["call_id"], _last_turn)
        if _proposal_started:
            await _sync_answers()  # the last turn(s): final answers 5/5, the same as before
        else:
            _proposal_started = True
            _spawn(_propose_procedure(heard))


@bus.on_command("procedure.confirm")
async def _on_confirm(data: BaseModel) -> dict:
    global _actions_started
    procedure = bus.get_state().procedure
    if procedure is None or procedure.procedure_id != data.procedure_id:
        return {"ok": False, "error": "no such proposed procedure"}
    if procedure.status != "proposed" or _actions_started:
        return {"ok": True, "ignored": "already confirmed"}
    _actions_started = True
    await bus.publish("procedure.confirmed", {"procedure_id": procedure.procedure_id})
    _spawn(_propose_actions())
    return {"ok": True}


@bus.on_command("procedure.change")
async def _on_change(data: BaseModel) -> dict:
    """Only one procedure exists in the demo: the same one is proposed again."""
    procedure = bus.get_state().procedure
    if procedure is None or procedure.procedure_id != data.procedure_id:
        return {"ok": False, "error": "no such proposed procedure"}
    if procedure.status != "proposed":
        return {"ok": True, "ignored": "already confirmed"}
    await bus.publish("procedure.proposed", _build_procedure())
    return {"ok": True}


@bus.on_command("procedure.step_toggle")
async def _on_step_toggle(data: BaseModel) -> dict:
    """Manual tick of a step: validated here, confirmed to the cockpit with procedure.step_updated.

    Any procedure status is accepted (the cockpit may tick while it is still proposed); an index
    outside Procedure.steps or another procedure id is refused and nothing is published.
    """
    procedure = bus.get_state().procedure
    if procedure is None or procedure.procedure_id != data.procedure_id:
        return {"ok": False, "error": "no such procedure"}
    if not 0 <= data.index < len(procedure.steps):
        return {"ok": False, "error": "step index out of range"}
    await bus.publish(
        "procedure.step_updated",
        {"procedure_id": procedure.procedure_id, "index": data.index, "done": data.done},
    )
    return {"ok": True}


# ------------------------------------------------------------------ actions


async def _propose_actions() -> None:
    state = bus.decor_state("saeiv")
    try:
        actions = plan.build_actions(state)
        context = writer.transcript_lines(bus.get_state().calls)
        reasons = await writer.write_reasons(actions, context)
        if reasons:
            actions = plan.build_actions(state, reasons)
    except Exception:
        logger.exception("action planning failed, using secours.json")
        actions = plan.fallback_actions()
    for action in actions:
        await bus.publish("action.proposed", action)


@bus.on_command("action.edit")
async def _on_edit(data: BaseModel) -> dict:
    action = next((a for a in bus.get_state().actions if a.id == data.action_id), None)
    if action is None or not _is_editable(action.id):
        return {"ok": False, "error": "unknown or non-editable action"}
    if action.status != "proposed":
        return {"ok": False, "error": f"action is {action.status}, only proposed actions can be edited"}
    try:
        edited = plan.apply_edit(action, data.fields)
    except plan.EditError as exc:
        logger.info("action.edit rejected for %s: %s", action.id, exc)
        return {"ok": False, "error": str(exc)}
    await bus.publish("action.proposed", edited)
    return {"ok": True}


# ------------------------------------------------------------------ recap


def _ready_for_recap(state) -> bool:
    actions = state.actions
    if not actions or any(a.status not in recap.TERMINAL for a in actions):
        return False
    block = state.block
    if block is None:
        return not settings.recap_require_block()
    if block.status != "cleared":
        return False
    cancel = [a for a in actions if a.id.startswith("act_cancel_pass_")]
    return bool(cancel)  # all terminal already checked above


async def _publish_recap(
    incident_id: str, resume_time: str | None = None, handover_note: str | None = None
) -> None:
    if incident_id in _recapped:
        return
    _recapped.add(incident_id)  # before publishing: the recap event itself re-enters _on_any
    _closing[incident_id] = (resume_time, handover_note)
    chronology = bus.get_chronology(incident_id) or []
    payload = recap.build_recap(
        incident_id, chronology, bus.get_state(), bus.now_ts(), resume_time, handover_note
    )
    await bus.publish("recap", payload)


@bus.on_event("*")
async def _on_any(event: dict) -> None:
    if _passive() or not settings.recap_auto() or event["type"] == "recap":
        return  # default: manual close only (incident.close)
    state = bus.get_state()
    if state.incident is None or state.recap is not None:
        return
    if _ready_for_recap(state):
        await _publish_recap(state.incident.incident_id)


@bus.on_command("incident.close")
async def _on_close(data: BaseModel) -> dict:
    """Close now. `resume_time` / `handover_note` (both optional) go to the recap timeline.

    The recap is sent once per incident, but it can already be out (RECAP_AUTO=1: every action
    done and the block cleared) when the regulator fills the closing card: the note must not be lost,
    so a close that brings a new resume time or note sends the recap again with them added
    (the cockpit replaces its recap). A bare close after the recap stays ignored.
    """
    state = bus.get_state()
    if state.incident is None or state.incident.incident_id != data.incident_id:
        return {"ok": False, "error": "unknown incident"}
    resume = recap.clean_text(data.resume_time, recap.RESUME_MAX)
    note = recap.clean_text(data.handover_note, recap.NOTE_MAX)
    if state.recap is not None or data.incident_id in _recapped:
        if (resume or note) and (resume, note) != _closing.get(data.incident_id):
            _recapped.discard(data.incident_id)
            await _publish_recap(data.incident_id, resume, note)
            return {"ok": True, "updated": "recap sent again with the closing note"}
        return {"ok": True, "ignored": "recap already sent"}
    await _publish_recap(data.incident_id, resume, note)
    return {"ok": True}


# ------------------------------------------------------------------ reset


@bus.on_reset
async def _on_reset() -> None:
    global _cached_text, _proposal_started, _actions_started, _last_turn, _confidence
    for task in list(_tasks):
        task.cancel()
    _tasks.clear()
    _active_calls.clear()
    _recapped.clear()
    _closing.clear()
    _found.clear()
    _heard.clear()
    _announced.clear()
    _confidence = None
    _last_turn = None
    _cached_text = None
    _proposal_started = False
    _actions_started = False
