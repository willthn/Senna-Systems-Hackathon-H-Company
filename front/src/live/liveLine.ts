// The ONE line under a working row of the thread: what the agent is doing right now, in plain English, so the
// person never waits blindly ("Filling in the form…", "Waiting for the SAEIV to answer…"); when the action ends it
// says the short result ("Hold set ✓"). Presentation only: read from Action.steps / Action.thoughts through the
// mappers of plainSteps.ts. Never more than one short line (the row clips it with an ellipsis).
import type { Action } from "@contrat/types";
import { confirmView, type ConfirmKind } from "./confirmTemplates";
import { PLACE, plainStep } from "./plainSteps";

const GERUND: [RegExp, string][] = [
  [/^Open /, "Opening "],
  [/^Sign in/, "Signing in"],
  [/^Press /, "Pressing "],
  [/^Pick /, "Picking "],
  [/^Type /, "Typing "],
  [/^Write /, "Writing "],
  [/^Tick /, "Ticking "],
  [/^Fill in/, "Filling in"],
  [/^Check /, "Checking "],
  [/^Choose /, "Choosing "],
  [/^Find /, "Finding "],
];

/** "Pick 1003 in “Rame”" -> "Picking 1003 in “Rame”…". Anything unknown keeps its words and gets the dots. */
function ongoing(step: string): string {
  const s = plainStep(step);
  if (/^Ask you to confirm/.test(s)) return "Asking you to confirm…";
  for (const [re, g] of GERUND) if (re.test(s)) return `${s.replace(re, g)}…`;
  return /[….?!]$/.test(s) ? s : `${s}…`;
}

const DONE: Record<ConfirmKind, string> = {
  hold: "Hold set",
  terminus: "Partial terminus set",
  cancel: "Order cancelled",
  message: "Message sent",
  log: "Event logged",
  broadcast: "Message broadcast",
  generic: "Finished",
};

/**
 * The line for this action. `thought` is the agent's newest English sentence (AgentBlock's lastWords), used only
 * when no step has been taken yet. `auto`: Senna checks the fields by itself.
 */
export function liveLine(a: Action, opts: { auto: boolean; thought?: string | null }): string {
  switch (a.status) {
    case "awaiting_confirmation":
      return opts.auto ? "Senna is checking the fields…" : "Waiting for your answer, below";
    case "approved":
      return `Waiting for ${PLACE[a.target]} to answer…`;
    case "running": {
      if (a.target === "call") return "The call is in progress…";
      const last = a.steps[a.steps.length - 1];
      if (last) return ongoing(last);
      return opts.thought ? opts.thought : `Waiting for ${PLACE[a.target]} to answer…`;
    }
    case "done": {
      const base = a.target === "call" ? "Call finished" : DONE[confirmView(a, a.fields).kind];
      if (a.verified === false) return `${base}, but not confirmed in ${PLACE[a.target]}`;
      return `${base} ✓`;
    }
    case "failed":
      return "The agent could not finish";
    case "stopped":
      return "Stopped before the end";
    case "rejected":
      return "You declined";
    default:
      return "";
  }
}
