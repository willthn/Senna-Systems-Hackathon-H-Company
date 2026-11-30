// Plain-English wording for what an agent does, and the flow of nodes drawn from its steps.
// Presentation only: the raw `Action.steps` / `Action.thoughts` are untouched and stay available behind an
// expander. The tool's own French labels (menus, fields, buttons) are kept, in quotes, because that is what
// the regulator sees on the tool.
import type { Action } from "@contrat/types";

const clip = (t: string, max: number) => (t.length <= max ? t : `${t.slice(0, max - 1).trimEnd()}…`);

/** "1003 - T204" -> "1003", "GOD - Godrans Les Halles" -> "Godrans Les Halles". */
function plainValue(v: string): string {
  return v.replace(/^(\d{3,4}) - [A-Z]\d+$/, "$1").replace(/^[A-Z]{2,5} - (?=\p{Lu})/u, "");
}

export const PLACE: Record<Action["target"], string> = {
  saeiv: "the SAEIV",
  siv: "the SIV",
  main_courante: "the main courante",
  passation: "the handover sheet",
  call: "the line",
};

/** One step of the agent, as short as it can be said ("Select '1003 - T204' in 'Rame'" -> "Pick 1003 in “Rame”"). */
export function plainStep(raw: string): string {
  const s = raw.trim();
  let m: RegExpExecArray | null;
  if ((m = /^Open (SAEIV|SIV)/i.exec(s))) return `Open the ${m[1].toUpperCase()}`;
  if (/^Open the main courante/i.test(s)) return "Open the main courante";
  if (/^Log in to the main courante/i.test(s)) return "Sign in to the main courante";
  if (/^Request confirmation/i.test(s)) return "Ask you to confirm";
  if ((m = /^Click '([^']+)' menu/i.exec(s))) return `Open the “${m[1]}” menu`;
  if ((m = /^Click '([^']+)'(?: again)?$/i.exec(s))) {
    return /…|\.\.\.$/.test(m[1]) ? `Open “${m[1]}”` : `Press “${m[1]}”`;
  }
  if ((m = /^Select '([^']+)' in '([^']+)'/i.exec(s))) return `Pick ${plainValue(m[1])} in “${m[2]}”`;
  if ((m = /^Type (.+?) in '([^']+)'/i.exec(s))) return `Type ${clip(plainValue(m[1].replace(/^'|'$/g, "")), 28)} in “${m[2]}”`;
  if (/^Type the passenger message/i.test(s)) return "Write the passenger message";
  if (/^Tick/i.test(s)) return "Tick the options";
  if (/^Fill in/i.test(s)) return "Fill in the form";
  if (/^Check/i.test(s)) return "Check what the tool filled in";
  if (/^Select '([^']+)' and/i.test(s)) return "Choose the category";
  return clip(s, 56);
}

/** First sentence of the agent's thought, jargon removed, at most ~120 characters. */
export function plainThought(raw: string): { text: string; cut: boolean } {
  const t = raw
    .replace(/`/g, "")
    .replace(/\brequest_confirmation\b/gi, "ask you to confirm")
    .replace(/\bthe (?:dialog|modal|popup)\b/gi, "the form")
    .replace(/\s+/g, " ")
    .trim();
  const m = /^(.{12,}?[.!?])(\s|$)/.exec(t);
  const first = m ? m[1] : t;
  const text = clip(first, 120);
  return { text, cut: text.length < t.length };
}

// ------------------------------------------------------------------------------ the flow

export type FlowState = "done" | "now" | "next";
export type FlowKind = "root" | "step" | "you";

export interface FlowNode {
  key: string;
  kind: FlowKind;
  label: string;
  /** Small grey line under the label ("4 fields"). */
  meta?: string;
  state: FlowState;
}

type Phase = "open" | "find" | "fill" | "confirm" | "press";

function phaseOf(step: string, seenConfirm: boolean): Phase {
  if (/^Request confirmation/i.test(step)) return "confirm";
  if (/^(Open|Log in)/i.test(step)) return "open";
  if (/^Click '/i.test(step)) {
    if (seenConfirm) return "press";
    return /menu|…|\.\.\./i.test(step) ? "find" : "fill";
  }
  return "fill";
}

/** Walks the steps and the action's status and returns the nodes of the little vertical flow. */
export function flowOf(a: Action): FlowNode[] {
  const nodes: FlowNode[] = [];
  const finished = a.status === "done" || a.status === "stopped" || a.status === "rejected" || a.status === "failed";
  const running = a.status === "running" || a.status === "approved";

  nodes.push({ key: "root", kind: "root", label: "Asked by Senna", state: "done" });

  type Group = { phase: Phase; steps: string[]; first: number };
  const groups: Group[] = [];
  let seenConfirm = false;
  a.steps.forEach((step, i) => {
    const phase = phaseOf(step, seenConfirm);
    if (phase === "confirm") seenConfirm = true;
    const last = groups[groups.length - 1];
    if (last && last.phase === phase && phase !== "confirm" && phase !== "press") last.steps.push(step);
    else groups.push({ phase, steps: [step], first: i });
  });

  groups.forEach((g, gi) => {
    const isLast = gi === groups.length - 1;
    const base = { key: `g${g.first}`, state: (isLast && running ? "now" : "done") as FlowState };
    switch (g.phase) {
      case "open":
        nodes.push({ ...base, kind: "step", label: plainStep(g.steps[g.steps.length - 1]) });
        break;
      case "find":
        nodes.push({ ...base, kind: "step", label: "Find the right screen" });
        break;
      case "fill":
        nodes.push({ ...base, kind: "step", label: "Fill in the form", meta: g.steps.length > 1 ? `${g.steps.length} steps` : undefined });
        break;
      case "confirm": {
        const waiting = isLast && a.status === "awaiting_confirmation";
        const refused = isLast && a.status === "rejected";
        nodes.push({
          ...base,
          kind: "you",
          state: waiting ? "now" : "done",
          label: waiting ? "Waiting for your answer" : refused ? "Refused by you" : "Confirmed by you",
        });
        break;
      }
      case "press":
        nodes.push({ ...base, kind: "step", label: plainStep(g.steps[g.steps.length - 1]) });
        break;
    }
  });

  // What is still ahead, so the flow reads as a whole (only while the agent has not finished).
  if (!finished) {
    if (a.status === "awaiting_confirmation") {
      nodes.push({ key: "n-press", kind: "step", label: `Press “${finalLabel(a) ?? "OK"}” in ${PLACE[a.target]}`, state: "next" });
      nodes.push({ key: "n-check", kind: "step", label: "Check the result", state: "next" });
    } else if (groups.length > 0 && !groups.some((g) => g.phase === "confirm")) {
      nodes.push({ key: "n-you", kind: "you", label: "Ask you to confirm", state: "next" });
    }
  } else if (a.status === "done") {
    nodes.push({
      key: "n-check",
      kind: "step",
      label: a.verified === true ? "Result checked in the tool" : a.verified === false ? "Result not confirmed" : "Done",
      state: "done",
    });
  }
  return nodes;
}

/** The button the agent presses last ("final click on Valider", else the instruction's last quoted click). */
export function finalLabel(a: Action): string | null {
  for (const t of [...(a.thoughts ?? [])].reverse()) {
    const m = /final click on ['"“‘]?([^'"”’.,]+)/i.exec(t.text);
    if (m) return m[1].trim();
  }
  const only = /click '([^']+)' only once/i.exec(a.instruction);
  if (only) return only[1];
  const first = /\bclick '([^']+)'/i.exec(a.instruction);
  return first ? first[1] : null;
}
