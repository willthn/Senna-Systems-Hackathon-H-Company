// "Procedure plan": the procedure's checklist, shown as a message of the thread for a moment right after
// Confirm, then it flies into the Procedure slot of the Environment column (see LiveChat).
import { forwardRef } from "react";
import { Icon } from "../ui";
import { FlyerLanding } from "./Flyer";
import { shortStep } from "./procedureOptions";

export type CheckState = "todo" | "doing" | "done" | "alert";

export interface PlanStep {
  label: string;
  state: CheckState;
}

export interface PlanCardProps {
  title: string;
  steps: PlanStep[];
}

export const PlanCard = forwardRef<HTMLDivElement, PlanCardProps>(function PlanCard({ title, steps }, ref) {
  return (
    <section className="plan-card" ref={ref} aria-label="Procedure plan">
      <div className="plan-eyebrow">Procedure plan</div>
      <h2 className="plan-title">{title}</h2>
      <ol className="plan-steps">
        {steps.map((s, i) => (
          <li key={i} className={`plan-step plan-${s.state}`}>
            <span className="plan-box" aria-hidden="true">
              {s.state === "done" ? <Icon name="check" size={13} /> : <span className="plan-n">{i + 1}</span>}
            </span>
            <span className="plan-label" title={s.label}>{shortStep(s.label)}</span>
          </li>
        ))}
      </ol>
      {/* In flight: the card turns into the Environment's Procedure checklist (same classes, real size). */}
      <FlyerLanding>
        <ol className="envproc">
          {steps.map((s, i) => (
            <li key={i} className={`envproc-item envproc-${s.state}`}>
              <span className="envproc-box">
                {s.state === "done" && <Icon name="check" size={10} />}
                {s.state === "alert" && <Icon name="x" size={10} />}
              </span>
              <span className="envproc-text">
                <span className="envproc-label">{shortStep(s.label)}</span>
              </span>
            </li>
          ))}
        </ol>
      </FlyerLanding>
    </section>
  );
});
