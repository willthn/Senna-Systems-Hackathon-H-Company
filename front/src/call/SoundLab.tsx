// Dev page (?sounds=1): listen to the candidate ringtones and alarms, and pick the ones the cockpit uses.
// The choice is kept in localStorage; the cockpit reads it each time a loop starts.
import { useEffect, useState } from "react";
import { playCue, previewSound } from "./alarms";
import { isMuted, setMuted, unlockAudio } from "./radio";
import { CUES, SOUNDS, chooseSound, chosenSound, type SoundGroup, type SoundId } from "./sounds";

const GROUPS: { group: SoundGroup; title: string; hint: string }[] = [
  { group: "ring", title: "Incoming call ringtone", hint: "Loops while a call rings, stops on Answer or Decline." },
  { group: "alarm", title: "Dangerous-order alarm", hint: "Loops while the block is active, 30 s at most." },
];

export function SoundLab() {
  const [playing, setPlaying] = useState<SoundId | null>(null);
  const [picked, setPicked] = useState<Record<SoundGroup, SoundId>>({
    ring: chosenSound("ring").id,
    alarm: chosenSound("alarm").id,
  });
  const [muted, setMutedState] = useState(isMuted());
  useEffect(() => () => previewSound(null), []);

  const toggle = (id: SoundId) => {
    unlockAudio(); // the click is the gesture; the context needs a moment to start
    if (playing === id) {
      previewSound(null);
      setPlaying(null);
      return;
    }
    setPlaying(id);
    setTimeout(() => previewSound(id), 150);
  };
  const pick = (id: SoundId, group: SoundGroup) => {
    chooseSound(id);
    setPicked((p) => ({ ...p, [group]: id }));
  };

  return (
    <div className="lab">
      <h1 className="lab-title">Sound lab</h1>
      <p className="lab-note">
        Press Play to listen (the page needs one click to unlock the audio), then pick one per group with “Use this”.
        The cockpit uses your choice from now on, in this browser.
      </p>
      <div className="lab-chosen">
        Chosen: ringtone <strong>{picked.ring}</strong> · alarm <strong>{picked.alarm}</strong>
        <button
          type="button"
          className="restartdemo"
          onClick={() => {
            setMuted(!muted);
            setMutedState(!muted);
          }}
        >
          {muted ? "Muted: unmute" : "Mute"}
        </button>
      </div>
      {GROUPS.map(({ group, title, hint }) => (
        <section key={group} className="lab-group">
          <h2 className="lab-h2">{title}</h2>
          <p className="lab-note">{hint}</p>
          {SOUNDS.filter((s) => s.group === group).map((s) => (
            <div key={s.id} className={`lab-row${picked[group] === s.id ? " lab-row-on" : ""}`}>
              <button type="button" className="lab-play" onClick={() => toggle(s.id)} aria-pressed={playing === s.id}>
                {playing === s.id ? "■ Stop" : "▶ Play"}
              </button>
              <span className="lab-id">{s.id}</span>
              <span className="lab-text">
                <span className="lab-name">{s.name}</span>
                <span className="lab-desc">{s.description}</span>
              </span>
              <label className="lab-use">
                <input type="radio" name={`use-${group}`} checked={picked[group] === s.id} onChange={() => pick(s.id, group)} />
                Use this
              </label>
            </div>
          ))}
        </section>
      ))}
      <section className="lab-group">
        <h2 className="lab-h2">Action cues</h2>
        <p className="lab-note">Played once when the person answers an approval (never for what Senna validates by itself). Muted when the speaker is off.</p>
        {CUES.map((c) => (
          <div key={c.id} className="lab-row">
            <button
              type="button"
              className="lab-play"
              onClick={() => {
                unlockAudio();
                setTimeout(() => playCue(c.id), 150);
              }}
            >
              ▶ Play
            </button>
            <span className="lab-id">{c.id}</span>
            <span className="lab-text">
              <span className="lab-name">{c.name}</span>
              <span className="lab-desc">{c.description}</span>
            </span>
          </div>
        ))}
      </section>
    </div>
  );
}
