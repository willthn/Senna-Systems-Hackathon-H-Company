// What the back says about an H agent's screen: one screenshot per step ("frames"), each with
// the action the agent took ON that screen. Not part of contrat/ (HTTP only, not an event):
//   GET {BACK_URL}/api/actions/{action_id}/frames
import type { ActionTarget } from "@contrat/types";
import { TARGET_LABEL } from "./labels";

/** The tool's name as the Agent tabs show it (display only: "Main Courante" with a capital C). */
export const dockName = (t: ActionTarget): string => (t === "main_courante" ? "Main Courante" : TARGET_LABEL[t]);

export type NextActionKind = "click" | "type" | "scroll" | "wait" | "open" | "key" | "answer" | "other";

export interface AgentNextAction {
  kind: NextActionKind;
  /** Readable caption of the step, "Click 'Régulation' menu". */
  label: string;
  /** Normalised 0..1 position of what the agent clicked or typed in, on this frame. */
  x: number | null;
  y: number | null;
}

export interface AgentFrame {
  index: number;
  /** Absolute URL of the PNG. */
  url: string;
  ts: string;
  /** Null on the last frame until the agent's next step arrives. */
  next_action: AgentNextAction | null;
}

/** "waiting": approved, queued behind another agent on the same software (its session has not started). */
export type DockPhase = "waiting" | "running" | "awaiting" | "done" | "failed" | "stopped";

/** One agent as the dock and the player see it. */
export interface DockItem {
  id: string;
  target: ActionTarget;
  title: string;
  phase: DockPhase;
  verified: boolean | null;
  frames: AgentFrame[];
  /** Steps taken so far (action.steps.length). */
  stepCount: number;
  /** Latest step as the back words it, shown while the last frame has no caption yet. */
  lastStep: string | null;
  liveUrl: string | null;
}

/** Shown in the black frame of an agent that has no screenshot yet. One place to change the wording. */
export const STANDBY_TEXT = "Standing by for the agent's first move…";

/** The back's step budget (docs/PROJECT-PLAN.md: max_steps = 15). */
export const MAX_STEPS = 15;

/** One colour per software, so a card is recognised at a glance. */
export const TARGET_COLOR: Record<ActionTarget, string> = {
  saeiv: "#2C8BA6",
  siv: "#5BAE3C",
  main_courante: "#E8A53A",
  passation: "#7C6BC4",
  call: "#A3A3A0",
};

export const isLivePhase = (p: DockPhase) => p === "running" || p === "awaiting";
/** In the dock as a card while it is queued or working. */
export const isActivePhase = (p: DockPhase) => p === "waiting" || isLivePhase(p);

export const hasPoint = (n: AgentNextAction | null | undefined): n is AgentNextAction & { x: number; y: number } =>
  n != null && typeof n.x === "number" && typeof n.y === "number" && ["click", "type", "scroll"].includes(n.kind);

/** Caption of the frame at hand: its step, else the latest step, else a neutral line. */
export function captionOf(item: DockItem, frame: AgentFrame | undefined): string {
  if (frame?.next_action?.label) return frame.next_action.label;
  if (item.phase === "waiting") return `Waiting for the ${dockName(item.target)} to be free`;
  if (item.frames.length === 0 && item.stepCount === 0 && isLivePhase(item.phase)) return "Starting the browser…";
  if (item.phase === "done") return item.verified === true ? "Done and verified" : "Done";
  if (item.phase === "failed") return "The agent could not finish";
  if (item.phase === "stopped") return "Stopped";
  return item.lastStep ?? "Looking at the screen…";
}

/** Short status for the card header: [dot tone, text]. */
export function statusOf(item: DockItem): { tone: "live" | "wait" | "ok" | "bad" | "idle"; text: string } {
  switch (item.phase) {
    case "waiting":
      return { tone: "idle", text: "Waiting" };
    case "running":
      return { tone: "live", text: "LIVE" };
    case "awaiting":
      return { tone: "wait", text: "Waiting for you" };
    case "done":
      return { tone: "ok", text: item.verified === true ? "Verified" : "Done" };
    case "failed":
      return { tone: "bad", text: "Failed" };
    default:
      return { tone: "idle", text: "Stopped" };
  }
}

// ---------------------------------------------------------------- one card per software

/** All the agent sessions of one software (SAEIV: hold, partial terminus, cancel...), shown as ONE card. */
export interface DockGroup {
  target: ActionTarget;
  /** In the order the agents started. */
  sessions: DockItem[];
  /** The session the card shows. */
  selected: DockItem;
  /**
   * The session whose screenshots the card draws: `selected` when it has some, else the newest other session
   * that has (the screen never goes back to "standing by" while the tool has a picture to show).
   */
  shotFrom: DockItem;
}

/** Short name of a session for the card's selector ("Hold", "Terminus", "Cancel"), never a raw id. */
export function sessionLabel(item: Pick<DockItem, "title">): string {
  const t = item.title;
  if (/\bhold\b|retenue/i.test(t)) return "Hold";
  if (/partial termin|terminus|termini/i.test(t)) return "Terminus";
  if (/\bcancel|annul/i.test(t)) return "Cancel";
  if (/message|passenger/i.test(t)) return "Message";
  if (/\blog\b|event|courante/i.test(t)) return "Log";
  const word = t.trim().split(/\s+/)[0] ?? "";
  const short = word.length > 12 ? `${word.slice(0, 11)}…` : word;
  return short.charAt(0).toUpperCase() + short.slice(1);
}

const isRunningPhase = (p: DockPhase) => p === "running" || p === "awaiting";

/**
 * The session a card shows when the user has not picked one: the newest one that is working and already has
 * a screenshot, else the newest one with a screenshot (the most recent page with an image), else the newest
 * one that is working, else queued, else the newest one.
 */
export function autoSelected(sessions: DockItem[]): DockItem {
  for (let i = sessions.length - 1; i >= 0; i -= 1) if (isRunningPhase(sessions[i].phase) && sessions[i].frames.length > 0) return sessions[i];
  for (let i = sessions.length - 1; i >= 0; i -= 1) if (sessions[i].frames.length > 0) return sessions[i];
  for (let i = sessions.length - 1; i >= 0; i -= 1) if (isRunningPhase(sessions[i].phase)) return sessions[i];
  for (let i = sessions.length - 1; i >= 0; i -= 1) if (sessions[i].phase === "waiting") return sessions[i];
  return sessions[sessions.length - 1];
}

/**
 * One group per software, in the order the first agent of each started. `picks` is the user's choice
 * per software (an item id); it holds as long as that session is still there.
 */
export function groupByTarget(items: DockItem[], picks: Partial<Record<ActionTarget, string>> = {}): DockGroup[] {
  const order: ActionTarget[] = [];
  const by = new Map<ActionTarget, DockItem[]>();
  for (const it of items) {
    if (!by.has(it.target)) {
      by.set(it.target, []);
      order.push(it.target);
    }
    by.get(it.target)?.push(it);
  }
  return order.map((target) => {
    const sessions = by.get(target) as DockItem[];
    const picked = sessions.find((s) => s.id === picks[target]);
    const selected = picked ?? autoSelected(sessions);
    const shotFrom =
      selected.frames.length > 0 ? selected : ([...sessions].reverse().find((x) => x.frames.length > 0) ?? selected);
    return { target, sessions, selected, shotFrom };
  });
}
