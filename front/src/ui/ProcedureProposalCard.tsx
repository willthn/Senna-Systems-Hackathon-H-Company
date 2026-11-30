import type { Procedure } from "@contrat/types";
import { Badge, type BadgeTone } from "./Badge";
import { Button } from "./Button";

export type ProcedureProposalState = "proposed" | "confirmed" | "changed";
export type Severity = "low" | "medium" | "high" | "critical";

const SEVERITY: Record<Severity, { tone: BadgeTone; label: string }> = {
  low: { tone: "neutral", label: "Low severity" },
  medium: { tone: "warn", label: "Medium severity" },
  high: { tone: "danger", label: "High severity" },
  critical: { tone: "danger", label: "Critical" },
};

export interface ProcedureProposalCardProps {
  procedure: Pick<Procedure, "title" | "summary">;
  /** Why this procedure: the facts picked out of the call, as pills. */
  facts?: string[];
  /** Not assessed yet: no badge. */
  severity?: Severity;
  state?: ProcedureProposalState;
  onConfirm?: () => void;
  onChange?: () => void;
  /** A command was sent and the answer is awaited. */
  busy?: boolean;
  className?: string;
}

/** The procedure Senna proposes after the call. Folds into one line once decided. */
export function ProcedureProposalCard({
  procedure,
  facts = [],
  severity,
  state = "proposed",
  onConfirm,
  onChange,
  busy = false,
  className,
}: ProcedureProposalCardProps) {
  if (state === "confirmed") {
    return (
      <div className={["proposal-line", "proposal-line-ok", className].filter(Boolean).join(" ")}>
        <span>
          Procedure confirmed: <strong>{procedure.title}</strong>
        </span>
      </div>
    );
  }
  if (state === "changed") {
    return (
      <div className={["proposal-line", className].filter(Boolean).join(" ")}>
        <span>
          Another procedure requested instead of <strong>{procedure.title}</strong>
        </span>
      </div>
    );
  }
  const sev = severity !== undefined ? SEVERITY[severity] : null;
  return (
    <section className={["proposal", className].filter(Boolean).join(" ")}>
      <div className="proposal-head">
        <span className="proposal-title">{procedure.title}</span>
        {sev !== null && <Badge tone={sev.tone}>{sev.label}</Badge>}
      </div>
      <p className="proposal-summary">{procedure.summary}</p>
      {facts.length > 0 && (
        <div className="proposal-why">
          <span className="proposal-why-label">Why</span>
          <div className="proposal-pills">
            {facts.map((f) => (
              <span key={f} className="proposal-pill">{f}</span>
            ))}
          </div>
        </div>
      )}
      <div className="proposal-footer">
        <Button variant="primary" size="md" onClick={onConfirm} disabled={busy}>
          Confirm
        </Button>
        <Button variant="secondary" size="md" onClick={onChange} disabled={busy}>
          Change procedure
        </Button>
      </div>
    </section>
  );
}
