// Pure helpers that turn the cockpit store into what the call column shows.
import commonRaw from "@contrat/donnees-communes.json?raw";
import type { Call, Event as SennaEvent, Speaker, State, Turn, Ts } from "@contrat/types";
import type { TimelineItem } from "../ui";

// ------------------------------------------------------------ time helpers

export function tsSeconds(ts: Ts): number {
  const [h = 0, m = 0, s = 0] = ts.split(":").map(Number);
  return h * 3600 + m * 60 + s;
}

export function formatDuration(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  const mm = String(Math.floor(s / 60)).padStart(2, "0");
  const ss = String(s % 60).padStart(2, "0");
  return `${mm}:${ss}`;
}

// ------------------------------------------------------- call life events

export interface CallTimes {
  activeTs: Ts | null; // first call.updated with status active
  endedTs: Ts | null; // call.updated with status ended
  maxTurn: number | null; // furthest current_turn reached
}

export function callTimes(events: SennaEvent[]): Record<string, CallTimes> {
  const out: Record<string, CallTimes> = {};
  for (const e of events) {
    if (e.type !== "call.updated") continue;
    const t = (out[e.data.call_id] ??= { activeTs: null, endedTs: null, maxTurn: null });
    if (e.data.status === "active" && t.activeTs === null) t.activeTs = e.ts;
    if (e.data.status === "ended" && t.endedTs === null) t.endedTs = e.ts;
    if (e.data.current_turn !== null) {
      t.maxTurn = Math.max(t.maxTurn ?? -1, e.data.current_turn);
    }
  }
  return out;
}

// --------------------------------------------------- which card goes where

export interface CallLayout {
  focus: Call | null; // the big card
  ringing: Call[]; // compact ringing cards stacked above it
}

export function layoutCalls(calls: Call[]): CallLayout {
  const live = calls.filter((c) => c.status !== "ended");
  const active = [...live].reverse().find((c) => c.status === "active");
  const ringingOut = [...live].reverse().find(
    (c) => c.status === "ringing" && c.direction === "outbound",
  );
  const ringingIn = live.filter((c) => c.status === "ringing" && c.direction === "inbound");

  const focus =
    active ?? ringingOut ?? ringingIn[0] ?? (calls.length > 0 ? calls[calls.length - 1] : null);
  return {
    focus,
    ringing: ringingIn.filter((c) => c !== focus),
  };
}

// ------------------------------------------------------- vehicle line info

interface CommonLine {
  sens_aller: string; // "CHE -> VLM"
  arrets: { code: string; nom: string }[];
}
interface CommonVehicle {
  parc: string;
  ligne: string;
  sens: string; // "A" | "R"
}
interface Common {
  lignes: Record<string, CommonLine>;
  rames: CommonVehicle[];
}

const common: Common | null = (() => {
  try {
    return JSON.parse(commonRaw) as Common;
  } catch {
    return null;
  }
})();

export interface LineInfo {
  line: "T1" | "T2";
  destination: string | null;
}

export function lineOf(vehicle: string): LineInfo | null {
  const rame = common?.rames.find((r) => r.parc === vehicle);
  if (!rame || (rame.ligne !== "T1" && rame.ligne !== "T2")) return null;
  const line = common?.lignes[rame.ligne];
  const [from, to] = (line?.sens_aller ?? "").split("->").map((s) => s.trim());
  const code = rame.sens === "R" ? from : to;
  const destination = line?.arrets.find((a) => a.code === code)?.nom ?? null;
  return { line: rame.ligne, destination };
}

// --------------------------------------------------------------- titles

export function callTitle(call: Call): string {
  return call.role === "supervisor" ? call.caller : `Tram ${call.vehicle}`;
}

export function callSectionLabel(call: Call): string {
  if (call.role === "supervisor") return `Field supervisor · ${call.caller}`;
  if (call.direction === "outbound") return `Recall · tram ${call.vehicle} · ${call.caller}`;
  return `Tram ${call.vehicle} · ${call.caller}`;
}

// ------------------------------------------------------------ feed turns

export function isRemote(speaker: Speaker): boolean {
  return speaker !== "controller";
}

/**
 * An inbound call the regulator declined while it rang: it ended without ever being active,
 * so no turn was played or transcribed. After a reload the event log is empty, so the
 * transcripts stored on the controller turns are the second witness.
 */
export function isDeclined(call: Call, times: CallTimes | undefined): boolean {
  if (call.status !== "ended" || call.direction !== "inbound") return false;
  if (times && (times.activeTs !== null || times.maxTurn !== null)) return false;
  return !call.turns.some((t) => t.transcript);
}

/** Turns already spoken (fully shown), plus the index of the turn in progress. */
export function spokenTurns(
  call: Call,
  currentTurn: number | null | undefined,
  times: CallTimes | undefined,
): { done: Turn[]; current: Turn | null } {
  if (call.status === "ringing") return { done: [], current: null };
  if (call.status === "ended") {
    if (isDeclined(call, times)) return { done: [], current: null };
    const last = times?.maxTurn ?? call.turns.length - 1;
    return { done: call.turns.filter((t) => t.index <= last), current: null };
  }
  const cur = currentTurn ?? 0;
  return {
    done: call.turns.filter((t) => t.index < cur),
    current: call.turns.find((t) => t.index === cur) ?? null,
  };
}

/** Rough speaking time for a scripted line, used when its audio is missing. */
export function estimateMs(text: string): number {
  return Math.min(9000, Math.max(1400, text.length * 62));
}

// ---------------------------------------------------- orchestration timeline
// Not rendered for now (Achille, 2026-11-07): kept for a later version of the cockpit.

interface Stage {
  label: string;
  ongoing: boolean;
  at: number; // seconds on the SAEIV clock, for ordering
}

function firstTs(events: SennaEvent[], match: (e: SennaEvent) => boolean): number | null {
  const hit = events.find(match);
  return hit ? tsSeconds(hit.ts) : null;
}

/** Last three stages of the incident, oldest first, built from state (+ event times). */
export function orchestration(state: State, events: SennaEvent[]): TimelineItem[] {
  const stages: Stage[] = [];
  let order = 0;
  const push = (label: string, ongoing: boolean, at: number | null) => {
    order += 1;
    stages.push({ label, ongoing, at: at ?? order / 1000 + 1e6 });
  };

  if (state.incident) {
    push(`Tram ${state.incident.vehicle} incident`, false, firstTs(events, (e) => e.type === "incident.detected"));
  }
  for (const call of state.calls) {
    const label =
      call.role === "supervisor"
        ? `Call with ${call.caller}`
        : call.direction === "outbound"
          ? `Recall tram ${call.vehicle}`
          : `Call with tram ${call.vehicle}`;
    push(
      label,
      call.status !== "ended",
      firstTs(events, (e) => (e.type === "call.inbound" || e.type === "call.outbound") && e.data.id === call.id),
    );
  }
  if (state.procedure) {
    const confirmed = state.procedure.status === "confirmed";
    push(
      confirmed ? "Procedure confirmed" : "Procedure to confirm",
      !confirmed,
      firstTs(events, (e) => e.type === "procedure.proposed"),
    );
  }
  if (state.block) {
    const active = state.block.status === "active";
    push(
      active ? `Dangerous order blocked · tram ${state.block.vehicle}` : `Tram ${state.block.vehicle} stopped, block cleared`,
      active,
      firstTs(events, (e) => e.type === "block.alert"),
    );
  }
  if (state.recap) push("Incident closed", false, firstTs(events, (e) => e.type === "recap"));

  stages.sort((a, b) => a.at - b.at);
  const shown = stages.slice(-3);
  const lastOngoing = shown.map((s) => s.ongoing).lastIndexOf(true);
  const lastDone = shown.map((s, i) => !s.ongoing || i !== lastOngoing).lastIndexOf(true);
  return shown.map((s, i) => ({
    label: s.label,
    state: i === lastOngoing ? "current" : i === lastDone || s.ongoing ? "done" : "past",
  }));
}
