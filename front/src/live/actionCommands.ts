// Local echo of the action commands just sent (front only, never sent): a button greys out
// until the back answers with a new status.
import { create } from "zustand";
import type { Action, ActionStatus } from "@contrat/types";
import { sendCommand } from "../bus";

interface SentState {
  /** action id -> the status and the number of steps it had when a command was sent for it. */
  sentAt: Record<string, { status: ActionStatus; steps: number }>;
}

export const useSentActions = create<SentState>()(() => ({ sentAt: {} }));


function mark(a: Action) {
  useSentActions.setState((s) => ({ sentAt: { ...s.sentAt, [a.id]: { status: a.status, steps: a.steps.length } } }));
}

/**
 * A button greys out until the back answers. An agent that needs two final clicks goes awaiting ->
 * running -> awaiting again, which the screen can miss: the step the agent adds in between also
 * counts as the answer, so the second click is never left disabled.
 */
export function isBusy(a: Action, sentAt: SentState["sentAt"]): boolean {
  const sent = sentAt[a.id];
  return sent !== undefined && sent.status === a.status && sent.steps === a.steps.length;
}

export const actionCommands = {
  approve(a: Action) {
    mark(a);
    void sendCommand("action.approve", { action_id: a.id });
  },
  reject(a: Action) {
    mark(a);
    void sendCommand("action.reject", { action_id: a.id });
  },
  stop(a: Action) {
    mark(a);
    void sendCommand("action.stop", { action_id: a.id });
  },
  confirmClick(a: Action, approved: boolean) {
    mark(a);
    void sendCommand("action.confirm_click", { action_id: a.id, approved });
  },
};
