import { Icon } from "./icons";

/** Bar shown while an alarm is due but the browser keeps the audio locked: any click unlocks it. */
export function SoundBar({ onClick }: { onClick?: () => void }) {
  return (
    <button type="button" className="soundbar" role="alert" onClick={onClick}>
      <span aria-hidden="true">🔇</span> Sound is off — click anywhere to enable
    </button>
  );
}

/** Discreet speaker switch: mutes the ringtone, the siren and the radio. */
export function SoundToggle({ muted, onToggle }: { muted: boolean; onToggle?: () => void }) {
  return (
    <button
      type="button"
      className="soundtoggle"
      onClick={onToggle}
      aria-pressed={muted}
      aria-label={muted ? "Unmute sound" : "Mute sound"}
      title={muted ? "Sound is off" : "Sound is on"}
    >
      <Icon name={muted ? "volumeOff" : "volume"} size={14} />
    </button>
  );
}
