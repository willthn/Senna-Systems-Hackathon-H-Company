import { next, pause, play, reset, setSpeed } from "../bus";
import { useBusStatus } from "../bus";
import { Button, Icon, IconButton } from "../ui";

const SPEEDS = [1, 2, 4] as const;

export function DemoBar() {
  const sim = useBusStatus((s) => s.sim);
  const playing = sim.status === "playing";
  const ended = sim.status === "ended";

  return (
    <div className="demobar">
      <IconButton
        tone="ink"
        size="sm"
        icon={<Icon name={playing ? "pause" : "play"} size={14} />}
        label={playing ? "Pause" : "Play"}
        onClick={() => (playing ? pause() : play())}
      />
      <IconButton
        tone="neutral"
        size="sm"
        icon={<Icon name="skipForward" size={14} />}
        label="Next event"
        onClick={next}
        disabled={ended}
      />
      <div className="seg">
        {SPEEDS.map((s) => (
          <Button
            key={s}
            size="sm"
            variant={sim.speed === s ? "secondary" : "ghost"}
            onClick={() => setSpeed(s)}
          >
            x{s}
          </Button>
        ))}
      </div>
      <IconButton
        tone="neutral"
        size="sm"
        icon={<Icon name="x" size={14} />}
        label="Reset"
        onClick={reset}
      />
      <span className="demobar-progress">
        {sim.index} / {sim.total}
        {sim.nextTs !== null ? `  ·  next ${sim.nextTs}` : ""}
      </span>
    </div>
  );
}
