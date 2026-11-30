"""Senna front/back contract (Pydantic v2). Mirror of contrat/types.ts, see contrat/events.md.

Events (back -> front, WebSocket /ws):   {"type": ..., "ts": "18:42:03", "data": {...}}
Commands (front -> back, POST /api/command): {"type": ..., "data": {...}}
`ts` is the simulated SAEIV clock (HH:MM:SS).

Legacy PCC software (SAEIV, SIV, main courante) stays in French: its UI labels and API
fields (etape, sections_occupees, ordres, "Régulation", "1003 - T204"...) are kept verbatim
inside `instruction` and `fields`.
"""

from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

Ts = Annotated[str, Field(pattern=r"^\d{2}:\d{2}:\d{2}$")]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------- objects

CallDirection = Literal["inbound", "outbound"]
CallRole = Literal["driver", "supervisor"]
CallStatus = Literal["ringing", "active", "ended"]
Speaker = Literal["driver", "supervisor", "controller", "senna"]

ActionTarget = Literal["saeiv", "siv", "main_courante", "passation", "call"]
ActionStatus = Literal[
    "proposed", "approved", "running", "awaiting_confirmation", "done", "failed", "rejected", "stopped"
]
ActionMode = Literal["agent", "fallback"]
ThoughtKind = Literal["thinking", "saying"]

ProcedureStatus = Literal["proposed", "confirmed"]
BlockStatus = Literal["active", "cleared"]
BlockStoppedBy = Literal["regulator", "senna"]  # who stopped the dangerous tram
OrderSource = Literal["radio", "saeiv"]
Severity = Literal["low", "medium", "high", "critical"]


class Turn(Model):
    index: int
    speaker: Speaker
    audio: str | None  # "/audio/1022/01.mp3"; null for "controller" turns (spoken live)
    text: str  # scripted text, from audio/*/script.json
    transcript: str | None = None  # final Gladia text of a "controller" turn


class Call(Model):
    id: str  # "call_1022", same id as audio/*/script.json
    direction: CallDirection
    caller: str  # the person on the other end, "Julien MARCHAND"
    role: CallRole
    vehicle: str  # "1022"
    service: str  # "T209"
    stop: str  # "Drapeau"
    status: CallStatus
    turns: list[Turn]


class Incident(Model):
    incident_id: str
    title: str
    vehicle: str
    location: str
    time: str  # "18:42"
    summary: str
    line: str | None = None  # tram line of the vehicle, "T2" (shown as a badge)
    saeiv_url: str | None = None  # deep link to the incident in the SAEIV ("View in SAEIV")


Confidence = Annotated[int, Field(ge=0, le=100)]


class ProcedureAlternative(Model):
    procedure_id: str
    title: str
    confidence: Confidence  # 0-100, how well this other procedure fits what the driver said so far


class Procedure(Model):
    procedure_id: str
    title: str
    summary: str
    questions: list[str]  # questions to ask the driver
    steps: list[str]
    status: ProcedureStatus = "proposed"
    severity: Severity | None = None  # shown next to the proposal; None = not assessed
    facts: list[str] = []  # why this procedure: facts picked out of the call ("About 80 passengers")
    answers: list[str | None] = []  # one per question, same order; None until answered ("80 passengers")
    steps_done: list[int] = []  # 0-based indexes of the steps the regulator ticked off by hand
    confidence: Confidence | None = None  # 0-100, how well this procedure fits the call so far; None = not scored
    confidence_why: str | None = None  # one short sentence naming the evidence (<= 140 chars)
    alternatives: list[ProcedureAlternative] = []  # the other procedures, each with its own 0-100 score


class Route(Model):
    line: str  # "L5"
    from_stop: str
    to_stop: str
    advice: str


class Source(Model):
    title: str
    url: str


class LinkupContext(Model):
    title: str
    routes: list[Route]
    sources: list[Source]
    passenger_message: str  # < 120 chars, ready for the SIV message


class Thought(Model):
    index: int  # 0-based order of the agent's policy step in this run
    kind: ThoughtKind  # "thinking" = the agent's reasoning, "saying" = what it says out loud
    text: str  # cleaned English text, at most ~600 chars


class Action(Model):
    id: str  # "act_hold_1003"
    target: ActionTarget
    title: str
    reason: str
    instruction: str  # exact text sent to the H agent (French UI labels quoted verbatim)
    fields: dict[str, str] = {}  # editable values, keyed by the legacy UI label ("Rame": "1003 - T204")
    status: ActionStatus
    mode: ActionMode
    live_url: str | None  # H agent-view URL
    steps: list[str] = []  # agent steps so far
    verified: bool | None  # checked in the legacy software state
    thoughts: list[Thought] = []  # what the agent thinks and says, last 30 kept (action.thought)


class Block(Model):
    block_id: str
    title: str
    explanation: str
    vehicle: str
    section: str  # "REP-DRA V1" (SAEIV sections_occupees {ligne, voie, de, a})
    order: str  # the dangerous order, as given
    source: OrderSource
    status: BlockStatus = "active"
    auto_stop_s: float | None = None  # countdown the cockpit shows; Senna stops the tram alone after it. None = off
    stopped_by: BlockStoppedBy | None = None  # who decided, set when the block is cleared


class TimelineEntry(Model):
    ts: Ts
    label: str


class RecapAction(Model):
    action_id: str
    title: str
    target: ActionTarget
    status: ActionStatus
    mode: ActionMode
    verified: bool | None


class Billing(Model):
    status: Literal["ok", "unavailable"]
    customer: str | None = None
    meter: str | None = None
    monthly_quantity: int | None = None
    estimated_amount: float | None = None
    currency: str | None = None
    dashboard_url: str | None = None


class Recap(Model):
    incident_id: str
    duration_s: int
    timeline: list[TimelineEntry]
    actions: list[RecapAction]
    report_url: str | None
    billing: Billing


class DecorHealth(Model):
    ok: bool  # last GET /api/state of the décor succeeded
    last_ok_ts: Ts | None  # SAEIV clock of the last success, None if never


class DecorsStatus(Model):
    saeiv: DecorHealth
    siv: DecorHealth
    main_courante: DecorHealth


class State(Model):
    incident: Incident | None = None
    calls: list[Call] = []
    procedure: Procedure | None = None
    linkup: LinkupContext | None = None
    actions: list[Action] = []
    block: Block | None = None
    recap: Recap | None = None


# ---------------------------------------------------------------- event payloads


class CallUpdated(Model):
    call_id: str
    status: CallStatus
    current_turn: int | None


class CallTranscript(Model):
    call_id: str
    index: int
    text: str
    final: bool


class ProcedureRef(Model):
    procedure_id: str


class ActionUpdated(Model):
    action_id: str
    status: ActionStatus
    mode: ActionMode
    live_url: str | None
    verified: bool | None


class ActionStep(Model):
    action_id: str
    n: int  # 1-based
    label: str


class ActionThought(Model):
    action_id: str
    index: int  # 0-based order of the agent's policy step in this run (thinking and saying of one step share it)
    kind: ThoughtKind
    text: str  # cleaned, at most ~600 chars, never the raw confirmation payload


class ConfirmationRequested(Model):
    action_id: str
    summary: str
    fields: dict[str, str]


class BlockCleared(Model):
    block_id: str
    resolution: str
    stopped_by: BlockStoppedBy | None = None  # copied onto Block.stopped_by


class QuestionAnswered(Model):
    procedure_id: str
    index: int  # 0-based, index in Procedure.questions
    answer: str  # short answer picked out of the call, "80 passengers"


class ConfidenceUpdated(Model):
    procedure_id: str
    confidence: Confidence  # new 0-100 score (only ever goes up during a call)
    confidence_why: str  # one short sentence naming the evidence (<= 140 chars)


class StepUpdated(Model):
    procedure_id: str
    index: int  # 0-based, index in Procedure.steps
    done: bool


# ---------------------------------------------------------------- command payloads


class CallRef(Model):
    call_id: str


class TurnEnded(Model):
    call_id: str
    index: int


class ActionRef(Model):
    action_id: str


class ActionEdit(Model):
    action_id: str
    fields: dict[str, str]


class ConfirmClick(Model):
    action_id: str
    approved: bool


class BlockRef(Model):
    block_id: str


class IncidentRef(Model):
    incident_id: str


class IncidentClose(Model):
    incident_id: str
    resume_time: str | None = None  # "19:05", when the service resumes (edited in the closing card)
    handover_note: str | None = None  # note left for the next shift (edited in the closing card)


class StepToggle(Model):
    procedure_id: str
    index: int  # 0-based, index in Procedure.steps
    done: bool


class Empty(Model):
    pass


# ---------------------------------------------------------------- POST /api/question (not an event)


class QuestionRequest(Model):
    question: str  # free text typed by the regulator in the thread


class QuestionAnswer(Model):
    answer: str  # English answer, from the procedures
    procedure_id: str | None  # procedure the answer comes from, if any
    fallback: bool  # True when Claude failed and a fixed answer was returned
    reference: str | None = None  # where in the procedure, "Tram broken down on the line · step 7"


# ---------------------------------------------------------------- envelopes


def _event(name: str, data: type) -> type[Model]:
    return type(
        "Event_" + name.replace(".", "_"),
        (Model,),
        {"__annotations__": {"type": Literal[name], "ts": Ts, "data": data}},
    )


def _command(name: str, data: type) -> type[Model]:
    return type(
        "Command_" + name.replace(".", "_"),
        (Model,),
        {"__annotations__": {"type": Literal[name], "data": data}},
    )


EVENTS: dict[str, type] = {
    "state.full": State,
    "decors.status": DecorsStatus,
    "incident.detected": Incident,
    "call.inbound": Call,
    "call.outbound": Call,
    "call.updated": CallUpdated,
    "call.transcript": CallTranscript,
    "procedure.proposed": Procedure,
    "procedure.confirmed": ProcedureRef,
    "procedure.question_answered": QuestionAnswered,
    "procedure.step_updated": StepUpdated,
    "procedure.confidence_updated": ConfidenceUpdated,
    "context.linkup": LinkupContext,
    "action.proposed": Action,
    "action.updated": ActionUpdated,
    "action.step": ActionStep,
    "action.thought": ActionThought,
    "action.confirmation_requested": ConfirmationRequested,
    "block.alert": Block,
    "block.cleared": BlockCleared,
    "recap": Recap,
}

COMMANDS: dict[str, type] = {
    "call.answer": CallRef,
    "call.hangup": CallRef,
    "call.turn_ended": TurnEnded,
    "call.transcript": CallTranscript,
    "procedure.confirm": ProcedureRef,
    "procedure.change": ProcedureRef,
    "procedure.step_toggle": StepToggle,
    "action.approve": ActionRef,
    "action.reject": ActionRef,
    "action.stop": ActionRef,
    "action.edit": ActionEdit,
    "action.confirm_click": ConfirmClick,
    "block.stop": BlockRef,
    "incident.close": IncidentClose,
    "demo.reset": Empty,
}

Event = Annotated[Union[tuple(_event(k, v) for k, v in EVENTS.items())], Field(discriminator="type")]
Command = Annotated[Union[tuple(_command(k, v) for k, v in COMMANDS.items())], Field(discriminator="type")]

EventAdapter: TypeAdapter = TypeAdapter(Event)
CommandAdapter: TypeAdapter = TypeAdapter(Command)


def parse_event(raw: str | bytes | dict) -> BaseModel:
    return EventAdapter.validate_json(raw) if isinstance(raw, (str, bytes)) else EventAdapter.validate_python(raw)


def parse_command(raw: str | bytes | dict) -> BaseModel:
    return CommandAdapter.validate_json(raw) if isinstance(raw, (str, bytes)) else CommandAdapter.validate_python(raw)
