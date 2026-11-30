import type { EventType } from "@contrat/types";

export const PANEL_EVENTS = {
  call: [
    "state.full",
    "call.inbound",
    "call.outbound",
    "call.updated",
    "call.transcript",
  ],
  thread: [
    "state.full",
    "incident.detected",
    "procedure.proposed",
    "procedure.confirmed",
    "context.linkup",
    "block.alert",
    "block.cleared",
  ],
  actions: [
    "state.full",
    "action.proposed",
    "action.updated",
    "action.step",
    "action.confirmation_requested",
    "block.alert",
    "block.cleared",
    "recap",
  ],
} satisfies Record<string, EventType[]>;
