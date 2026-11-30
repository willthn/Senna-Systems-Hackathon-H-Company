// An INFORMATION bar for the dock above the chat box: the same dark family as the context approval bar (SuggestPopup,
// ValidationBar) and the same type sizes, but it asks nothing: no Yes / No, only a label, a title, one short line,
// an optional pulsing icon and a tiny × to dismiss. It never blocks anything: approvals sit below it and keep their place.
// `InfoSlot` shows / hides it with a light slide (height + fade, Collapse) so the dock never jumps; with reduced
// motion it just appears and goes.
import type { ReactNode } from "react";
import { Icon } from "../ui";
import { Collapse } from "./Collapse";
import "./popup.css";

export interface InfoBarProps {
  /** Small caps line, e.g. "Senna is calling". */
  label: string;
  title: string;
  /** One very short line. */
  text?: string;
  /** Pulsing icon on the left (default: none). */
  icon?: ReactNode;
  onDismiss?: () => void;
}

export function InfoBar({ label, title, text, icon, onDismiss }: InfoBarProps) {
  return (
    <section className="sp-card sp-infobar" role="status" aria-label={label}>
      {icon !== undefined && (
        <span className="sp-info-icon" aria-hidden="true">
          {icon}
        </span>
      )}
      <div className="sp-text">
        <div className="sp-eyebrow">{label}</div>
        <h2 className="sp-title">{title}</h2>
        {text && <p className="sp-info">{text}</p>}
      </div>
      {onDismiss && (
        <button type="button" className="sp-info-x" onClick={onDismiss} aria-label="Dismiss" title="Dismiss">
          <Icon name="x" size={12} />
        </button>
      )}
    </section>
  );
}

/** Always in the dock: the slot takes no room (and no gap) until the bar slides in. `bar` keeps its last value while it slides out. */
export function InfoSlot({ show, bar }: { show: boolean; bar: ReactNode }) {
  return (
    <div className="info-slot">
      <Collapse open={show && bar !== null}>
        <div className="info-pad">{bar}</div>
      </Collapse>
    </div>
  );
}
