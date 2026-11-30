// "Procedure" block of the Environment column: the validated procedure's checklist, compact. A step ticks
// itself when it is done (heard in the call, or its action verified) and can be ticked by hand.
import { useEffect, useMemo, useState } from "react";
import { sendCommand, useCockpit } from "../bus";
import { Icon } from "../ui";
import { heardInCall, incidentCall, procedureSteps } from "../thread/derive";
import { EnvEmpty, EnvSection } from "./EnvSection";
import { shortStep } from "./procedureOptions";
import { stepIndexOf, useHoverStep } from "./hoverStep";

export type EnvCheckState = "todo" | "doing" | "done" | "alert";
type CheckState = EnvCheckState;
const CHECK_STATE = { done: "done", current: "doing", failed: "alert", pending: "todo" } as const;

export function EnvProcedure() {
  const { incident, procedure, block, calls, actions } = useCockpit((s) => s.state);
  const currentTurn = useCockpit((s) => s.currentTurn);
  const partials = useCockpit((s) => s.partialTranscripts);
  const procedureId = procedure?.procedure_id ?? null;
  // Local echo of a tick, until the back's event comes back.
  const [manual, setManual] = useState<Record<number, boolean>>({});
  useEffect(() => setManual({}), [procedureId]);

  const call = incidentCall(calls, incident);
  const heard = useMemo(
    () => heardInCall(call, call ? currentTurn[call.id] : null, call ? partials[call.id] : undefined),
    [call, currentTurn, partials],
  );

  const confirmed = procedure?.status === "confirmed";
  const steps: { label: string; state: CheckState }[] =
    procedure && confirmed
      ? procedureSteps({ procedure, actions, block, heard }).map((s, i) => {
          let state: CheckState = CHECK_STATE[s.state as keyof typeof CHECK_STATE] ?? "todo";
          if (manual[i] !== undefined) state = manual[i] ? "done" : "todo";
          else if (procedure.steps_done?.includes(i)) state = "done";
          return { label: s.label, state };
        })
      : [];
  const toggle = (i: number) => {
    if (!procedure) return;
    const next = steps[i].state !== "done";
    setManual((m) => ({ ...m, [i]: next }));
    void sendCommand("procedure.step_toggle", { procedure_id: procedure.procedure_id, index: i, done: next });
  };

  // The action card under the mouse (or focus) lights up the step it carries out.
  const hoveredId = useHoverStep((s) => s.actionId);
  const hovered = hoveredId ? actions.find((a) => a.id === hoveredId) : undefined;
  const highlight = hovered && steps.length > 0 ? stepIndexOf(hovered, steps.map((s) => s.label)) : -1;

  return <EnvProcedureView title={procedure?.title} steps={steps} onToggle={toggle} highlight={highlight >= 0 ? highlight : null} />;
}

export interface EnvProcedureViewProps {
  title?: string;
  /** Empty until a procedure is validated: the placeholder shows. */
  steps: { label: string; state: EnvCheckState }[];
  onToggle?: (index: number) => void;
  /** Index of the step an action card is pointing at (hover / focus): the line is tinted, nothing is added. */
  highlight?: number | null;
}

/** The block itself, without the store (the gallery shows it with made-up steps). */
export function EnvProcedureView({ title, steps, onToggle, highlight = null }: EnvProcedureViewProps) {
  const done = steps.filter((s) => s.state === "done").length;
  return (
    <EnvSection title="Procedure" slot="procedure" meta={steps.length > 0 ? `${done}/${steps.length}` : undefined}>
      {steps.length === 0 ? (
        <EnvEmpty>The procedure checklist will appear here</EnvEmpty>
      ) : (
        <ol className="envproc" aria-label={title}>
          {steps.map((s, i) => (
            <li key={i} className={`envproc-item envproc-${s.state}${highlight === i ? " envproc-hover" : ""}`} data-step-hover={highlight === i ? "" : undefined}>
              <button
                type="button"
                className="envproc-box"
                aria-pressed={s.state === "done"}
                aria-label={s.state === "done" ? `Untick: ${s.label}` : `Tick: ${s.label}`}
                onClick={() => onToggle?.(i)}
              >
                {s.state === "done" && <Icon name="check" size={10} />}
                {s.state === "alert" && <Icon name="x" size={10} />}
              </button>
              <span className="envproc-text">
                <span className="envproc-label" title={s.label}>{shortStep(s.label)}</span>
              </span>
            </li>
          ))}
        </ol>
      )}
    </EnvSection>
  );
}
