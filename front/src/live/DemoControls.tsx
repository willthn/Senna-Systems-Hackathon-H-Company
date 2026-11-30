// Top-left tools of the live cockpit: the speaker switch and, with a real back, "Restart demo".
import { useEffect, useState } from "react";
import { useCockpit } from "../bus";
import { testSound } from "../call/alarms";
import { toggleMute, useCallUi } from "../call/engine";
import { SoundToggle } from "../ui";
import { demoAvailable, noteIncident, resetDemo, useDemo } from "./demo";

function RestartDemo() {
  const incident = useCockpit((s) => s.state.incident);
  const status = useDemo((s) => s.status);
  const [asking, setAsking] = useState(false);
  useEffect(() => setAsking(false), [incident?.incident_id]);

  if (!demoAvailable || status === "unsupported" || (incident === null && status !== "starting" && status !== "resetting")) return null;
  if (status === "starting" || status === "resetting") return <span className="restartdemo-confirm">Restarting…</span>;
  if (asking) {
    return (
      <span className="restartdemo-confirm">
        Restart?
        <button type="button" className="restartdemo restartdemo-yes" onClick={() => { setAsking(false); void resetDemo(); }}>
          Yes
        </button>
        <button type="button" className="restartdemo" onClick={() => setAsking(false)}>
          No
        </button>
      </span>
    );
  }
  return (
    <button type="button" className="restartdemo" onClick={() => setAsking(true)} title="Reset everything and go back to the welcome screen">
      Restart demo
    </button>
  );
}

export function DemoControls() {
  const muted = useCallUi((s) => s.muted);
  const incident = useCockpit((s) => s.state.incident);
  useEffect(() => noteIncident(incident !== null), [incident]);
  return (
    <span className="col-tools">
      <RestartDemo />
      <button type="button" className="restartdemo" onClick={testSound} title="Play the ringtone for 2 s to check the volume">
        Test sound
      </button>
      <SoundToggle muted={muted} onToggle={toggleMute} />
    </span>
  );
}
