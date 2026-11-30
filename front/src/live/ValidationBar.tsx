// The validation question, in the dock above the chat box: the same black bar as the context approval (SuggestPopup),
// so every decision the regulator takes arrives at the same place and looks the same. Restrained on purpose: the
// tool chip and title of the box it is about (the box is outlined in the thread), one plain question, one line of
// information, Yes / No (Enter / Esc) and the countdown as a thin line.
// No details here (the question's wording comes from confirmTemplates.ts, never from the agent's free sentence).
// Presentation only: LiveChat sends the command and binds Enter / Esc.
import type { Action } from "@contrat/types";
import { Button } from "../ui";
import { chipLabel, chipTitle } from "./toolChip";
import { CONFIRM_WAIT_S } from "./ConfirmCard";
import { confirmView } from "./confirmTemplates";
import "./popup.css";

export interface ValidationBarProps {
  action: Action;
  /** The agent's own sentence (action.confirmation_requested): only used by the wording templates. */
  summary?: string;
  /** What the agent filled in, keyed by the tool's French label. */
  fields: Record<string, string>;
  /** Seconds left before the click times out and counts as a refusal. */
  secondsLeft: number;
  busy?: boolean;
  /** Enter / Esc answer this question: shows the key hints. */
  keys?: boolean;
  /** Which question this is, when several wait ("1 of 3"). */
  position?: { n: number; of: number };
  onAccept?: () => void;
  onRefuse?: () => void;
}

export function ValidationBar({ action, summary, fields, secondsLeft, busy = false, keys = false, position, onAccept, onRefuse }: ValidationBarProps) {
  const view = confirmView(action, fields, summary);
  const left = Math.max(0, Math.ceil(secondsLeft));
  const fraction = Math.max(0, Math.min(1, secondsLeft / CONFIRM_WAIT_S));
  const tone = left <= 10 ? "danger" : left <= 20 ? "warn" : "ok";
  const many = position !== undefined && position.of > 1;
  return (
    // Keyed by the action: the next question slides in again at the same spot.
    <div className="sp-slot" key={action.id}>
      <section className="sp-card sp-valid" data-confirm-card={action.id} role="group" aria-label="Question for you">
        <div className="sp-text">
          {/* The same tool chip and title as the box of the thread this question is about (it is outlined there). */}
          <div className="sp-ref" data-validation-for={action.id}>
            <span className="sp-chip" title={chipTitle(action.target)}>{chipLabel(action.target)}</span>
            <span className="sp-ref-title" title={action.title}>{action.title}</span>
            {many && <span className="sp-ref-count">{position.n} of {position.of}</span>}
          </div>
          <h2 className="sp-title">{view.question}</h2>
          {view.sub && <p className="sp-info">{view.sub}</p>}
        </div>
        <div className="sp-actions">
          <Button
            variant="primary"
            className="sp-accept"
            disabled={busy}
            onClick={(e) => {
              e.currentTarget.blur();
              onAccept?.();
            }}
          >
            Yes{keys && <kbd className="sp-key">Enter</kbd>}
          </Button>
          <Button
            variant="secondary"
            className="sp-refuse"
            disabled={busy}
            onClick={(e) => {
              e.currentTarget.blur();
              onRefuse?.();
            }}
          >
            No{keys && <kbd className="sp-key">Esc</kbd>}
          </Button>
          <span className="sp-note" role="timer" aria-label={`${left} seconds left to answer`}>
            No answer in {left} s counts as No
          </span>
        </div>
        <div className={`sp-line sp-line-${tone}`} aria-hidden="true">
          <span style={{ width: `${fraction * 100}%` }} />
        </div>
      </section>
    </div>
  );
}
