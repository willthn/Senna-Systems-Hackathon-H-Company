// Pure, deterministic helpers for the incident thread: what has been heard in the call,
// which procedure questions are answered, how far each procedure step has got.
import type { Action, Block, Call, Incident, Procedure } from "@contrat/types";
import type { StepItem, StepState } from "../ui";

export interface Heard {
  /** What the driver/supervisor said so far (answers). */
  answers: string;
  /** What the controller said so far (instructions), final or partial transcripts. */
  controller: string;
}

const EMPTY_HEARD: Heard = { answers: "", controller: "" };

/** The call about the incident: same vehicle, first one received. */
export function incidentCall(calls: Call[], incident: Incident | null): Call | null {
  if (!incident) return null;
  return calls.find((c) => c.vehicle === incident.vehicle && c.direction === "inbound") ?? null;
}

/**
 * Text heard so far in a call. A turn counts as heard once the call reached it
 * (`current_turn` >= index) or the call ended. Driver turns are pre-recorded, so their
 * scripted text is what was said; controller turns use the Gladia transcript (final, then
 * the live partial for the turn being spoken).
 */
export function heardInCall(
  call: Call | null,
  currentTurn: number | null | undefined,
  partial: { index: number; text: string } | undefined,
): Heard {
  if (!call || call.status === "ringing") return EMPTY_HEARD;
  const reached = (index: number) =>
    call.status === "ended" || (currentTurn !== null && currentTurn !== undefined && index <= currentTurn);
  const answers: string[] = [];
  const controller: string[] = [];
  for (const turn of call.turns) {
    if (turn.speaker === "controller") {
      if (turn.transcript) controller.push(turn.transcript);
      else if (partial && partial.index === turn.index) controller.push(partial.text);
    } else if (reached(turn.index)) {
      answers.push(turn.text);
    }
  }
  return { answers: answers.join(" \n "), controller: controller.join(" \n ") };
}

// ------------------------------------------------------------------ questions

// Question topic -> what an answer to it sounds like. Tuned on the 1022 driver call,
// matched against driver turns only (the controller asking "Any injuries?" is not an answer).
const ANSWER_RULES: { topic: RegExp; answer: RegExp }[] = [
  { topic: /\bwhere\b|location|position/i, answer: /\bbetween\b|\bstuck\b|just after|\bat [A-Z]/ },
  { topic: /passenger/i, answer: /\d+\s+passengers?|passengers? (are|on board)/i },
  { topic: /injur/i, answer: /injur|hurt|wounded/i },
  { topic: /door/i, answer: /doors? (are )?(closed|open)/i },
  { topic: /reset|restart/i, answer: /reset|restart/i },
];

const STOPWORDS = new Set([
  "there", "where", "what", "which", "about", "board", "exactly", "been", "have", "does",
  "attempted", "should", "would", "could", "their", "these", "those",
]);

/** True when the question is answered in the heard driver text. */
export function isAnswered(question: string, heard: Heard): boolean {
  if (heard.answers.length === 0) return false;
  for (const rule of ANSWER_RULES) {
    if (rule.topic.test(question)) return rule.answer.test(heard.answers);
  }
  // Fallback for questions outside the scenario: any significant word of the question.
  const words = question.toLowerCase().match(/[a-zà-ÿ]{5,}/g) ?? [];
  const text = heard.answers.toLowerCase();
  return words.some((w) => !STOPWORDS.has(w) && text.includes(w));
}

// ---------------------------------------------------------------------- steps

function actionStepState(action: Action): StepState {
  switch (action.status) {
    case "proposed":
      return "pending";
    case "approved":
    case "running":
    case "awaiting_confirmation":
      return "current";
    case "done":
      return "done";
    default:
      return "failed";
  }
}

// Procedure step -> the action that carries it out.
const STEP_ACTIONS: { step: RegExp; action: (a: Action) => boolean }[] = [
  { step: /\bhold\b/i, action: (a) => a.target === "saeiv" && /\bhold\b/i.test(a.title) },
  { step: /partial termin/i, action: (a) => a.target === "saeiv" && /partial termin/i.test(a.title) },
  { step: /inform passengers|passenger/i, action: (a) => a.target === "siv" },
  { step: /main courante/i, action: (a) => a.target === "main_courante" },
  { step: /supervisor/i, action: (a) => a.target === "call" && /supervisor/i.test(a.title) },
];

/** The action that carries out a procedure step, if there is one. */
export function stepAction(label: string, actions: Action[]): Action | undefined {
  const rule = STEP_ACTIONS.find((r) => r.step.test(label));
  return rule ? actions.find(rule.action) : undefined;
}

export interface StepContext {
  procedure: Procedure;
  actions: Action[];
  block: Block | null;
  heard: Heard;
}

/**
 * Progress of each procedure step:
 * - "Tell the driver ..." is done once the controller said "stay on board" in the call;
 * - steps carried by an action follow that action (proposed = pending, running/awaiting =
 *   current, done = done, failed/rejected/stopped = failed);
 * - "Never authorise ..." is a standing rule: failed while a block is active (Senna caught
 *   a violation), done once the block is cleared, pending otherwise.
 */
export function procedureSteps({ procedure, actions, block, heard }: StepContext): StepItem[] {
  return procedure.steps.map((label) => {
    let state: StepState = "pending";
    if (/^tell the driver|stay on board/i.test(label)) {
      if (/stay on board/i.test(heard.controller)) state = "done";
    } else if (/^never\b/i.test(label)) {
      if (block) state = block.status === "active" ? "failed" : "done";
    } else {
      const rule = STEP_ACTIONS.find((r) => r.step.test(label));
      const action = rule ? actions.find(rule.action) : undefined;
      if (action) state = actionStepState(action);
    }
    return { label, state };
  });
}
