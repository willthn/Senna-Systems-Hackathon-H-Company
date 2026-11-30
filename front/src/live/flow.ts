// What the thread shows once the actions are settled: the 1015 pass call is about to come, so the
// "Close the incident" card must wait for it (block seen, then cleared).
import { useEffect, useRef, useState } from "react";
import { useDemo } from "./demo";

/** Demo not started from the Start button: how long after the actions settle we wait for a block before showing the closure card. */
export const PASS_WAIT_MS = 25_000;
/** Demo started from the Start button: the back sends the 1015 call by itself; this is only a safety net. */
export const PASS_WAIT_STARTED_MS = 45_000;

/**
 * True while the actions are settled and the tram 1015 pass is still expected: no block yet, no second
 * call, and the wait is not over. The wait restarts whenever the pass call rings, so it never runs out
 * between the end of that call and the alert.
 */
export function usePassWait(settled: boolean, hasBlock: boolean, otherCall: boolean): boolean {
  const viaButton = useDemo((s) => s.viaButton);
  const since = useRef<number | null>(null);
  const [, tick] = useState(0);
  if (!settled) since.current = null;
  else if (since.current === null || otherCall) since.current = Date.now();
  const limit = viaButton ? PASS_WAIT_STARTED_MS : PASS_WAIT_MS;
  const waiting = settled && !hasBlock && !otherCall && Date.now() - (since.current ?? Date.now()) < limit;
  useEffect(() => {
    if (!waiting) return;
    const t = setInterval(() => tick((n) => n + 1), 1000);
    return () => clearInterval(t);
  }, [waiting]);
  return waiting;
}
