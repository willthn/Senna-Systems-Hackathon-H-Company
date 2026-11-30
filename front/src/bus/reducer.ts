import type {
  Action,
  Call,
  ConfirmationRequested,
  DecorsStatus,
  Event as SennaEvent,
  State,
  Ts,
} from "@contrat/types";

export interface CockpitState {
  state: State;
  clock: Ts | null;
  currentTurn: Record<string, number | null>;
  partialTranscripts: Record<string, { index: number; text: string }>;
  confirmations: Record<string, ConfirmationRequested>;
  blockResolution: string | null;
  decors: DecorsStatus | null;
  events: SennaEvent[];
}

export const emptyState: State = {
  incident: null,
  calls: [],
  procedure: null,
  linkup: null,
  actions: [],
  block: null,
  recap: null,
};

export const initialCockpit: CockpitState = {
  state: emptyState,
  clock: null,
  currentTurn: {},
  partialTranscripts: {},
  confirmations: {},
  blockResolution: null,
  decors: null,
  events: [],
};

function withCall(state: State, callId: string, fn: (call: Call) => Call): State | null {
  const index = state.calls.findIndex((c) => c.id === callId);
  if (index < 0) return null;
  const calls = state.calls.slice();
  calls[index] = fn(calls[index]);
  return { ...state, calls };
}

function withAction(state: State, actionId: string, fn: (action: Action) => Action): State | null {
  const index = state.actions.findIndex((a) => a.id === actionId);
  if (index < 0) return null;
  const actions = state.actions.slice();
  actions[index] = fn(actions[index]);
  return { ...state, actions };
}

function upsertCall(state: State, call: Call): State {
  const calls = state.calls.slice();
  const index = calls.findIndex((c) => c.id === call.id);
  if (index >= 0) calls[index] = call;
  else calls.push(call);
  return { ...state, calls };
}

function upsertAction(state: State, action: Action): State {
  const actions = state.actions.slice();
  const index = actions.findIndex((a) => a.id === action.id);
  if (index >= 0) actions[index] = action;
  else actions.push(action);
  return { ...state, actions };
}

export function reduce(s: CockpitState, e: SennaEvent): CockpitState {
  const base: CockpitState = { ...s, clock: e.ts, events: [...s.events, e] };

  switch (e.type) {
    case "state.full":
      return { ...initialCockpit, state: e.data, clock: e.ts, events: [e] };

    case "incident.detected":
      return { ...base, state: { ...s.state, incident: e.data } };

    case "call.inbound":
    case "call.outbound":
      return { ...base, state: upsertCall(s.state, e.data) };

    case "call.updated": {
      const d = e.data;
      const next = withCall(s.state, d.call_id, (call) => ({
        ...call,
        status: d.status,
      }));
      if (!next) {
        console.warn(`[reduce] call.updated for unknown call "${d.call_id}"`);
        return base;
      }
      return {
        ...base,
        state: next,
        currentTurn: { ...s.currentTurn, [d.call_id]: d.current_turn },
      };
    }

    case "call.transcript": {
      const d = e.data;
      if (!s.state.calls.some((c) => c.id === d.call_id)) {
        console.warn(`[reduce] call.transcript for unknown call "${d.call_id}"`);
        return base;
      }
      if (d.final) {
        const next =
          withCall(s.state, d.call_id, (call) => ({
            ...call,
            turns: call.turns.map((turn) =>
              turn.index === d.index ? { ...turn, transcript: d.text } : turn,
            ),
          })) ?? s.state;
        const partialTranscripts = { ...s.partialTranscripts };
        delete partialTranscripts[d.call_id];
        return { ...base, state: next, partialTranscripts };
      }
      return {
        ...base,
        partialTranscripts: {
          ...s.partialTranscripts,
          [d.call_id]: { index: d.index, text: d.text },
        },
      };
    }

    case "procedure.proposed":
      return { ...base, state: { ...s.state, procedure: e.data } };

    case "procedure.confirmed": {
      const procedure = s.state.procedure;
      if (!procedure || procedure.procedure_id !== e.data.procedure_id) {
        console.warn(
          `[reduce] procedure.confirmed for unknown procedure "${e.data.procedure_id}"`,
        );
        return base;
      }
      return {
        ...base,
        state: { ...s.state, procedure: { ...procedure, status: "confirmed" } },
      };
    }

    case "procedure.question_answered": {
      const procedure = s.state.procedure;
      if (!procedure || procedure.procedure_id !== e.data.procedure_id) {
        console.warn(
          `[reduce] procedure.question_answered for unknown procedure "${e.data.procedure_id}"`,
        );
        return base;
      }
      const answers = procedure.questions.map((_, i) => procedure.answers?.[i] ?? null);
      if (e.data.index < 0 || e.data.index >= answers.length) return base;
      answers[e.data.index] = e.data.answer;
      return { ...base, state: { ...s.state, procedure: { ...procedure, answers } } };
    }

    case "procedure.confidence_updated": {
      const procedure = s.state.procedure;
      if (!procedure || procedure.procedure_id !== e.data.procedure_id) return base;
      return {
        ...base,
        state: {
          ...s.state,
          procedure: {
            ...procedure,
            confidence: e.data.confidence,
            confidence_why: e.data.confidence_why,
          },
        },
      };
    }

    case "action.thought": {
      const d = e.data;
      const next = withAction(s.state, d.action_id, (action) => {
        const thoughts = (action.thoughts ?? []).slice();
        const i = thoughts.findIndex((t) => t.index === d.index && t.kind === d.kind);
        const thought = { index: d.index, kind: d.kind, text: d.text };
        if (i >= 0) thoughts[i] = thought;
        else thoughts.push(thought);
        return { ...action, thoughts: thoughts.slice(-30) };
      });
      return next ? { ...base, state: next } : base;
    }

    case "procedure.step_updated": {
      const procedure = s.state.procedure;
      if (!procedure || procedure.procedure_id !== e.data.procedure_id) {
        console.warn(
          `[reduce] procedure.step_updated for unknown procedure "${e.data.procedure_id}"`,
        );
        return base;
      }
      const rest = (procedure.steps_done ?? []).filter((i) => i !== e.data.index);
      const steps_done = e.data.done ? [...rest, e.data.index].sort((a, b) => a - b) : rest;
      return { ...base, state: { ...s.state, procedure: { ...procedure, steps_done } } };
    }

    case "context.linkup":
      return { ...base, state: { ...s.state, linkup: e.data } };

    case "action.proposed":
      return { ...base, state: upsertAction(s.state, e.data) };

    case "action.updated": {
      const d = e.data;
      const next = withAction(s.state, d.action_id, (action) => ({
        ...action,
        status: d.status,
        mode: d.mode,
        live_url: d.live_url,
        verified: d.verified,
      }));
      if (!next) {
        console.warn(`[reduce] action.updated for unknown action "${d.action_id}"`);
        return base;
      }
      const confirmations = { ...s.confirmations };
      if (d.status !== "awaiting_confirmation") delete confirmations[d.action_id];
      return { ...base, state: next, confirmations };
    }

    case "action.step": {
      const d = e.data;
      const next = withAction(s.state, d.action_id, (action) => {
        const steps = action.steps.slice();
        const i = d.n - 1;
        if (i >= 0 && i < steps.length) steps[i] = d.label;
        else steps.push(d.label);
        return { ...action, steps };
      });
      if (!next) {
        console.warn(`[reduce] action.step for unknown action "${d.action_id}"`);
        return base;
      }
      return { ...base, state: next };
    }

    case "action.confirmation_requested": {
      if (!s.state.actions.some((a) => a.id === e.data.action_id)) {
        console.warn(
          `[reduce] action.confirmation_requested for unknown action "${e.data.action_id}"`,
        );
        return base;
      }
      return {
        ...base,
        confirmations: { ...s.confirmations, [e.data.action_id]: e.data },
      };
    }

    case "block.alert":
      return { ...base, state: { ...s.state, block: e.data }, blockResolution: null };

    case "block.cleared": {
      const block = s.state.block;
      if (!block || block.block_id !== e.data.block_id) {
        console.warn(`[reduce] block.cleared for unknown block "${e.data.block_id}"`);
        return base;
      }
      return {
        ...base,
        state: { ...s.state, block: { ...block, status: "cleared" } },
        blockResolution: e.data.resolution,
      };
    }

    case "decors.status":
      return { ...base, decors: e.data };

    case "recap":
      return { ...base, state: { ...s.state, recap: e.data } };

    default: {
      const exhaustive: never = e;
      console.warn("[reduce] unhandled event", exhaustive);
      return base;
    }
  }
}
