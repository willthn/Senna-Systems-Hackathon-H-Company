import scenarioRaw from "@contrat/scenario_demo.jsonl?raw";
import type {
  Action,
  Block,
  BlockCleared,
  Call,
  ConfirmationRequested,
  Incident,
  LinkupContext,
  Procedure,
  Recap,
} from "@contrat/types";

interface Line {
  type: string;
  ts: string;
  data: unknown;
}

const lines: Line[] = scenarioRaw
  .split("\n")
  .filter((l) => l.trim().length > 0)
  .map((l) => JSON.parse(l) as Line);

function firstOfType<T>(type: string): T {
  const hit = lines.find((l) => l.type === type);
  if (!hit) throw new Error(`scenario: missing ${type}`);
  return hit.data as T;
}

function allOfType<T>(type: string): T[] {
  return lines.filter((l) => l.type === type).map((l) => l.data as T);
}

// ------------------------------------------------------------------ objects

export const incident = firstOfType<Incident>("incident.detected");
export const procedure = firstOfType<Procedure>("procedure.proposed");
export const block = firstOfType<Block>("block.alert");

const calls = allOfType<Call>("call.inbound").concat(allOfType<Call>("call.outbound"));

export const call1022raw = calls.find((c) => c.id === "call_1022")!;
export const call1015raw = calls.find((c) => c.id === "call_1015")!;

const actions = allOfType<Action>("action.proposed");
const actionById = (id: string) => actions.find((a) => a.id === id)!;

const confirmations = allOfType<ConfirmationRequested>("action.confirmation_requested");
export const confirmationHold = confirmations.find(
  (c) => c.action_id === "act_hold_1003",
)!;

export const confirmationPassenger = confirmations.find((c) => c.action_id === "act_passenger_message")!;
export const confirmationMainCourante = confirmations.find((c) => c.action_id === "act_main_courante_event")!;

const stepLines = lines.filter((l) => l.type === "action.step");
export function stepsOf(actionId: string): string[] {
  return stepLines
    .filter((l) => (l.data as { action_id: string }).action_id === actionId)
    .map((l) => (l.data as { label: string }).label);
}

// ------------------------------------------------------- display-state copies
// The mock freezes a plausible cockpit moment: call 1022 shown active on the
// radio card while its transcript stays in the feed, call 1015 still ringing.

export const call1022: Call = { ...call1022raw, status: "active" };
export const call1015: Call = { ...call1015raw, status: "ringing" };

const passengerRaw = actionById("act_passenger_message");
const partialRaw = actionById("act_partial_terminus_t2");
const holdRaw = actionById("act_hold_1003");
const supervisorRaw = actionById("act_call_supervisor");

export const actionPassenger: Action = { ...passengerRaw, status: "proposed" };
export const actionPartial: Action = {
  ...partialRaw,
  status: "running",
  live_url: "https://example.com/agent-view/act_partial_terminus_t2",
};
export const actionMainCourante: Action = {
  ...actionById("act_main_courante_event"),
  status: "proposed",
};
export const actionPassengerAwaiting: Action = { ...passengerRaw, status: "awaiting_confirmation" };
export const actionMainCouranteAwaiting: Action = { ...actionById("act_main_courante_event"), status: "awaiting_confirmation" };
export const actionHold: Action = {
  ...holdRaw,
  status: "awaiting_confirmation",
  live_url: "https://example.com/agent-view/act_hold_1003",
};
export const actionSupervisor: Action = {
  ...supervisorRaw,
  status: "done",
  verified: true,
};

export const partialSteps = stepsOf("act_partial_terminus_t2").slice(0, 6);
export const holdSteps = stepsOf("act_hold_1003").slice(0, 7);

// ---------------------------------------------------------------- more scenario data

export const blockCleared = firstOfType<BlockCleared>("block.cleared");
export const recap = firstOfType<Recap>("recap");
export const actionCancelPass: Action = { ...actionById("act_cancel_pass_1015"), status: "proposed" };

// Contract v1.1 dropped context.linkup, so the scenario has none. Hand-written from the v1 example.
export const replacementRoutes: LinkupContext = {
  title: "Replacement routes République - Dijon Valmy",
  routes: [
    { line: "Replacement bus", from_stop: "République", to_stop: "Dijon Valmy", advice: "Serves the T2 stops between République and Valmy, about every 10 minutes." },
    { line: "T2", from_stop: "Chenôve Centre", to_stop: "République", advice: "Trams keep running on the southern section and turn back at République." },
  ],
  sources: [{ title: "Emirates Mobilités - Traffic info", url: "https://www.emirates-mobilites.example/bus-tram/infos-trafic" }],
  passenger_message: "T2 interrupted between République and Dijon Valmy. Replacement buses run every 10 minutes.",
};

// ----------------------------------------------------------- view data for the cards

export const procedureFacts = [
  "About 80 passengers",
  "No injuries",
  "Doors closed",
  "Reset failed",
  "Section REP-DRA V1 occupied",
];

const ANSWERS = ["REP-DRA V1", "80 passengers", "None", "Closed", "Failed"];
export const driverQuestionsNone = procedure.questions.map((question) => ({ question, answered: false }));
export const driverQuestionsPartial = procedure.questions.map((question, i) => ({
  question,
  answered: i < 4,
  answer: i < 4 ? ANSWERS[i] : undefined,
}));
export const driverQuestionsAll = procedure.questions.map((question, i) => ({ question, answered: true, answer: ANSWERS[i] }));

export const alertPositions = [
  { vehicle: "1015", where: "stopped at the République signal, waiting for clearance" },
  { vehicle: "1022", where: "immobilised in REP-DRA V1 with about 80 passengers" },
];

export const answerText =
  "Per the procedure “Tram broken down on the line”: never authorise a tram into the occupied section.";
export const answerReference = "Tram broken down on the line · step 7";

export const closureHandover =
  "Tram 1022 towed to the depot. T2 back to normal between République and Valmy at 19:05. Pass order for 1015 cancelled.";
