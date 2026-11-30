// Senna front/back contract. Mirror of contrat/types.py — keep in sync, see contrat/events.md.
//
// Events (back -> front, WebSocket /ws):   {"type": ..., "ts": "18:42:03", "data": {...}}
// Commands (front -> back, POST /api/command): {"type": ..., "data": {...}}
// `ts` is the simulated SAEIV clock (HH:MM:SS).
//
// Legacy PCC software (SAEIV, SIV, main courante) stays in French: its UI labels and API
// fields (etape, sections_occupees, ordres, "Régulation", "1003 - T204"...) are kept verbatim
// inside `instruction` and `fields`.

export type Ts = string; // "HH:MM:SS", simulated SAEIV clock

// ---------------------------------------------------------------- objects

export type CallDirection = "inbound" | "outbound";
export type CallRole = "driver" | "supervisor";
export type CallStatus = "ringing" | "active" | "ended";
export type Speaker = "driver" | "supervisor" | "controller" | "senna";

export type ActionTarget = "saeiv" | "siv" | "main_courante" | "passation" | "call";
export type ActionStatus =
  | "proposed"
  | "approved"
  | "running"
  | "awaiting_confirmation"
  | "done"
  | "failed"
  | "rejected"
  | "stopped";
export type ActionMode = "agent" | "fallback";

export type ProcedureStatus = "proposed" | "confirmed";
export type BlockStatus = "active" | "cleared";
export type BlockStoppedBy = "regulator" | "senna"; // who stopped the dangerous tram
export type OrderSource = "radio" | "saeiv";
export type Severity = "low" | "medium" | "high" | "critical";

export interface Turn {
  index: number;
  speaker: Speaker;
  audio: string | null; // "/audio/1022/01.mp3"; null for "controller" turns (spoken live)
  text: string; // scripted text, from audio/*/script.json
  transcript: string | null; // final Gladia text of a "controller" turn
}

export interface Call {
  id: string; // "call_1022", same id as audio/*/script.json
  direction: CallDirection;
  caller: string; // the person on the other end, "Julien MARCHAND"
  role: CallRole;
  vehicle: string; // "1022"
  service: string; // "T209"
  stop: string; // "Drapeau"
  status: CallStatus;
  turns: Turn[];
}

export interface Incident {
  incident_id: string;
  title: string;
  vehicle: string;
  location: string;
  time: string; // "18:42"
  summary: string;
  line?: string | null; // tram line of the vehicle, "T2" (shown as a badge)
  saeiv_url?: string | null; // deep link to the incident in the SAEIV ("View in SAEIV")
}

export interface ProcedureAlternative {
  procedure_id: string;
  title: string;
  confidence: number; // 0-100, how well this other procedure fits what the driver said so far
}

export interface Procedure {
  procedure_id: string;
  title: string;
  summary: string;
  questions: string[]; // questions to ask the driver
  steps: string[];
  status: ProcedureStatus;
  severity?: Severity | null; // shown next to the proposal; null = not assessed
  facts?: string[]; // why this procedure: facts picked out of the call ("About 80 passengers")
  answers?: (string | null)[]; // one per question, same order; null until answered ("80 passengers")
  steps_done?: number[]; // 0-based indexes of the steps the regulator ticked off by hand
  confidence?: number | null; // 0-100, how well this procedure fits the call so far; null = not scored
  confidence_why?: string | null; // one short sentence naming the evidence (<= 140 chars)
  alternatives?: ProcedureAlternative[]; // the other procedures, each with its own 0-100 score
}

export interface Route {
  line: string; // "L5"
  from_stop: string;
  to_stop: string;
  advice: string;
}

export interface Source {
  title: string;
  url: string;
}

export interface LinkupContext {
  title: string;
  routes: Route[];
  sources: Source[];
  passenger_message: string; // < 120 chars, ready for the SIV message
}

export type ThoughtKind = "thinking" | "saying";

export interface Thought {
  index: number; // 0-based order of the agent's policy step in this run
  kind: ThoughtKind; // "thinking" = the agent's reasoning, "saying" = what it says out loud
  text: string; // cleaned English text, at most ~600 chars
}

export interface Action {
  id: string; // "act_hold_1003"
  target: ActionTarget;
  title: string;
  reason: string;
  instruction: string; // exact text sent to the H agent (French UI labels quoted verbatim)
  fields: Record<string, string>; // editable values, keyed by the legacy UI label ("Rame": "1003 - T204")
  status: ActionStatus;
  mode: ActionMode;
  live_url: string | null; // H agent-view URL
  steps: string[]; // agent steps so far
  verified: boolean | null; // checked in the legacy software state
  thoughts?: Thought[]; // what the agent thinks and says, last 30 kept (action.thought); [] when none
}

export interface Block {
  block_id: string;
  title: string;
  explanation: string;
  vehicle: string;
  section: string; // "REP-DRA V1" (SAEIV sections_occupees {ligne, voie, de, a})
  order: string; // the dangerous order, as given
  source: OrderSource;
  status: BlockStatus;
  auto_stop_s?: number | null; // countdown the cockpit shows; Senna stops the tram alone after it. null/absent = off
  stopped_by?: BlockStoppedBy | null; // who decided, set when the block is cleared
}

export interface TimelineEntry {
  ts: Ts;
  label: string;
}

export interface RecapAction {
  action_id: string;
  title: string;
  target: ActionTarget;
  status: ActionStatus;
  mode: ActionMode;
  verified: boolean | null;
}

export interface Billing {
  status: "ok" | "unavailable";
  customer?: string | null;
  meter?: string | null;
  monthly_quantity?: number | null;
  estimated_amount?: number | null;
  currency?: string | null;
  dashboard_url?: string | null;
}

export interface Recap {
  incident_id: string;
  duration_s: number;
  timeline: TimelineEntry[];
  actions: RecapAction[];
  report_url: string | null;
  billing: Billing;
}

export interface DecorHealth {
  ok: boolean; // last GET /api/state of the décor succeeded
  last_ok_ts: Ts | null; // SAEIV clock of the last success, null if never
}

export interface DecorsStatus {
  saeiv: DecorHealth;
  siv: DecorHealth;
  main_courante: DecorHealth;
}

export interface State {
  incident: Incident | null;
  calls: Call[];
  procedure: Procedure | null;
  linkup: LinkupContext | null;
  actions: Action[];
  block: Block | null;
  recap: Recap | null;
}

// ---------------------------------------------------------------- event payloads

export interface CallUpdated {
  call_id: string;
  status: CallStatus;
  current_turn: number | null;
}

export interface CallTranscript {
  call_id: string;
  index: number;
  text: string;
  final: boolean;
}

export interface ProcedureRef {
  procedure_id: string;
}

export interface ActionUpdated {
  action_id: string;
  status: ActionStatus;
  mode: ActionMode;
  live_url: string | null;
  verified: boolean | null;
}

export interface ActionStep {
  action_id: string;
  n: number; // 1-based
  label: string;
}

export interface ActionThought {
  action_id: string;
  index: number; // 0-based order of the agent's policy step in this run (thinking and saying of one step share it)
  kind: ThoughtKind;
  text: string; // cleaned, at most ~600 chars, never the raw confirmation payload
}

export interface ConfirmationRequested {
  action_id: string;
  summary: string;
  fields: Record<string, string>;
}

export interface BlockCleared {
  block_id: string;
  resolution: string;
  stopped_by?: BlockStoppedBy | null; // copied onto Block.stopped_by
}

export interface QuestionAnswered {
  procedure_id: string;
  index: number; // 0-based, index in Procedure.questions
  answer: string; // short answer picked out of the call, "80 passengers"
}

export interface ConfidenceUpdated {
  procedure_id: string;
  confidence: number; // new 0-100 score (only ever goes up during a call)
  confidence_why: string; // one short sentence naming the evidence (<= 140 chars)
}

export interface StepUpdated {
  procedure_id: string;
  index: number; // 0-based, index in Procedure.steps
  done: boolean;
}

// ---------------------------------------------------------------- command payloads

export interface CallRef {
  call_id: string;
}

export interface TurnEnded {
  call_id: string;
  index: number;
}

export interface ActionRef {
  action_id: string;
}

export interface ActionEdit {
  action_id: string;
  fields: Record<string, string>;
}

export interface ConfirmClick {
  action_id: string;
  approved: boolean;
}

export interface BlockRef {
  block_id: string;
}

export interface IncidentRef {
  incident_id: string;
}

export interface IncidentClose {
  incident_id: string;
  resume_time?: string | null; // "19:05", when the service resumes (edited in the closing card)
  handover_note?: string | null; // note left for the next shift (edited in the closing card)
}

export interface StepToggle {
  procedure_id: string;
  index: number; // 0-based, index in Procedure.steps
  done: boolean;
}

export type Empty = Record<string, never>;

// ---------------------------------------------------------------- POST /api/question (not an event)

export interface QuestionRequest {
  question: string; // free text typed by the regulator in the thread
}

export interface QuestionAnswer {
  answer: string; // English answer, from the procedures
  procedure_id: string | null; // procedure the answer comes from, if any
  fallback: boolean; // true when Claude failed and a fixed answer was returned
  reference?: string | null; // where in the procedure, "Tram broken down on the line · step 7"
}

// ---------------------------------------------------------------- envelopes

export interface EventMap {
  "state.full": State;
  "decors.status": DecorsStatus;
  "incident.detected": Incident;
  "call.inbound": Call;
  "call.outbound": Call;
  "call.updated": CallUpdated;
  "call.transcript": CallTranscript;
  "procedure.proposed": Procedure;
  "procedure.confirmed": ProcedureRef;
  "procedure.question_answered": QuestionAnswered;
  "procedure.step_updated": StepUpdated;
  "procedure.confidence_updated": ConfidenceUpdated;
  "context.linkup": LinkupContext;
  "action.proposed": Action;
  "action.updated": ActionUpdated;
  "action.step": ActionStep;
  "action.thought": ActionThought;
  "action.confirmation_requested": ConfirmationRequested;
  "block.alert": Block;
  "block.cleared": BlockCleared;
  "recap": Recap;
}

export interface CommandMap {
  "call.answer": CallRef;
  "call.hangup": CallRef;
  "call.turn_ended": TurnEnded;
  "call.transcript": CallTranscript;
  "procedure.confirm": ProcedureRef;
  "procedure.change": ProcedureRef;
  "procedure.step_toggle": StepToggle;
  "action.approve": ActionRef;
  "action.reject": ActionRef;
  "action.stop": ActionRef;
  "action.edit": ActionEdit;
  "action.confirm_click": ConfirmClick;
  "block.stop": BlockRef;
  "incident.close": IncidentClose;
  "demo.reset": Empty;
}

export type EventType = keyof EventMap;
export type CommandType = keyof CommandMap;

export type Event = {
  [K in EventType]: { type: K; ts: Ts; data: EventMap[K] };
}[EventType];

export type Command = {
  [K in CommandType]: { type: K; data: CommandMap[K] };
}[CommandType];

export type EventOf<K extends EventType> = Extract<Event, { type: K }>;
export type CommandOf<K extends CommandType> = Extract<Command, { type: K }>;
