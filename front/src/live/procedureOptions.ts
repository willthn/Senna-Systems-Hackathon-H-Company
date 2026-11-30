// Front-side adapter for the "Other procedure" dropdown of the suggestion popup.
//
// The alternatives come from `Procedure.alternatives` (each with its own 0-100 score); when the back sends
// none, a fixed list stands in (the procedures in procedures/ plus the likely ones for a PCC), unscored.
// There is no "choose this procedure" command in the contract: picking one sends `procedure.change`.
import type { Procedure } from "@contrat/types";

export interface ProcedureOption {
  procedure_id: string;
  title: string;
  /** 0-100, how well this other procedure fits the call so far; absent for the fixed fallback list. */
  confidence?: number;
}

/** Fallback list. The two first ones exist in procedures/. */
const FALLBACK: ProcedureOption[] = [
  { procedure_id: "proc_tram_breakdown", title: "Tram broken down on the line" },
  { procedure_id: "proc_signal_pass_request", title: "Request to pass a closed signal" },
  { procedure_id: "proc_passenger_incident", title: "Passenger incident on board" },
  { procedure_id: "proc_power_outage", title: "Power outage on the line" },
  { procedure_id: "proc_obstacle_on_track", title: "Obstacle on the track" },
];

/** The 3 or 4 other procedures offered in the dropdown, never the proposed one, best score first. */
export function alternativeProcedures(procedure: Procedure): ProcedureOption[] {
  const given = procedure.alternatives;
  const list: ProcedureOption[] = given && given.length > 0 ? [...given].sort((a, b) => b.confidence - a.confidence) : FALLBACK;
  return list
    .filter((p) => p.procedure_id !== procedure.procedure_id && p.title !== procedure.title)
    .slice(0, 4);
}

// ---------------------------------------------------------------------------------------------------------
// Short names of the procedure steps, for the checklist (plan card in the thread, Environment column).
// Display only: the step texts stay as the back sends them (derive.ts matches the long texts), the full text
// shows as a tooltip.

const SHORT_STEPS: [RegExp, string][] = [
  [/^tell the driver|stay on board/i, "Driver stays on board"],
  [/^never\b/i, "No tram into the section"],
  [/\bhold\b/i, "Hold the next tram"],
  [/partial termin/i, "Set partial terminus"],
  [/passenger/i, "Inform passengers"],
  [/main courante/i, "Log in the main courante"],
  [/supervisor/i, "Send the supervisor"],
];

/** "Hold the next tram behind at the next stop ahead of it" -> "Hold the next tram". Unknown steps: first words. */
export function shortStep(label: string): string {
  const known = SHORT_STEPS.find(([re]) => re.test(label));
  if (known) return known[1];
  const words = label.replace(/[.,;:!?]/g, "").split(/\s+/).filter(Boolean);
  return words.slice(0, 4).join(" ") + (words.length > 4 ? "…" : "");
}
