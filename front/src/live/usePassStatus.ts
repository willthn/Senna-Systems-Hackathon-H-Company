// What the back says about the automatic 1015 request:
//   GET  {BACK_URL}/api/demo/status   -> { pass, seconds_left, done, total, blocked_by }
//   POST {BACK_URL}/api/demo/pass-now -> { ok } | { ok: false, error }   ("Continue anyway")
// Polled every second while a procedure is confirmed, until the request is made (or cannot be).
import { useCallback, useEffect, useRef, useState } from "react";
import { BACK_URL, MODE } from "../bus";

export type PassPhase = "off" | "idle" | "waiting_actions" | "waiting_call" | "countdown" | "fired" | "cancelled";

export interface PassStatus {
  pass: PassPhase;
  seconds_left: number | null;
  done: number;
  total: number;
  blocked_by: { action_id: string; status: string }[];
}

export interface PassState {
  /** Last answer, null before the first one. */
  status: PassStatus | null;
  /** Date.now() when `status` arrived, to run the countdown smoothly between polls. */
  at: number;
  /** The back has no such route (404): nothing is polled, the cockpit falls back on its own timers. */
  unsupported: boolean;
  /** "Continue anyway". Resolves with the back's reason when it is refused. */
  continueNow: () => Promise<string | null>;
}

const POLL_MS = 1000;
const STOP_AT = new Set<PassPhase>(["fired", "off", "cancelled"]);

export function usePassStatus(enabled: boolean): PassState {
  const [status, setStatus] = useState<PassStatus | null>(null);
  const [at, setAt] = useState(0);
  const [unsupported, setUnsupported] = useState(false);
  const stopped = useRef(false);

  useEffect(() => {
    if (!enabled) {
      // No confirmed procedure (reset, new run): forget the last request and start over.
      stopped.current = false;
      setStatus(null);
      return;
    }
    if (MODE !== "real") return;
    let cancelled = false;
    const poll = async () => {
      if (cancelled || stopped.current) return;
      try {
        const res = await fetch(`${BACK_URL}/api/demo/status`, { cache: "no-store" });
        if (res.status === 404) {
          stopped.current = true;
          setUnsupported(true);
          return;
        }
        if (!res.ok) return;
        const body = (await res.json()) as PassStatus;
        if (cancelled) return;
        setStatus(body);
        setAt(Date.now());
        if (STOP_AT.has(body.pass)) stopped.current = true;
      } catch {
        /* back unreachable: the connection status says so; try again */
      }
    };
    void poll();
    const timer = setInterval(poll, POLL_MS);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [enabled]);

  const continueNow = useCallback(async (): Promise<string | null> => {
    try {
      const res = await fetch(`${BACK_URL}/api/demo/pass-now`, { method: "POST" });
      const body = (await res.json().catch(() => null)) as { ok?: boolean; error?: string } | null;
      if (res.ok && body?.ok === true) {
        stopped.current = true;
        setStatus({ pass: "fired", seconds_left: null, done: 0, total: 0, blocked_by: [] });
        setAt(Date.now());
        return null;
      }
      return body?.error || `The back answered ${res.status}.`;
    } catch {
      return "Cannot reach the back.";
    }
  }, []);

  return { status, at, unsupported, continueNow };
}
