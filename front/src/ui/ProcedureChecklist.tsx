import type { ActionTarget } from "@contrat/types";
import { Badge } from "./Badge";
import { TARGET_LABEL } from "./labels";

export type ProcedureStepState = "todo" | "doing" | "done" | "verified";

export interface ProcedureChecklistStep {
  label: string;
  state: ProcedureStepState;
  /** The action that carries this step out, if any. Steps with an action follow it. */
  action?: { title: string; target?: ActionTarget };
  /** Shown when state is "verified", e.g. "Verified in SAEIV". */
  verifiedLabel?: string;
}

export interface ProcedureChecklistProps {
  steps: ProcedureChecklistStep[];
  /** Steps with no action can be ticked by hand. */
  onToggle?: (index: number) => void;
  className?: string;
}

/** Procedure steps in order, each with its linked action and its progress. */
export function ProcedureChecklist({ steps, onToggle, className }: ProcedureChecklistProps) {
  return (
    <ol className={["pcl", className].filter(Boolean).join(" ")}>
      {steps.map((step, i) => {
        const manual = step.action === undefined && onToggle !== undefined;
        const settled = step.state === "done" || step.state === "verified";
        return (
          <li key={i} className={`pcl-item pcl-${step.state}`}>
            <button
              type="button"
              className="pcl-box"
              aria-label={manual ? (settled ? "Mark as not done" : "Mark as done") : step.state}
              aria-pressed={manual ? settled : undefined}
              disabled={!manual}
              onClick={manual ? () => onToggle(i) : undefined}
            >
            </button>
            <div className="pcl-main">
              <div className="pcl-line">
                <span className="pcl-label">{step.label}</span>
                {step.state === "doing" && <span className="pcl-state">In progress</span>}
                {step.state === "verified" && <Badge tone="ok">{step.verifiedLabel ?? "Verified"}</Badge>}
              </div>
              {step.action !== undefined && (
                <div className="pcl-action">
                  {step.action.target !== undefined && <span className="pcl-target">{TARGET_LABEL[step.action.target]}</span>}
                  <span>{step.action.title}</span>
                </div>
              )}
            </div>
          </li>
        );
      })}
    </ol>
  );
}
