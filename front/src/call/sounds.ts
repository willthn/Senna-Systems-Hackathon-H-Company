// The sounds of the cockpit's alarms, synthesized sample by sample (no asset). Each one renders ONE
// loop into a buffer; the player (alarms.ts) loops that buffer on the audio thread, so a sound keeps
// going when the tab is in the background and stops the instant it is told to. The choice of
// ringtone and alarm is kept in localStorage (see the sound lab, ?sounds=1).

export type SoundGroup = "ring" | "alarm";
export type SoundId = "R0" | "R1" | "R2" | "R3" | "R4" | "R5" | "R6" | "A1" | "A2" | "A3" | "A4";

export interface SoundDef {
  id: SoundId;
  group: SoundGroup;
  name: string;
  description: string;
  /** Output level once the loop is normalised to a peak of 1. */
  level: number;
  /** One loop, mono, samples in [-1, 1]. Synthesized sounds only. */
  render?(sampleRate: number): Float32Array;
  /** Or an audio file (public/), decoded once and looped. */
  url?: string;
}

const TAU = Math.PI * 2;

/** Adds `f(t)` (t in seconds since `start`) over [start, start + dur), with a short fade at both ends. */
function paint(out: Float32Array, sr: number, start: number, dur: number, f: (t: number) => number, fade = 0.006): void {
  const a = Math.round(start * sr);
  const n = Math.round(dur * sr);
  for (let i = 0; i < n && a + i < out.length; i += 1) {
    const t = i / sr;
    const env = Math.min(1, t / fade, (dur - t) / fade);
    out[a + i] += f(t) * Math.max(0, env);
  }
}

const sine = (f: number, t: number) => Math.sin(TAU * f * t);

/** Metal-ish strike: a few inharmonic partials that die away. */
const strike = (base: number, t: number, decay: number) =>
  (sine(base, t) + 0.6 * sine(base * 2.76, t) * Math.exp(-t * decay * 0.6) + 0.35 * sine(base * 5.4, t) * Math.exp(-t * decay * 1.3)) *
  Math.exp(-t * decay);

function normalise(out: Float32Array): Float32Array {
  let peak = 0;
  for (const v of out) peak = Math.max(peak, Math.abs(v));
  if (peak > 0) for (let i = 0; i < out.length; i += 1) out[i] /= peak;
  // A 3 ms fade at both ends so the loop point never clicks.
  const edge = Math.min(Math.floor(out.length / 2), 140);
  for (let i = 0; i < edge; i += 1) {
    const g = i / edge;
    out[i] *= g;
    out[out.length - 1 - i] *= g;
  }
  return out;
}

const make = (seconds: number, sr: number) => new Float32Array(Math.round(seconds * sr));

export const SOUNDS: SoundDef[] = [
  {
    id: "R0",
    group: "ring",
    name: "Senna trill (file)",
    description: "Office-phone trill from a recorded file: 2 s of two-tone trill, 0.5 s of silence, looped.",
    level: 1,
    url: `${import.meta.env.BASE_URL}sounds/ring-senna.wav?v=2`,
  },
  {
    id: "R1",
    group: "ring",
    name: "Classic bell telephone",
    description: "Electromechanical bell, ring-ring then a pause (25 Hz amplitude modulation).",
    level: 0.3,
    render(sr) {
      const out = make(3.4, sr);
      const ring = (t: number) => {
        const am = 0.55 + 0.45 * Math.sin(TAU * 25 * t);
        return am * (sine(1040, t) + 0.8 * sine(1330, t) + 0.25 * sine(2080, t));
      };
      paint(out, sr, 0, 0.5, ring);
      paint(out, sr, 0.72, 0.5, ring);
      return normalise(out);
    },
  },
  {
    id: "R2",
    group: "ring",
    name: "Old rotary bell",
    description: "Clapper striking the bells: ding-ding-ding-ding, fast, then a pause.",
    level: 0.32,
    render(sr) {
      const out = make(2.6, sr);
      for (let k = 0; k < 8; k += 1) paint(out, sr, k * 0.085, 0.3, (t) => strike(k % 2 === 0 ? 1750 : 2150, t, 22), 0.002);
      return normalise(out);
    },
  },
  {
    id: "R3",
    group: "ring",
    name: "Modern digital trill",
    description: "Fast warble between 1.3 and 1.7 kHz, twice, then a pause.",
    level: 0.22,
    render(sr) {
      const out = make(2.6, sr);
      const trill = (t: number) => {
        // Phase-continuous warble: the frequency flips between 1300 and 1700 Hz 12 times a second.
        const flips = Math.floor(t * 24);
        const f = flips % 2 === 0 ? 1300 : 1700;
        return Math.sin(TAU * (f * t + (flips % 2 === 0 ? 0 : 0.37)));
      };
      paint(out, sr, 0, 0.8, trill, 0.01);
      paint(out, sr, 1.0, 0.8, trill, 0.01);
      return normalise(out);
    },
  },
  {
    id: "R4",
    group: "ring",
    name: "Continuous ring",
    description: "Steady 440 + 480 Hz tone: 2 s on, 0.3 s off, no real pause.",
    level: 0.22,
    render(sr) {
      const out = make(2.3, sr);
      paint(out, sr, 0, 2.0, (t) => sine(440, t) + sine(480, t), 0.015);
      return normalise(out);
    },
  },
  {
    id: "R5",
    group: "ring",
    name: "Office melody",
    description: "Four soft ascending notes, then a pause, repeating.",
    level: 0.3,
    render(sr) {
      const out = make(2.2, sr);
      [523.25, 659.25, 783.99, 1046.5].forEach((f, k) =>
        paint(out, sr, k * 0.24, 0.32, (t) => (sine(f, t) + 0.3 * sine(f * 2, t)) * Math.exp(-t * 7), 0.01),
      );
      return normalise(out);
    },
  },
  {
    id: "R6",
    group: "ring",
    name: "Radio / PCC call tone",
    description: "Two rising beeps, twice, then a pause.",
    level: 0.26,
    render(sr) {
      const out = make(2.2, sr);
      for (const base of [0, 0.5]) {
        paint(out, sr, base, 0.13, (t) => sine(1000, t), 0.004);
        paint(out, sr, base + 0.2, 0.13, (t) => sine(1400, t), 0.004);
      }
      return normalise(out);
    },
  },
  {
    id: "A1",
    group: "alarm",
    name: "Two-tone siren sweep",
    description: "Wail gliding between 660 and 880 Hz, never silent.",
    level: 0.34,
    render(sr) {
      const out = make(1.6, sr);
      let phase = 0;
      for (let i = 0; i < out.length; i += 1) {
        const t = i / sr;
        // 0.8 s on 880 Hz, 0.8 s on 660 Hz, each followed by a 0.12 s glide to the other.
        const tp = t % 1.6;
        const glide = (from: number, to: number, at: number) => from + (to - from) * Math.min(1, Math.max(0, (tp - at) / 0.12));
        const f = tp < 0.8 ? glide(880, 660, 0.68) : glide(660, 880, 1.48);
        phase += (TAU * f) / sr;
        out[i] = Math.sin(phase) + 0.5 * Math.sin(2 * phase) + 0.25 * Math.sin(3 * phase);
      }
      return normalise(out);
    },
  },
  {
    id: "A2",
    group: "alarm",
    name: "Klaxon",
    description: "Square 440 Hz pulses, two blasts then a short gap.",
    level: 0.26,
    render(sr) {
      const out = make(0.9, sr);
      const blast = (t: number) => (Math.sin(TAU * 440 * t) >= 0 ? 1 : -1);
      paint(out, sr, 0, 0.3, blast, 0.008);
      paint(out, sr, 0.42, 0.3, blast, 0.008);
      return normalise(out);
    },
  },
  {
    id: "A3",
    group: "alarm",
    name: "Fire-alarm bell",
    description: "Continuous hammering on a bell, ten strikes a second.",
    level: 0.36,
    render(sr) {
      const out = make(1.0, sr);
      for (let k = 0; k < 10; k += 1) paint(out, sr, k * 0.1, 0.25, (t) => strike(1500, t, 14), 0.001);
      return normalise(out);
    },
  },
  {
    id: "A4",
    group: "alarm",
    name: "Industrial buzzer + beeps",
    description: "Low buzzer, then three high beeps, then a gap.",
    level: 0.3,
    render(sr) {
      const out = make(1.7, sr);
      paint(out, sr, 0, 0.6, (t) => {
        const saw = 2 * ((150 * t) % 1) - 1;
        return saw + 0.4 * Math.sin(TAU * 75 * t);
      }, 0.01);
      for (let k = 0; k < 3; k += 1) paint(out, sr, 0.75 + k * 0.2, 0.1, (t) => sine(1000, t), 0.004);
      return normalise(out);
    },
  },
];

export const SOUND_BY_ID: Record<SoundId, SoundDef> = Object.fromEntries(SOUNDS.map((s) => [s.id, s])) as Record<SoundId, SoundDef>;

export const DEFAULT_SOUND: Record<SoundGroup, SoundId> = { ring: "R0", alarm: "A2" };
// v2: the choices stored while the first defaults were being tried are ignored.
const KEY: Record<SoundGroup, string> = { ring: "senna.sound.v2.ring", alarm: "senna.sound.v2.alarm" };

/** The sound chosen in the lab for this group (default: R0 / A2). A stored id that no longer exists is ignored. */
export function chosenSound(group: SoundGroup): SoundDef {
  try {
    const id = localStorage.getItem(KEY[group]) as SoundId | null;
    if (id && Object.hasOwn(SOUND_BY_ID, id) && SOUND_BY_ID[id].group === group) return SOUND_BY_ID[id];
  } catch {
    /* storage blocked: default */
  }
  return SOUND_BY_ID[DEFAULT_SOUND[group]];
}

export function chooseSound(id: SoundId): void {
  try {
    localStorage.setItem(KEY[SOUND_BY_ID[id].group], id);
  } catch {
    /* ignore */
  }
}

// ------------------------------------------------------------------------------ one-shot cues
// Small feedback sounds of the cockpit (not loops, not alarms): played once, through the same master output as
// the alarms, so the mute switch and the volume apply. Synthesized from a few soft sine notes (no asset).

export type CueId = "yes" | "no";

export interface CueDef {
  id: CueId;
  name: string;
  description: string;
  /** Peak gain of the loudest note (the master output comes on top). */
  level: number;
  notes: { freq: number; at: number; dur: number }[];
}

export const CUES: CueDef[] = [
  {
    id: "yes",
    name: "Validation chime",
    description: "The person says Yes to an action: a soft two-note rise (E5 then B5), about 230 ms.",
    level: 0.075,
    notes: [
      { freq: 659.25, at: 0, dur: 0.14 },
      { freq: 987.77, at: 0.075, dur: 0.16 },
    ],
  },
  {
    id: "no",
    name: "Decline tick",
    description: "The person says No: one very soft, low tick, about 90 ms.",
    level: 0.04,
    notes: [{ freq: 330, at: 0, dur: 0.09 }],
  },
];

export const CUE_BY_ID: Record<CueId, CueDef> = Object.fromEntries(CUES.map((c) => [c.id, c])) as Record<CueId, CueDef>;
