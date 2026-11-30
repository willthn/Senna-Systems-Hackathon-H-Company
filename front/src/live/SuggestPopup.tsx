// The context approval bar: the procedure Senna suggests, as a black card that sits in the middle column,
// centred, right above the chat box (not a modal: the thread stays readable and usable while the call goes on).
// Label and title with the confidence pill on top, then Confirm (green) / Decline / "Other procedure" on their
// own row. Presentation only: the cockpit decides what Confirm does (see LiveChat). `SuggestCard` is also what
// flies into the Environment column, frozen (the buttons fade out at take-off); its landing face is the
// Environment's own "Context" row, so the black card turns into the light row without a jump.
import { forwardRef } from "react";
import type { Procedure } from "@contrat/types";
import { Button } from "../ui";
import { confidencePercent } from "./EnvContext";
import { useCountUp } from "./useCountUp";
import { FlyerLanding } from "./Flyer";
import { ProcedureMenu } from "./ProcedureMenu";
import type { ProcedureOption } from "./procedureOptions";
import "./popup.css";

export interface SuggestCardProps {
  procedure: Procedure;
  /** A frozen copy (the one that flies away): same look, nothing clickable. */
  frozen?: boolean;
  busy?: boolean;
  onAccept?: () => void;
  onRefuse?: () => void;
  onChoose?: (option: ProcedureOption) => void;
}

export const SuggestCard = forwardRef<HTMLDivElement, SuggestCardProps>(function SuggestCard(
  { procedure, frozen = false, busy = false, onAccept, onRefuse, onChoose },
  ref,
) {
  const confidence = confidencePercent(procedure);
  const shown = useCountUp(confidence); // counts when the confidence is updated while the bar is on screen
  return (
    <div className={`sp-card${frozen ? " sp-frozen" : ""}`} ref={ref} role="group" aria-label="Context approval">
      <div className="sp-text">
        <div className="sp-eyebrow">Context approval</div>
        <div className="sp-main">
          <h2 className="sp-title">{procedure.title}</h2>
          {confidence !== null && (
            <span className="sp-pill num" title={procedure.confidence_why ?? "How sure Senna is that this is the right procedure"}>
              {shown}%
            </span>
          )}
        </div>
      </div>
      <div className="sp-actions">
        <Button
          variant="primary"
          className="sp-accept"
          disabled={busy || frozen}
          onClick={(e) => {
            e.currentTarget.blur();
            onAccept?.();
          }}
        >
          Confirm
        </Button>
        <Button
          variant="secondary"
          className="sp-refuse"
          disabled={busy || frozen}
          onClick={(e) => {
            e.currentTarget.blur();
            onRefuse?.();
          }}
        >
          Decline
        </Button>
        <span className="sp-menu">
          <ProcedureMenu procedure={procedure} disabled={busy || frozen} onChoose={(o) => onChoose?.(o)} />
        </span>
      </div>
      {frozen && (
        <FlyerLanding>
          <div className="envctx">
            <span className="envctx-title">{procedure.title}</span>
            {confidence !== null && <span className="envctx-pill num">{shown}%</span>}
          </div>
        </FlyerLanding>
      )}
    </div>
  );
});

/** The bar, placed by its parent (LiveChat puts it in the dock, above the chat box). */
export function SuggestPopup(props: SuggestCardProps & { cardRef?: React.Ref<HTMLDivElement> }) {
  const { cardRef, ...card } = props;
  return (
    <div className="sp-slot">
      <SuggestCard ref={cardRef} {...card} />
    </div>
  );
}
