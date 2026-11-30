// Countdowns that start with an event of the back (the final click waits 60 s, the dangerous order 10 s).
// They tick on local time (the back clock only moves with events). After a reload the back replays the
// event with its original ts, so the time already spent is taken from the gap between that ts and the
// latest event's ts.
import { useEffect, useRef, useState } from "react";
import { useCockpit } from "../bus";
import { tsSeconds } from "../actions/labels";

/** A countdown first seen within this long after the page loaded may be a replay of an older event. */
const RELOAD_WINDOW_MS = 10_000;
/** Right after a load, how long a countdown waits for the replay of its event before it starts from now. */
const REPLAY_GRACE_MS = 1500;

export interface CountdownItem {
  id: string;
  /** Length of the countdown, in seconds. */
  total: number;
  /** ts of the event that started it ("" when unknown: it starts now). */
  ts: string;
}

/** Returns a function: seconds left (a float, never below 0) for an id, 0 for an id that is not running. */
export function useCountdowns(items: CountdownItem[], tickMs = 250): (id: string) => number {
  const [, setTick] = useState(0);
  const started = useRef<Record<string, number>>({});
  /** Seen right after a page load without the replayed event yet: waits briefly for it before starting. */
  const waiting = useRef<Record<string, number>>({});
  const key = items.map((i) => `${i.id}:${i.total}`).join(",");

  // Registered during render, so the very first paint already shows the right value.
  const now = Date.now();
  // The back's "now": the latest ts seen (a replayed event after a reload carries an old ts, state.full a recent one).
  const backClock = () => useCockpit.getState().events.reduce((m, e) => Math.max(m, tsSeconds(e.ts)), 0);
  for (const id of Object.keys(started.current)) {
    if (!items.some((i) => i.id === id)) delete started.current[id];
  }
  for (const it of items) {
    if (started.current[it.id] !== undefined) continue;
    if (!it.ts && performance.now() < RELOAD_WINDOW_MS) {
      // state.full comes first, the replay of the pending request just after: give it a moment.
      const since = (waiting.current[it.id] ??= now);
      if (now - since < REPLAY_GRACE_MS) continue;
    }
    delete waiting.current[it.id];
    // Live, it starts now (the back's simulated clock does not run at wall-clock speed); only just after a page
    // load is the gap between the replayed event's ts and the latest ts used.
    const spent = it.ts && performance.now() < RELOAD_WINDOW_MS ? Math.max(0, backClock() - tsSeconds(it.ts)) : 0;
    started.current[it.id] = now - spent * 1000;
  }

  useEffect(() => {
    if (key === "") return;
    const timer = setInterval(() => setTick((t) => t + 1), tickMs);
    return () => clearInterval(timer);
  }, [key, tickMs]);

  const totals = new Map(items.map((i) => [i.id, i.total]));
  return (id) => {
    const at = started.current[id];
    const total = totals.get(id);
    if (total === undefined) return 0;
    if (at === undefined) return total; // waiting for its replayed event: still the full time
    return Math.max(0, total - (Date.now() - at) / 1000);
  };
}
