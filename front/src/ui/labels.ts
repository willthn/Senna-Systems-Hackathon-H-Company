import type { ActionTarget } from "@contrat/types";

/** Small label of the software an action targets. */
export const TARGET_LABEL: Record<ActionTarget, string> = {
  saeiv: "SAEIV",
  siv: "SIV",
  main_courante: "Main courante",
  passation: "Shift handover",
  call: "Call",
};

/** Where an action result is checked, used in "Verified in …". */
export const TARGET_PLACE: Record<ActionTarget, string> = {
  saeiv: "SAEIV",
  siv: "SIV",
  main_courante: "main courante",
  passation: "shift handover sheet",
  call: "call",
};

/** 75 -> "1:15" */
export function formatClock(totalSeconds: number): string {
  const s = Math.max(0, Math.round(totalSeconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}
