// The notice at the top of the thread: what the demo waits for before tram 1015 calls Control, from
// GET /api/demo/status. Only the moments that need a look show up (a call is on, the countdown, something failed):
// there is no progress gauge while the agents work (the thread's boxes show their own status).
// The countdown runs on local time between two polls.
import { useEffect, useRef, useState } from "react";
import type { Action } from "@contrat/types";
import { PassBanner, type PassBannerView } from "../ui";
import type { PassState } from "./usePassStatus";

const WORKING = new Set(["approved", "running", "awaiting_confirmation"]);

const short = (t: string, max = 38) => (t.length > max ? `${t.slice(0, max - 1).trimEnd()}…` : t);

export function PassBannerLive({ pass, actions, embedded = false }: { pass: PassState; actions: Action[]; embedded?: boolean }) {
  const { status, at, continueNow } = pass;
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const total = useRef(0);
  const [, tick] = useState(0);

  const phase = status?.pass;
  useEffect(() => {
    if (phase !== "countdown") return;
    const t = setInterval(() => tick((n) => n + 1), 100);
    return () => clearInterval(t);
  }, [phase]);
  useEffect(() => {
    if (phase !== "waiting_actions" && phase !== "cancelled") setError(null);
  }, [phase]);

  let view: PassBannerView | null = null;
  if (status) {
    switch (status.pass) {
      case "waiting_actions": {
        // The state is the truth for each action (the poll can be a second behind the socket).
        const byId = (id: string) => actions.find((a) => a.id === id);
        const open = status.blocked_by.filter((b) => byId(b.action_id)?.status !== "done");
        const started = actions.some((a) => a.status !== "proposed");
        if (!started || status.total === 0) {
          view = null; // nothing was approved yet: the regulator is still choosing, nothing to wait for
        } else if (open.length === 0 || actions.some((a) => WORKING.has(a.status))) {
          view = null; // the agents are working: the boxes of the thread say it, no "n of N verified" gauge
        } else {
          // Nothing runs: these actions will not finish by themselves. Titles from the state, never raw ids.
          const first = open.map((b) => byId(b.action_id)).find((a) => a !== undefined);
          view = {
            kind: "blocked",
            count: open.length,
            example: first ? `'${short(first.title)}': ${first.status === "proposed" ? "not approved" : first.status}` : null,
          };
        }
        break;
      }
      case "waiting_call":
        view = { kind: "call" };
        break;
      case "countdown": {
        const left = Math.max(0, (status.seconds_left ?? 0) - (Date.now() - at) / 1000);
        total.current = Math.max(total.current, status.seconds_left ?? 0);
        view = { kind: "countdown", secondsLeft: left, fraction: total.current > 0 ? left / total.current : 0 };
        break;
      }
      case "cancelled":
        view = { kind: "failed" };
        break;
      default:
        view = null; // idle, off, fired
    }
    if (status.pass !== "countdown") total.current = 0;
  }

  return (
    <PassBanner
      view={view}
      embedded={embedded}
      busy={busy}
      error={error}
      onContinue={() => {
        setBusy(true);
        setError(null);
        void continueNow().then((reason) => {
          setBusy(false);
          setError(reason);
        });
      }}
    />
  );
}
