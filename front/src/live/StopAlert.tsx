// The dangerous-order alert (tram 1015 cleared into an occupied section) as a red-bordered card, in the
// old SafetyAlertMessage style: it sits in the middle column above the chat box, never over the page.
// What happened, a big STOP button and, when the back armed one, a discreet countdown after which Senna
// stops the tram by itself. Once stopped (by the regulator or by Senna) the same card turns green and
// short: it says what happens next. The red edge pulses softly (still with prefers-reduced-motion).
// Presentation only: LiveChat sends block.stop.
import type { Block, Incident } from "@contrat/types";
import { Icon } from "../ui";
import "./stopalert.css";

export interface StopAlertViewProps {
  block: Block;
  /** Kept for callers that still pass it; the card no longer draws the second tram. */
  incident?: Incident | null;
  /** Seconds left before Senna stops the tram by itself; null when no automatic stop is armed. */
  secondsLeft: number | null;
  /** The STOP button was pressed, the back has not answered yet. */
  stopping?: boolean;
  onStop?: () => void;
  className?: string;
}

/** The one short line of the red card: "Tram 1015 was told to pass a red signal, but tram 1022 is stopped ahead."
 *  The back's `explanation` is the long version (stop names, track, passengers); the occupant is read from it. */
export function alertLine(block: Block): string {
  const occupant = /\bby tram (\w+)/.exec(block.explanation)?.[1];
  return occupant
    ? `Tram ${block.vehicle} was told to pass a red signal, but tram ${occupant} is stopped ahead.`
    : `Tram ${block.vehicle} was told to pass a red signal, but the section ahead is occupied.`;
}

export function StopAlertView({ block, secondsLeft, stopping = false, onStop, className }: StopAlertViewProps) {
  const cls = (tone: string) => ["stopal", tone, className].filter(Boolean).join(" ");

  if (block.status === "cleared") {
    const bySenna = block.stopped_by === "senna";
    return (
      <section className={cls("stopal-ok")} role="status">
        <div className="stopal-head">
          <span className="stopal-icon stopal-icon-ok" aria-hidden="true">
            <Icon name="check" size={16} />
          </span>
          <h2 className="stopal-title">Tram {block.vehicle} stopped</h2>
        </div>
        <p className="stopal-text">
          {bySenna
            ? `No decision in time: Senna stopped it and called the driver.`
            : `Senna called the driver to confirm.`}
        </p>
        <p className="stopal-next">Next: check and validate the cancellation of the pass order.</p>
      </section>
    );
  }

  const armed = secondsLeft !== null && block.auto_stop_s !== null && block.auto_stop_s !== undefined && block.auto_stop_s > 0;
  const left = secondsLeft ?? 0;
  const expired = armed && left <= 0;
  return (
    <section className={cls("stopal-red")} role="alertdialog" aria-label={block.title}>
      <div className="stopal-head">
        <span className="stopal-icon" aria-hidden="true">
          <Icon name="alertTriangle" size={16} />
        </span>
        <h2 className="stopal-title">{block.title}</h2>
      </div>
      <p className="stopal-text" title={block.explanation}>{alertLine(block)}</p>

      <button type="button" className="stopal-stop" disabled={stopping || expired} onClick={onStop}>
        {stopping || expired ? `Stopping tram ${block.vehicle}…` : `STOP TRAM ${block.vehicle}`}
      </button>

      {armed && (
        <div className="stopal-count" role="timer">
          <div className="stopal-bar" aria-hidden="true">
            <span style={{ width: `${Math.max(0, Math.min(1, left / (block.auto_stop_s as number))) * 100}%` }} />
          </div>
          <p className="stopal-count-text">
            {expired ? "No decision: Senna is stopping the tram" : `Senna stops the tram by itself in ${Math.ceil(left)}…`}
          </p>
        </div>
      )}
    </section>
  );
}
