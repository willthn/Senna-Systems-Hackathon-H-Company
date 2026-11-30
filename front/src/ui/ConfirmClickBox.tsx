import type { ConfirmationRequested } from "@contrat/types";
import { KeyValue } from "./KeyValue";
import { PermissionPrompt } from "./PermissionPrompt";
import { formatClock } from "./labels";
import { confirmView } from "../live/confirmTemplates";

export interface ConfirmClickBoxProps {
  request: ConfirmationRequested;
  /** Seconds left before the request is refused automatically (the back waits 60 s). */
  secondsLeft?: number;
  /** true = go ahead with the final click. */
  onAnswer?: (approved: boolean) => void;
  className?: string;
}

/** The agent paused before its final click: what it filled in, and the regulator's yes or no. The wording is ours
 * (live/confirmTemplates.ts), filled with the structured fields; the agent's own sentence is not shown. */
export function ConfirmClickBox({ request, secondsLeft, onAnswer, className }: ConfirmClickBoxProps) {
  const view = confirmView(undefined, request.fields, request.summary);
  return (
    <PermissionPrompt
      className={className}
      kicker={view.sub}
      title={view.question}
      question="Go ahead?"
      options={[{ label: "Yes" }, { label: "No" }]}
      onSelect={(i) => onAnswer?.(i === 0)}
      hint={secondsLeft !== undefined ? `Refused automatically in ${formatClock(secondsLeft)} · Esc to refuse` : undefined}
    >
      <KeyValue fields={Object.fromEntries(view.rows.map((r) => [r.label, r.value]))} />
    </PermissionPrompt>
  );
}
