// Web Audio side of the call window: preloaded AudioBuffers, a radio-style
// filter (band-pass 300-3400 Hz + light saturation) and 80 ms beeps.
// Everything degrades silently: a missing file just means "no buffer".

let ctx: AudioContext | null = null;
let master: GainNode | null = null;
let radioIn: AudioNode | null = null;
let muted = false;

const buffers = new Map<string, AudioBuffer | null>(); // url -> buffer (null = unavailable)
const loading = new Map<string, Promise<AudioBuffer | null>>();
const warnedCalls = new Set<string>();

function saturationCurve(amount: number): Float32Array<ArrayBuffer> {
  const n = 1024;
  const curve = new Float32Array(new ArrayBuffer(n * 4));
  for (let i = 0; i < n; i += 1) {
    const x = (i * 2) / n - 1;
    curve[i] = Math.tanh(amount * x) / Math.tanh(amount);
  }
  return curve;
}

function context(): AudioContext | null {
  if (ctx) return ctx;
  try {
    ctx = new AudioContext();
  } catch {
    return null;
  }
  master = ctx.createGain();
  master.gain.value = muted ? 0 : 1;
  master.connect(ctx.destination);
  ctx.onstatechange = () => audioListeners.forEach((f) => f());

  const highpass = ctx.createBiquadFilter();
  highpass.type = "highpass";
  highpass.frequency.value = 300;
  const lowpass = ctx.createBiquadFilter();
  lowpass.type = "lowpass";
  lowpass.frequency.value = 3400;
  const shaper = ctx.createWaveShaper();
  shaper.curve = saturationCurve(2.2);
  shaper.oversample = "2x";
  const level = ctx.createGain();
  level.gain.value = 0.9;
  highpass.connect(lowpass).connect(shaper).connect(level).connect(master);
  radioIn = highpass;
  return ctx;
}

/** Call from a user gesture (click / key) so the browser lets audio start. */
export function unlockAudio(): void {
  const c = context();
  if (c && c.state === "suspended") void c.resume().catch(() => undefined);
}

const audioListeners = new Set<() => void>();

/** Called when the audio context starts or gets suspended (e.g. after the first click). */
export function onAudioState(listener: () => void): () => void {
  audioListeners.add(listener);
  return () => audioListeners.delete(listener);
}

/** The context and the master output (which the mute switch gates), for synthesized sounds. Null while locked. */
export function soundOut(): { ctx: AudioContext; out: AudioNode } | null {
  if (!ctx || !master || ctx.state !== "running") return null;
  return { ctx, out: master };
}

export function audioReady(): boolean {
  return ctx !== null && ctx.state === "running";
}

export function setMuted(value: boolean): void {
  muted = value;
  if (master && ctx) master.gain.setTargetAtTime(value ? 0 : 1, ctx.currentTime, 0.02);
}

export function isMuted(): boolean {
  return muted;
}

const RETRY_DELAYS_MS = [0, 350, 900]; // a transient failure (cold start, network blip) must not silence the call

async function load(url: string): Promise<AudioBuffer | null> {
  const c = context();
  if (!c) return null;
  for (const wait of RETRY_DELAYS_MS) {
    if (wait) await new Promise((r) => setTimeout(r, wait));
    try {
      const res = await fetch(url);
      if (!res.ok) continue;
      const data = await res.arrayBuffer();
      return await c.decodeAudioData(data);
    } catch {
      /* try again */
    }
  }
  return null;
}

/** Fetch + decode every turn file of a call once. Failures are remembered as null. */
export function preload(callId: string, urls: string[]): void {
  for (const url of urls) {
    if (buffers.has(url) || loading.has(url)) continue;
    const p = load(url).then((buf) => {
      // Only a success is remembered: a failure is retried the next time the turn is needed.
      if (buf) buffers.set(url, buf);
      loading.delete(url);
      if (!buf && !warnedCalls.has(callId)) {
        warnedCalls.add(callId);
        console.info(`[call] audio unavailable for ${callId}, showing the scripted text instead`);
      }
      return buf;
    });
    loading.set(url, p);
  }
}

export async function bufferFor(url: string): Promise<AudioBuffer | null> {
  const cached = buffers.get(url);
  if (cached) return cached;
  const pending = loading.get(url);
  if (pending) {
    const buf = await pending;
    if (buf) return buf;
  }
  // Never loaded, or the first attempts failed: one more try now (a late failure should not mean a silent call).
  const buf = await load(url);
  if (buf) buffers.set(url, buf);
  return buf;
}

/** True once the audio context runs; tries to resume it and waits a short moment (the browser needs a user gesture). */
export async function ensureRunning(timeoutMs = 1200): Promise<boolean> {
  const c = context();
  if (!c) return false;
  const state = (): AudioContextState => c.state; // read fresh each time: it changes while we wait
  if (state() === "running") return true;
  void c.resume().catch(() => undefined);
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    await new Promise((r) => setTimeout(r, 60));
    if (state() === "running") return true;
    void c.resume().catch(() => undefined);
  }
  return state() === "running";
}

export interface Playback {
  stop(): void;
}

/** Play a buffer through the radio chain; onEnd fires once when it finishes naturally. */
export function playBuffer(buffer: AudioBuffer, onEnd: () => void): Playback {
  const c = context();
  if (!c || !radioIn) {
    onEnd();
    return { stop: () => undefined };
  }
  const src = c.createBufferSource();
  src.buffer = buffer;
  src.connect(radioIn);
  let stopped = false;
  src.onended = () => {
    if (!stopped) onEnd();
  };
  src.start(c.currentTime + 0.09); // after the opening beep
  return {
    stop: () => {
      stopped = true;
      try {
        src.stop();
      } catch {
        /* already stopped */
      }
    },
  };
}

/** 80 ms beep: "open" is higher (start of transmission), "close" lower. */
export function beep(kind: "open" | "close"): void {
  const c = context();
  if (!c || !master || c.state !== "running") return;
  const osc = c.createOscillator();
  const gain = c.createGain();
  osc.type = "sine";
  osc.frequency.value = kind === "open" ? 1250 : 880;
  const t = c.currentTime;
  gain.gain.setValueAtTime(0, t);
  gain.gain.linearRampToValueAtTime(0.18, t + 0.005);
  gain.gain.setValueAtTime(0.18, t + 0.075);
  gain.gain.linearRampToValueAtTime(0, t + 0.08);
  osc.connect(gain).connect(master);
  osc.start(t);
  osc.stop(t + 0.085);
}
