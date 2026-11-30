// Where one action sits in the validation chain, so its card can be emphasised (highlight only: behaviour and
// timing never depend on it).
//   next    : the first human-validated action waiting for the regulator's Yes (dark card)
//   waiting : another human-validated action waiting, behind the next one (greyed, still clickable)
//   auto    : Senna validates this one by itself (auto_confirm_s): not part of the chain
//   none    : the action is not waiting for a validation
// "Chronological" = the order the validation requests arrived (the store keeps `confirmations` in arrival
// order); a waiting action whose request has not been seen yet comes after them, in the order of the actions.
import type { Action } from "@contrat/types";
import { useCockpit, type CockpitState } from "../bus";
import { autoConfirmS } from "./ConfirmCard";

export type ChainRole = "next" | "waiting" | "auto" | "none";

/** The human-validated actions waiting for a Yes, oldest request first. */
export function waitingChain(s: Pick<CockpitState, "state" | "confirmations">): string[] {
  const awaiting = new Set(s.state.actions.filter((a) => a.status === "awaiting_confirmation").map((a) => a.id));
  const human = (id: string) => autoConfirmS(s.confirmations[id]) === null;
  const seen = Object.keys(s.confirmations).filter((id) => awaiting.has(id));
  const unseen = s.state.actions.filter((a) => awaiting.has(a.id) && !(a.id in s.confirmations)).map((a) => a.id);
  return [...seen, ...unseen].filter(human);
}

export function chainRole(s: Pick<CockpitState, "state" | "confirmations">, actionId: string): ChainRole {
  const action = s.state.actions.find((a) => a.id === actionId);
  if (!action || action.status !== "awaiting_confirmation") return "none";
  if (autoConfirmS(s.confirmations[actionId]) !== null) return "auto";
  return waitingChain(s)[0] === actionId ? "next" : "waiting";
}

export function useChainState(actionId: string): ChainRole {
  return useCockpit((s) => chainRole(s, actionId));
}

const TOOL_OF: Partial<Record<Action["target"], "saeiv" | "siv" | "main_courante">> = { saeiv: "saeiv", siv: "siv", main_courante: "main_courante" };

/** Tells the Agent tabs panel (LiveDock) to bring this action's tool to the front: the regulator just said Yes,
 * or Senna just started validating by itself. Nothing else listens to this, nothing waits for it. */
const lastAnnounce = new Map<string, number>();
/** One announcement per answer: the click on Yes announces at once (the flight takes off from the button), and the
 * status change that follows it must not announce again. */
const ANNOUNCE_GAP_MS = 10_000;

export function announceFocusTool(action: Action): void {
  const tool = TOOL_OF[action.target];
  if (!tool) return;
  const now = Date.now();
  if (now - (lastAnnounce.get(action.id) ?? -Infinity) < ANNOUNCE_GAP_MS) return;
  lastAnnounce.set(action.id, now);
  window.dispatchEvent(new CustomEvent("senna:focus-tool", { detail: { tool, actionId: action.id } }));
}
