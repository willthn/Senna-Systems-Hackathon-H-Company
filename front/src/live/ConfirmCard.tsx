// The ONE validation per tool, as a Claude-style question card: a short plain question a child understands,
// one line of information, Yes / No. The wording comes from our own templates (confirmTemplates.ts) filled with
// the structured fields, never from the agent's free sentence. A small chevron opens the details: a clean
// label / value table, the "What it is doing" schematic and, last, the agent's own note (trimmed).
// The countdown is a thin line and a small sentence.
// Presentation only: LiveChat sends the command; Enter / Esc are bound there when exactly one agent waits.
import { useState, type ReactNode } from "react";
import type { Action, ConfirmationRequested } from "@contrat/types";
import { Button, Icon, Spinner } from "../ui";
import { Collapse } from "./Collapse";
import { TARGET_LABEL } from "../actions/labels";
import { finalLabel } from "./plainSteps";
import { confirmView } from "./confirmTemplates";

export const CONFIRM_WAIT_S = 60;

/**
 * Seconds Senna takes to check the fields and validate by itself (SIV message, main courante), or null when
 * the regulator is the one who answers. `auto_confirm_s` is an optional field of ConfirmationRequested; it is
 * read through a cast so this compiles whether or not contrat/types.ts declares it yet.
 */
export function autoConfirmS(confirmation: ConfirmationRequested | null | undefined): number | null {
  const v = (confirmation as { auto_confirm_s?: number | null } | null | undefined)?.auto_confirm_s;
  return typeof v === "number" && v > 0 ? v : null;
}

/** The button the agent is about to press, from what it said ("final click on Valider") or its instruction. */
export const finalButton = finalLabel;

export interface ConfirmCardProps {
  action: Action;
  /** The agent's own sentence (action.confirmation_requested): only shown, trimmed, as "Agent's note" in the details. */
  summary?: string;
  /** What it filled in, keyed by the tool's French label. */
  fields: Record<string, string>;
  /** Seconds left before the click times out and counts as a refusal. */
  secondsLeft: number;
  busy?: boolean;
  /** Enter / Esc work (exactly one agent waits): shows the key hints. */
  keys?: boolean;
  /** Extra content of the details: the orchestration flow, the agent's notes. */
  details?: ReactNode;
  /** Senna validates by itself over this many seconds: no Yes / No, a "checking" line and a filling line. */
  autoSeconds?: number | null;
  /** The auto-validation is over: "Checked and validated by Senna ✓". */
  validated?: boolean;
  /** Opens the details at first render (gallery). */
  defaultOpen?: boolean;
  onAccept?: () => void;
  onRefuse?: () => void;
}

export function ConfirmCard({ action, summary, fields, secondsLeft, busy = false, keys = false, details, autoSeconds = null, validated = false, defaultOpen = false, onAccept, onRefuse }: ConfirmCardProps) {
  const [open, setOpen] = useState(defaultOpen);
  const button = finalLabel(action);
  const view = confirmView(action, fields, summary);
  const rows = view.rows;
  const left = Math.max(0, Math.ceil(secondsLeft));
  const fraction = Math.max(0, Math.min(1, secondsLeft / CONFIRM_WAIT_S));
  const auto = autoSeconds !== null || validated;
  const tone = left <= 10 ? "danger" : left <= 20 ? "warn" : "ok";
  const detailsId = `cc-details-${action.id}`;
  return (
    <section className="cc-confirm" data-confirm-card={action.id} aria-label={auto ? "Validation by Senna" : "Question for you"}>
      <div className="cc-head">
        <div className="cc-text">
          <h3 className="cc-question">{view.question}</h3>
          <p className="cc-info">{view.sub}</p>
        </div>
        <button type="button" className="cc-toggle" aria-expanded={open} aria-controls={detailsId} aria-label={open ? "Hide details" : "Show details"} onClick={() => setOpen((o) => !o)}>
          <Icon name={open ? "chevronDown" : "chevronRight"} size={14} />
        </button>
      </div>

      {auto ? (
        <>
          <div className={`cc-auto${validated ? " cc-auto-done" : ""}`} role="status">
            {validated ? (
              <>
                <span className="cc-auto-ok" aria-hidden="true"><Icon name="check" size={10} /></span>
                Checked and validated by Senna
              </>
            ) : (
              <>
                <Spinner size={12} />
                Senna is checking the fields…
              </>
            )}
          </div>
          <div className={`cc-line ${validated ? "cc-line-done" : "cc-line-auto"}`} aria-hidden="true">
            <span style={validated ? undefined : { animationDuration: `${autoSeconds}s` }} />
          </div>
        </>
      ) : (
        <>
        <div className="cc-actions">
          <Button
            variant="primary"
            size="md"
            className="cc-yes"
            disabled={busy}
            onClick={(e) => {
              e.currentTarget.blur();
              onAccept?.();
            }}
          >
            Yes{keys && <kbd className="cc-key">Enter</kbd>}
          </Button>
          <Button
            variant="secondary"
            size="md"
            className="cc-no"
            disabled={busy}
            onClick={(e) => {
              e.currentTarget.blur();
              onRefuse?.();
            }}
          >
            No{keys && <kbd className="cc-key">Esc</kbd>}
          </Button>
          <span className="cc-note" role="timer" aria-label={`${left} seconds left to answer`}>
            No answer in {left} s counts as No
          </span>
        </div>
        <div className={`cc-line cc-line-${tone}`} aria-hidden="true">
          <span style={{ width: `${fraction * 100}%` }} />
        </div>
        </>
      )}

      <Collapse open={open} id={detailsId}>
        <div className="cc-details">
          {rows.length > 0 && (
            <dl className="cc-fields" aria-label="What Senna filled in">
              {rows.map(({ label, value }, i) => (
                <div className="cc-field" key={`${label}-${i}`}>
                  <dt>{label}</dt>
                  <dd>{value}</dd>
                </div>
              ))}
            </dl>
          )}
          {details}
          <p className="cc-about">
            {auto ? (
              <>Senna checks the fields against the {TARGET_LABEL[action.target]} form, then{button ? <> presses <b>“{button}”</b></> : " goes on"} by itself.</>
            ) : (
              <>Nothing is sent to the {TARGET_LABEL[action.target]} until you say Yes.{button ? <> Senna then presses <b>“{button}”</b>.</> : null}</>
            )}
          </p>
          {view.note && <p className="cc-note-agent"><span>Agent’s note</span> {view.note}</p>}
        </div>
      </Collapse>
    </section>
  );
}
