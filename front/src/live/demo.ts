// "Start the demo" and "Restart demo": POST {BACK_URL}/api/demo/start -> { ok: true } | { ok: false, error }.
// The back resets everything and triggers the 1022 breakdown; the incident then arrives over the socket.
import { create } from "zustand";
import { BACK_URL, MODE, useCockpit } from "../bus";
import { unlockAudio } from "../call/radio";

/** idle: button shown. starting: request in flight. started: accepted, waiting for the incident. */
export type DemoStatus = "idle" | "starting" | "started" | "resetting" | "error" | "unsupported";

interface DemoState {
  status: DemoStatus;
  error: string | null;
  /** The cockpit was empty (after the reset) since the request: the next incident is the new one. */
  sawEmpty: boolean;
  /** This run was started with the Start button: the 1015 pass call is coming by itself. */
  viaButton: boolean;
}

export const useDemo = create<DemoState>()(() => ({ status: "idle", error: null, sawEmpty: true, viaButton: false }));

const WAIT_FOR_INCIDENT_MS = 25_000;
let watchdog: ReturnType<typeof setTimeout> | undefined;

/** Whether the demo can be driven from here at all (a real back; the simulator has its own controls). */
export const demoAvailable = MODE === "real";

export async function startDemo(): Promise<void> {
  const { status } = useDemo.getState();
  if (!demoAvailable || status === "starting" || status === "unsupported") return;
  unlockAudio(); // the click on Start is the gesture that lets the alarms sound
  clearTimeout(watchdog);
  useDemo.setState({ status: "starting", error: null, viaButton: true, sawEmpty: useCockpit.getState().state.incident === null });
  try {
    const res = await fetch(`${BACK_URL}/api/demo/start`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}",
    });
    if (res.status === 404) {
      useDemo.setState({ status: "unsupported" });
      return;
    }
    const body = (await res.json().catch(() => null)) as { ok?: boolean; error?: string } | null;
    if (res.ok && body?.ok === true) {
      useDemo.setState({ status: "started" });
      watchdog = setTimeout(() => {
        if (useDemo.getState().status === "started") {
          useDemo.setState({ status: "error", error: "The demo did not start. Try again." });
        }
      }, WAIT_FOR_INCIDENT_MS);
    } else {
      useDemo.setState({ status: "error", viaButton: false, error: body?.error || `The back answered ${res.status}.` });
    }
  } catch {
    useDemo.setState({ status: "error", viaButton: false, error: "Cannot reach the back." });
  }
}

/** "Restart demo": reset everything and go back to the welcome screen. It does NOT start a new run: the juror
 *  presses 'Start the demo' when ready (POST /api/demo/reset empties the back and the three décors). */
export async function resetDemo(): Promise<void> {
  const { status } = useDemo.getState();
  if (!demoAvailable || status === "starting" || status === "resetting" || status === "unsupported") return;
  clearTimeout(watchdog);
  useDemo.setState({ status: "resetting", error: null, viaButton: false, sawEmpty: true });
  try {
    const res = await fetch(`${BACK_URL}/api/demo/reset`, { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    useDemo.setState(res.ok ? { status: "idle" } : { status: "error", error: `The reset failed (${res.status}). Try again.` });
  } catch {
    useDemo.setState({ status: "error", error: "Cannot reach the back." });
  }
}

/** Feed it whether an incident is on screen: it ends the "started" wait when the new incident lands. */
export function noteIncident(present: boolean): void {
  const s = useDemo.getState();
  if (s.status !== "started") return;
  if (!present) {
    if (!s.sawEmpty) useDemo.setState({ sawEmpty: true });
  } else if (s.sawEmpty) {
    clearTimeout(watchdog);
    useDemo.setState({ status: "idle" });
  }
}
