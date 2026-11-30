// Typewriter reveal of the agents' reasoning (Action.thoughts), at about 60 characters a second.
//
// Rules: text that was already shown is never typed again (the reveal state lives at module level, so a
// block that collapses and opens, or the cockpit leaving the chat view and coming back, keeps it); an action
// first seen WITH thoughts (a reload: state.full carries the story) shows them instantly; a thought that
// grows (same index and kind, longer text with the same beginning) only types the new part; one thought
// types at a time per agent, in order.
import type { Action, Thought } from "@contrat/types";

export const CHARS_PER_SECOND = 60;
/** Reveal step (ms). */
export const TICK_MS = 50;

interface Slot {
  key: string;
  kind: Thought["kind"];
  text: string;
  shown: number;
}

const agents = new Map<string, Slot[]>();

const keyOf = (t: Thought) => `${t.index}:${t.kind}`;

/** Thoughts in reading order: by decision, the thinking before what is said. */
function ordered(thoughts: Thought[]): Thought[] {
  return [...thoughts].sort((a, b) => a.index - b.index || (a.kind === b.kind ? 0 : a.kind === "thinking" ? -1 : 1));
}

/** Forget everything (demo restart: the same action ids come back with new runs). */
export function resetTypewriter(): void {
  agents.clear();
}

/** Lines of one agent's reasoning with how much of each is revealed. First sight of an action = instant. */
export function revealed(action: Action): { kind: Thought["kind"]; text: string; full: string; typing: boolean }[] {
  const thoughts = ordered(action.thoughts ?? []);
  let slots = agents.get(action.id);
  if (!slots) {
    // First time this action is seen: whatever it already carries was typed long ago (or before a reload).
    slots = thoughts.map((t) => ({ key: keyOf(t), kind: t.kind, text: t.text, shown: t.text.length }));
    agents.set(action.id, slots);
  } else {
    const byKey = new Map(slots.map((s) => [s.key, s]));
    slots = thoughts.map((t) => {
      const known = byKey.get(keyOf(t));
      if (!known) return { key: keyOf(t), kind: t.kind, text: t.text, shown: 0 };
      if (known.text === t.text) return known;
      // Grown text keeps what is shown; a different text (a relaunch) types again.
      return { ...known, text: t.text, shown: t.text.startsWith(known.text.slice(0, known.shown)) ? known.shown : 0 };
    });
    agents.set(action.id, slots);
  }
  let typingFound = false;
  return slots.map((s) => {
    const done = s.shown >= s.text.length;
    const typing = !done && !typingFound;
    if (!done) typingFound = true;
    return { kind: s.kind, text: s.text.slice(0, s.shown), full: s.text, typing };
  });
}

/** True while something of this agent is still to be typed. */
export function isTyping(actionId: string): boolean {
  return (agents.get(actionId) ?? []).some((s) => s.shown < s.text.length);
}

/** One reveal step for one agent; returns true when something changed. A long backlog types a bit faster. */
export function advance(actionId: string): boolean {
  const slots = agents.get(actionId);
  if (!slots) return false;
  const slot = slots.find((s) => s.shown < s.text.length);
  if (!slot) return false;
  const backlog = slots.reduce((n, s) => n + (s.text.length - s.shown), 0);
  const perTick = Math.max(1, Math.round((CHARS_PER_SECOND * TICK_MS) / 1000)) + Math.floor(backlog / 200);
  slot.shown = Math.min(slot.text.length, slot.shown + perTick);
  return true;
}
