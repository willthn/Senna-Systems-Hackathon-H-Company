// Call engine: plays remote turns, runs push-to-talk on "controller" turns and
// sends call.turn_ended / call.transcript. Module-level (not tied to React
// lifecycles) so StrictMode double effects cannot play a turn twice.
//
// Simulated mode: no network, no mic. The scenario replay drives call state
// and already carries the transcripts, so the engine never auto-advances; the
// spacebar / arrows only give local feedback and log their command.
import { silenceRing } from "./alarms";
import { create } from "zustand";
import type { Call, Turn } from "@contrat/types";
import { BACK_URL, MODE, sendCommand } from "../bus";
import { transmit, type Transmission } from "./gladia";
import { estimateMs } from "./model";
import {
  audioReady,
  beep,
  bufferFor,
  isMuted,
  playBuffer,
  preload,
  setMuted,
  unlockAudio,
  ensureRunning,
  type Playback,
} from "./radio";

const REAL = MODE === "real";
const NEXT_TURN_DELAY_MS = 300;
const PARTIAL_EVERY_MS = 600;

export interface TurnKey {
  callId: string;
  index: number;
}

export interface CallUiState {
  playing: TurnKey | null; // remote turn currently audible (or its text timer)
  transmitting: TurnKey | null; // spacebar held on a controller turn
  liveText: string; // local Gladia text while transmitting
  muted: boolean;
  localFinals: Record<string, string>; // "callId:index" -> final text we sent
}

export const useCallUi = create<CallUiState>()(() => ({
  playing: null,
  transmitting: null,
  liveText: "",
  muted: false,
  localFinals: {},
}));

const key = (callId: string, index: number) => `${callId}:${index}`;

const preloaded = new Set<string>();
const started = new Set<string>();
const endedSent = new Set<string>();

let playback: { key: string; handle: Playback | null; timer: ReturnType<typeof setTimeout> | null } | null = null;
let tx: Transmission | null = null;
let lastPartialAt = 0;

// latest view of the active call, refreshed by sync()
let activeCall: Call | null = null;
let activeTurn: number | null = null;

function finishTurn(callId: string, index: number) {
  const k = key(callId, index);
  if (endedSent.has(k)) return;
  endedSent.add(k);
  void sendCommand("call.turn_ended", { call_id: callId, index });
}

function stopPlayback() {
  if (!playback) return;
  playback.handle?.stop();
  if (playback.timer !== null) clearTimeout(playback.timer);
  playback = null;
  useCallUi.setState({ playing: null });
}

/** Play one remote turn; `advance` sends call.turn_ended when it finishes. */
function playTurn(call: Call, turn: Turn, advance: boolean, delayMs: number) {
  stopPlayback();
  const k = key(call.id, turn.index);
  const slot: NonNullable<typeof playback> = { key: k, handle: null, timer: null };
  playback = slot;
  useCallUi.setState({ playing: { callId: call.id, index: turn.index } });

  const done = () => {
    if (playback !== slot) return;
    playback = null;
    useCallUi.setState({ playing: null });
    if (advance) finishTurn(call.id, turn.index);
  };

  slot.timer = setTimeout(async () => {
    slot.timer = null;
    if (playback !== slot) return;
    const buffer = REAL && turn.audio ? await bufferFor(`${BACK_URL}${turn.audio}`) : null;
    if (playback !== slot) return;
    if (buffer && (audioReady() || (await ensureRunning()))) {
      if (playback !== slot) return;
      beep("open");
      slot.handle = playBuffer(buffer, () => {
        beep("close");
        done();
      });
    } else {
      // No file (or audio blocked): show the text, advance after a reading time.
      slot.timer = setTimeout(done, estimateMs(turn.text));
    }
  }, delayMs);
}

/** Called on every store change with the current calls and current_turn map. */
export function sync(calls: Call[], currentTurn: Record<string, number | null>) {
  if (REAL) {
    for (const call of calls) {
      if (preloaded.has(call.id)) continue;
      preloaded.add(call.id);
      const urls = call.turns.flatMap((t) => (t.audio ? [`${BACK_URL}${t.audio}`] : []));
      preload(call.id, urls);
    }
  }

  const active = [...calls].reverse().find((c) => c.status === "active") ?? null;
  activeCall = active;
  activeTurn = active ? (currentTurn[active.id] ?? null) : null;

  // A call that ended: silence it and drop any open transmission.
  const { playing, transmitting } = useCallUi.getState();
  if (playing && playing.callId !== active?.id) stopPlayback();
  if (transmitting && (transmitting.callId !== active?.id || transmitting.index !== activeTurn)) {
    void tx?.stop();
    tx = null;
    useCallUi.setState({ transmitting: null, liveText: "" });
  }

  if (!REAL || !active || activeTurn === null) return;
  const turn = active.turns.find((t) => t.index === activeTurn);
  if (!turn) return;
  const k = key(active.id, turn.index);
  if (started.has(k)) return;
  started.add(k);
  if (turn.speaker !== "controller") {
    playTurn(active, turn, true, turn.index === 0 ? 0 : NEXT_TURN_DELAY_MS);
  }
}

function currentTurn(): Turn | null {
  if (!activeCall || activeTurn === null) return null;
  return activeCall.turns.find((t) => t.index === activeTurn) ?? null;
}

// ------------------------------------------------------------- push to talk

function startTransmit() {
  const call = activeCall;
  const turn = currentTurn();
  if (!call || !turn || turn.speaker !== "controller") return;
  if (useCallUi.getState().transmitting) return;
  if (endedSent.has(key(call.id, turn.index))) return;

  unlockAudio();
  beep("open");
  useCallUi.setState({ transmitting: { callId: call.id, index: turn.index }, liveText: "" });
  if (!REAL) return;

  lastPartialAt = 0;
  tx = transmit((text) => {
    useCallUi.setState({ liveText: text });
    const now = Date.now();
    if (text && now - lastPartialAt > PARTIAL_EVERY_MS) {
      lastPartialAt = now;
      void sendCommand("call.transcript", {
        call_id: call.id,
        index: turn.index,
        text,
        final: false,
      });
    }
  });
}

async function endTransmit() {
  const state = useCallUi.getState();
  const t = state.transmitting;
  if (!t || !activeCall) return;
  const call = activeCall;
  const turn = call.turns.find((x) => x.index === t.index);
  beep("close");
  const handle = tx;
  tx = null;

  if (!REAL) {
    // The replay carries the real transcript; show the scripted line meanwhile.
    useCallUi.setState((s) => ({
      transmitting: null,
      liveText: "",
      localFinals: { ...s.localFinals, [key(call.id, t.index)]: turn?.text ?? "" },
    }));
    finishTurn(call.id, t.index);
    return;
  }

  const heard = handle ? await handle.stop() : "";
  const text = heard || state.liveText || turn?.text || "";
  useCallUi.setState((s) => ({
    transmitting: null,
    liveText: "",
    localFinals: { ...s.localFinals, [key(call.id, t.index)]: text },
  }));
  await sendCommand("call.transcript", { call_id: call.id, index: t.index, text, final: true });
  finishTurn(call.id, t.index);
}

// -------------------------------------------------------------- shortcuts

function skipTurn() {
  const call = activeCall;
  const turn = currentTurn();
  if (!call || !turn || useCallUi.getState().transmitting) return;
  if (turn.speaker === "controller") {
    if (REAL && !endedSent.has(key(call.id, turn.index))) {
      useCallUi.setState((s) => ({
        localFinals: { ...s.localFinals, [key(call.id, turn.index)]: turn.text },
      }));
      void sendCommand("call.transcript", {
        call_id: call.id,
        index: turn.index,
        text: turn.text,
        final: true,
      });
    }
  } else {
    stopPlayback();
  }
  finishTurn(call.id, turn.index);
}

function replayTurn() {
  const call = activeCall;
  const turn = currentTurn();
  if (!call || !turn || useCallUi.getState().transmitting) return;
  unlockAudio();
  if (turn.speaker !== "controller") {
    const fresh = !endedSent.has(key(call.id, turn.index));
    playTurn(call, turn, REAL && fresh, 0);
    return;
  }
  const previous = [...call.turns]
    .reverse()
    .find((t) => t.index < turn.index && t.speaker !== "controller");
  if (previous) playTurn(call, previous, false, 0);
}

export function toggleMute() {
  const next = !isMuted();
  setMuted(next);
  useCallUi.setState({ muted: next });
}

export function answer(callId: string) {
  unlockAudio();
  silenceRing(callId);
  void sendCommand("call.answer", { call_id: callId });
}

export function hangup(callId: string) {
  silenceRing(callId);
  stopPlayback();
  void sendCommand("call.hangup", { call_id: callId });
}

function typingTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  return target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName);
}

/** Install the keyboard handlers; returns the cleanup. */
export function installKeys(): () => void {
  const onDown = (e: KeyboardEvent) => {
    if (typingTarget(e.target)) return;
    unlockAudio();
    if (e.code === "Space") {
      if (!activeCall) return;
      e.preventDefault(); // no page scroll / button click while on a call
      if (!e.repeat) startTransmit();
    } else if (e.key === "ArrowRight") {
      if (!activeCall) return;
      e.preventDefault();
      skipTurn();
    } else if (e.key === "ArrowLeft") {
      if (!activeCall) return;
      e.preventDefault();
      replayTurn();
    } else if (e.key === "Escape") {
      // Already taken by a pending confirmation ("Esc to refuse", LiveChat): leave the radio alone.
      if (e.defaultPrevented) return;
      toggleMute();
    }
  };
  const onUp = (e: KeyboardEvent) => {
    if (e.code !== "Space" || typingTarget(e.target)) return;
    if (useCallUi.getState().transmitting) {
      e.preventDefault();
      void endTransmit();
    }
  };
  const onPointer = () => unlockAudio();
  const onBlur = () => {
    if (useCallUi.getState().transmitting) void endTransmit();
  };
  window.addEventListener("keydown", onDown);
  window.addEventListener("keyup", onUp);
  window.addEventListener("pointerdown", onPointer);
  window.addEventListener("blur", onBlur);
  return () => {
    window.removeEventListener("keydown", onDown);
    window.removeEventListener("keyup", onUp);
    window.removeEventListener("pointerdown", onPointer);
    window.removeEventListener("blur", onBlur);
  };
}
