// The screenshots of each H agent, polled from the back:
//   GET {BACK_URL}/api/actions/{id}/frames -> { action_id, run, frames: [{ index, url, ts, next_action }] }
// 404 = no frames (always the case in simulated and replay mode, where no real agent runs).
import { useEffect, useRef, useState } from "react";
import type { Action } from "@contrat/types";
import { BACK_URL, MODE } from "../bus";
import type { AgentFrameData, AgentNextAction } from "../ui";
import { sampleFrames } from "../ui/previewSample";

const POLL_MS = 1500;
/** No frames (404, or the back unreachable): ask again after 2 s, 4 s, 8 s... never more rarely than every 20 s. */
const backoffMs = (misses: number) => Math.min(20000, 1000 * 2 ** misses);

const isLive = (a: Action) => a.status === "running" || a.status === "awaiting_confirmation";
const isFinished = (a: Action) => a.status === "done" || a.status === "failed" || a.status === "stopped";
const hasAgent = (a: Action) => a.mode === "agent" && a.target !== "call";

interface Track {
  json: string;
  misses: number;
  /** Not before this time (Date.now()), after a miss. */
  nextAt: number;
  finalDone: boolean;
  inflight: boolean;
  again: boolean;
}
const fresh = (): Track => ({ json: "", misses: 0, nextAt: 0, finalDone: false, inflight: false, again: false });

interface FramesBody {
  frames?: { index: number; url: string; ts: string; next_action?: AgentNextAction | null }[];
}

export function useActionFrames(actions: Action[]): { frames: Record<string, AgentFrameData[]>; everServed: boolean } {
  const [frames, setFrames] = useState<Record<string, AgentFrameData[]>>({});
  const [everServed, setEverServed] = useState(false);
  const latest = useRef(actions);
  latest.current = actions;
  const tracks = useRef<Record<string, Track>>({});
  const track = (id: string) => (tracks.current[id] ??= fresh());
  const worthAsking = (a: Action) => Date.now() >= track(a.id).nextAt;

  const refresh = async (a: Action): Promise<void> => {
    const t = track(a.id);
    if (t.inflight) {
      t.again = true;
      return;
    }
    t.inflight = true;
    try {
      const res = await fetch(`${BACK_URL}/api/actions/${encodeURIComponent(a.id)}/frames`, { cache: "no-store" });
      if (res.status === 404) {
        t.misses += 1;
        t.nextAt = Date.now() + backoffMs(t.misses);
        if (t.json !== "") {
          t.json = "";
          setFrames((s) => ({ ...s, [a.id]: [] }));
        }
        return;
      }
      if (!res.ok) return;
      const body = (await res.json()) as FramesBody;
      const list: AgentFrameData[] = (body.frames ?? []).map((f) => ({
        index: f.index,
        url: f.url.startsWith("/") ? `${BACK_URL}${f.url}` : f.url,
        ts: f.ts,
        next_action: f.next_action ?? null,
      }));
      t.misses = 0;
      t.nextAt = 0;
      if (list.length > 0) setEverServed(true);
      const json = JSON.stringify(list);
      if (json !== t.json) {
        t.json = json;
        setFrames((s) => ({ ...s, [a.id]: list }));
      }
    } catch {
      // Back unreachable (the socket status already says so): counts like a 404.
      t.misses += 1;
      t.nextAt = Date.now() + backoffMs(t.misses);
    } finally {
      t.inflight = false;
      if (t.again) {
        t.again = false;
        if (worthAsking(a) || isFinished(a)) void refresh(a);
      }
    }
  };

  // Dev only (never in the built app): `sennaTestFrames("act_hold_1003", 3, 1)` from the console gives that
  // action 3 made-up screenshots (a different screen per `shift`), to try the dock without a real agent.
  // `sennaTestFrames(id, 0)` empties it again.
  useEffect(() => {
    if (!import.meta.env.DEV) return;
    const w = window as unknown as { sennaTestFrames?: (id: string, n?: number, shift?: number) => void };
    w.sennaTestFrames = (id, n = 3, shift = 0) => {
      const list = sampleFrames(n).map((f) => ({ ...f, url: sampleFrames(6)[(f.index + shift) % 6].url }));
      setFrames((s) => ({ ...s, [id]: list }));
      if (list.length > 0) setEverServed(true);
    };
    return () => {
      delete w.sennaTestFrames;
    };
  }, []);

  // Right away when an action changes status or takes a step; once more when it ends (the final frames stay).
  const sig = actions.map((a) => `${a.id}:${a.status}:${a.steps.length}`).join("|");
  useEffect(() => {
    if (MODE !== "real") return;
    for (const a of latest.current) {
      if (!hasAgent(a)) continue;
      const t = track(a.id);
      if (a.status === "approved" || a.status === "proposed") {
        tracks.current[a.id] = fresh(); // a new run is coming
      } else if (isLive(a)) {
        t.finalDone = false;
        if (worthAsking(a)) void refresh(a);
      } else if (isFinished(a) && !t.finalDone) {
        t.finalDone = true;
        void refresh(a);
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sig]);

  // And every 1.5 s while an agent works (the back adds a step every 3 to 8 s).
  useEffect(() => {
    if (MODE !== "real") return;
    const timer = setInterval(() => {
      for (const a of latest.current) {
        if (hasAgent(a) && isLive(a) && worthAsking(a)) void refresh(a);
      }
    }, POLL_MS);
    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return { frames, everServed };
}
