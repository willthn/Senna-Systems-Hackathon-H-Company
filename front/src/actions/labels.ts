import type { Action, ActionTarget, Event as SennaEvent } from "@contrat/types";

export const TARGET_LABEL: Record<ActionTarget, string> = {
  saeiv: "SAEIV",
  siv: "SIV",
  main_courante: "Main courante",
  passation: "Passation",
  call: "Call",
};

/** Where the result is checked, used in "Verified in …". */
export const TARGET_PLACE: Record<ActionTarget, string> = {
  saeiv: "SAEIV",
  siv: "SIV",
  main_courante: "main courante",
  passation: "passation sheet",
  call: "call",
};

export function tsSeconds(ts: string): number {
  const [h = 0, m = 0, s = 0] = ts.split(":").map(Number);
  return h * 3600 + m * 60 + s;
}

export function formatDuration(totalSeconds: number): string {
  const s = Math.max(0, Math.round(totalSeconds));
  const m = Math.floor(s / 60);
  return `${m}:${String(s % 60).padStart(2, "0")}`;
}

export interface ActionTiming {
  start: string | null; // first "running" ts: the budget starts with the H session, not at approval
  end: string | null; // first terminal ts
}

const TERMINAL = new Set(["done", "failed", "stopped", "rejected"]);

/**
 * Start / end timestamps per action, read from the event log (SAEIV clock). A relaunch
 * (the back re-sends `action.proposed` for a stopped or failed action) starts a fresh timing.
 */
export function actionTimings(events: SennaEvent[]): Record<string, ActionTiming> {
  const out: Record<string, ActionTiming> = {};
  for (const e of events) {
    if (e.type === "action.proposed") {
      out[e.data.id] = { start: null, end: null };
      continue;
    }
    if (e.type !== "action.updated") continue;
    const d = e.data;
    const t = (out[d.action_id] ??= { start: null, end: null });
    if (d.status === "running" && t.start === null) t.start = e.ts;
    if (TERMINAL.has(d.status) && t.end === null) t.end = e.ts;
  }
  return out;
}

export function isActive(a: Action): boolean {
  return a.status === "approved" || a.status === "running" || a.status === "awaiting_confirmation";
}

/** Display order: what needs the regulator first, settled work last. */
const ORDER: Record<Action["status"], number> = {
  awaiting_confirmation: 0,
  proposed: 1,
  approved: 2,
  running: 2,
  failed: 3,
  done: 4,
  stopped: 5,
  rejected: 5,
};

export function sortActions(actions: Action[]): Action[] {
  return actions
    .map((a, i) => ({ a, i }))
    .sort((x, y) => ORDER[x.a.status] - ORDER[y.a.status] || x.i - y.i)
    .map(({ a }) => a);
}
