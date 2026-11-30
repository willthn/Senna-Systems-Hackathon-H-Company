// The two alarms of the cockpit, synthesized with Web Audio (no asset):
//  - "ring": a phone double ring (440 + 480 Hz, ring-ring, 2 s pause) while an inbound call rings;
//  - "siren": a fast 880 <-> 660 Hz two-tone, louder, while a dangerous-order block is active.
// They go through radio.ts' master output, so the mute switch applies. The siren wins over the ring,
// stops by itself after 30 s, and nothing ever starts before a user gesture unlocked the audio.
import { isMuted, setMuted, soundOut, unlockAudio } from "./radio";
import { chosenSound, CUE_BY_ID, SOUND_BY_ID, type CueId, type SoundDef, type SoundId } from "./sounds";

export type AlarmKind = "ring" | "siren";

export const SIREN_MAX_MS = 30_000;

interface Voice {
  /** What it plays: "ring" / "siren" for the cockpit, or a sound id from the lab. */
  kind: AlarmKind | SoundId;
  stop(): void;
}

let voice: Voice | null = null;
let ringing: string[] = [];
let blockId: string | null = null;
const silencedCalls = new Set<string>();
const sirenDone = new Set<string>();
let sirenTimer: ReturnType<typeof setTimeout> | undefined;
const listeners = new Set<() => void>();

const rendered = new Map<string, AudioBuffer | "failed">();
const decoding = new Set<string>();
/** A lab preview waiting for its file to be decoded. */
let pendingPreview: SoundId | null = null;

/** Decodes a sound file once per audio context; when it is ready the due loop (or the preview) starts. */
function decodeFile(ctx: AudioContext, def: SoundDef): void {
  const key = `${def.id}@${ctx.sampleRate}`;
  if (!def.url || rendered.has(key) || decoding.has(key)) return;
  decoding.add(key);
  void (async () => {
    try {
      const res = await fetch(def.url!);
      if (!res.ok) throw new Error(String(res.status));
      rendered.set(key, await ctx.decodeAudioData(await res.arrayBuffer()));
    } catch {
      rendered.set(key, "failed"); // missing or broken file: the synthesized R1 stands in
    } finally {
      decoding.delete(key);
      refresh();
      if (pendingPreview === def.id) {
        const id = pendingPreview;
        pendingPreview = null;
        previewSound(id);
      }
      notify();
    }
  })();
}

/** Decode the sound files as soon as the audio runs, so the first ring starts instantly. */
export function warmSounds(): void {
  const sink = soundOut();
  if (!sink) return;
  for (const kind of ["ring", "alarm"] as const) decodeFile(sink.ctx, chosenSound(kind));
}

/** The loop buffer of a sound, rendered or decoded once per audio context. Null while a file is being decoded. */
function bufferOf(ctx: AudioContext, def: SoundDef): AudioBuffer | null {
  const key = `${def.id}@${ctx.sampleRate}`;
  if (def.url) {
    const got = rendered.get(key);
    if (got === undefined) {
      decodeFile(ctx, def);
      return null;
    }
    return got === "failed" ? bufferOf(ctx, SOUND_BY_ID.R1) : got;
  }
  let buf = rendered.get(key);
  if (!buf || buf === "failed") {
    const samples = def.render!(ctx.sampleRate);
    buf = ctx.createBuffer(1, samples.length, ctx.sampleRate);
    buf.getChannelData(0).set(samples);
    rendered.set(key, buf);
  }
  return buf;
}

/** Starts a looping sound on the audio thread, or returns null while the audio is locked. */
function play(def: SoundDef, kind: Voice["kind"]): Voice | null {
  const sink = soundOut();
  if (!sink) return null;
  const { ctx, out } = sink;
  const buffer = bufferOf(ctx, def);
  if (buffer === null) return null; // a file still being decoded: refresh() retries when it is ready
  const level = ctx.createGain();
  // A file that could not be loaded is replaced by the synthesized R1, at R1's level.
  level.gain.value = (def.url && rendered.get(`${def.id}@${ctx.sampleRate}`) === "failed" ? SOUND_BY_ID.R1 : def).level;
  level.connect(out);
  const src = ctx.createBufferSource();
  src.buffer = buffer;
  src.loop = true;
  src.connect(level);
  src.start();
  return {
    kind,
    stop() {
      const now = ctx.currentTime;
      level.gain.cancelScheduledValues(now);
      level.gain.setValueAtTime(0, now); // instantly silent
      try {
        src.stop(now + 0.01);
      } catch {
        /* already stopped */
      }
      setTimeout(() => level.disconnect(), 100);
    },
  };
}

function start(kind: AlarmKind): Voice | null {
  return play(chosenSound(kind === "ring" ? "ring" : "alarm"), kind);
}

/** What should sound now: the siren first, then the ring. */
export function wanted(): AlarmKind | null {
  if (blockId !== null && !sirenDone.has(blockId)) return "siren";
  if (ringing.some((id) => !silencedCalls.has(id))) return "ring";
  return null;
}

function notify() {
  listeners.forEach((f) => f());
}

/** Bring the sound in line with the state. Safe to call at any time (also when the audio just unlocked). */
export function refresh(): void {
  warmSounds();
  const want = wanted();
  // A preview (sound lab, "Test sound") plays until it ends, unless a real alarm is due.
  if (voice && voice.kind !== "ring" && voice.kind !== "siren" && want === null) return;
  if (voice && voice.kind !== want) {
    voice.stop();
    voice = null;
  }
  if (want !== null && voice === null) {
    voice = start(want);
    if (voice?.kind === "siren") {
      clearTimeout(sirenTimer);
      const id = blockId;
      sirenTimer = setTimeout(() => {
        if (id !== null) sirenDone.add(id); // hard stop, whatever happens
        refresh();
        notify();
      }, SIREN_MAX_MS);
    }
  }
  if (want !== "siren") clearTimeout(sirenTimer);
}

/** The state of the cockpit: ids of the inbound calls that ring, id of the active block (or null). */
export function setAlarmState(next: { ringing: string[]; block: string | null }): void {
  ringing = next.ringing;
  blockId = next.block;
  for (const id of [...silencedCalls]) if (!ringing.includes(id)) silencedCalls.delete(id);
  for (const id of [...sirenDone]) if (id !== blockId) sirenDone.delete(id);
  refresh();
  notify();
}

/** The regulator answered or declined: stop ringing right now, before the back confirms. */
export function silenceRing(callId: string): void {
  silencedCalls.add(callId);
  refresh();
  notify();
}

/** The regulator pressed "Stop tram …": silence the siren right now. */
export function silenceSiren(): void {
  if (blockId !== null) sirenDone.add(blockId);
  refresh();
  notify();
}

/** True while something should sound but the audio is still locked (needs a click). */
export function soundBlocked(): boolean {
  return wanted() !== null && soundOut() === null;
}

export function onAlarmChange(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** Plays one sound of the lab (or nothing) outside the state machine; the cockpit's own loop resumes afterwards. */
export function previewSound(id: SoundId | null): void {
  if (voice) {
    voice.stop();
    voice = null;
  }
  pendingPreview = null;
  if (id !== null) {
    voice = play(SOUND_BY_ID[id], id);
    if (voice === null && SOUND_BY_ID[id].url) pendingPreview = id; // starts once the file is decoded
  } else refresh();
}

let testTimer: ReturnType<typeof setTimeout> | undefined;

/** "Test sound": the ringtone for 2 s, so the volume can be checked. Never cuts a real alarm. */
export function testSound(): void {
  if (wanted() !== null) return;
  if (isMuted()) {
    setMuted(false);
    notify();
  }
  unlockAudio();
  clearTimeout(testTimer);
  const begin = (triesLeft: number) => {
    if (wanted() !== null) return;
    if (soundOut() === null) {
      if (triesLeft > 0) testTimer = setTimeout(() => begin(triesLeft - 1), 100);
      return;
    }
    previewSound(chosenSound("ring").id);
    testTimer = setTimeout(() => previewSound(null), 2000);
  };
  begin(10);
}

/** Plays the notes of one cue on the master output (the mute switch silences it there). */
function renderCue(sink: { ctx: AudioContext; out: AudioNode }, id: CueId): void {
  const { ctx, out } = sink;
  const cue = CUE_BY_ID[id];
  const t0 = ctx.currentTime + 0.01;
  for (const n of cue.notes) {
    const start = t0 + n.at;
    const gain = ctx.createGain();
    // 8 ms attack, then an exponential fall: a soft pluck, no click at either end.
    gain.gain.setValueAtTime(0.0001, start);
    gain.gain.exponentialRampToValueAtTime(cue.level, start + 0.008);
    gain.gain.exponentialRampToValueAtTime(0.0001, start + n.dur + 0.05);
    gain.connect(out);
    for (const [mult, share] of [[1, 1], [2, 0.22]] as const) {
      const osc = ctx.createOscillator();
      osc.type = "sine";
      osc.frequency.value = n.freq * mult;
      const part = ctx.createGain();
      part.gain.value = share;
      osc.connect(part).connect(gain);
      osc.start(start);
      osc.stop(start + n.dur + 0.08);
      osc.onended = () => {
        part.disconnect();
        if (mult === 2) gain.disconnect();
      };
    }
  }
}

/**
 * One short feedback sound (the validation chime, the decline tick). Respects the mute switch, never starts the
 * audio by itself: the click or key press that calls this is the user gesture that unlocks it, like the other sounds.
 * Never call it for what Senna validates by itself.
 */
export function playCue(id: CueId): void {
  if (isMuted()) return;
  const sink = soundOut();
  if (sink) return renderCue(sink, id);
  unlockAudio(); // locked or suspended: the context resumes on this gesture, then the cue plays
  setTimeout(() => {
    const later = soundOut();
    if (later && !isMuted()) renderCue(later, id);
  }, 120);
}
