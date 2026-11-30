// Which action card the mouse (or the keyboard focus) is on, so the Environment column can light up the
// procedure step it carries out. AgentBlock writes, EnvProcedure reads. Tiny on purpose.
import { create } from "zustand";
import type { Action } from "@contrat/types";
import { stepAction } from "../thread/derive";

interface HoverStepState {
  /** Id of the hovered / focused action, null when none. */
  actionId: string | null;
  set: (id: string) => void;
  /** Clears only if `id` is still the current one (a fast move from card to card must not wipe the new one). */
  clear: (id: string) => void;
}

export const useHoverStep = create<HoverStepState>((set) => ({
  actionId: null,
  set: (id) => set({ actionId: id }),
  clear: (id) => set((s) => (s.actionId === id ? { actionId: null } : s)),
}));

/**
 * Index of the procedure step an action carries out, or -1. The step -> action rules live in
 * thread/derive.ts (hold, partial terminus, passengers, main courante, supervisor); the one explicit
 * addition here is the cancel of a pass order, which serves the standing rule "Never authorise a tram into
 * the section".
 */
export function stepIndexOf(action: Action, stepLabels: string[]): number {
  const direct = stepLabels.findIndex((label) => stepAction(label, [action]) !== undefined);
  if (direct >= 0) return direct;
  if (action.id.startsWith("act_cancel") || /^cancel\b/i.test(action.title)) return stepLabels.findIndex((l) => /^never\b/i.test(l));
  return -1;
}
