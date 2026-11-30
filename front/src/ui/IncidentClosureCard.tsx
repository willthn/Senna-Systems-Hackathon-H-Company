import { Button } from "./Button";

/** Kept for the old closure form; the closing step no longer shows a checklist. */
export interface ClosureCondition {
  label: string;
  met: boolean;
}

export interface IncidentClosureCardProps {
  onClose?: () => void;
  /** The incident is already closed (the click was sent). */
  closed?: boolean;
  /** false while something still has to settle first (the safety block still active): the button stays disabled. */
  canClose?: boolean;
  className?: string;
  /** Ignored: the closing form (conditions, resume time, handover note) was removed. */
  conditions?: ClosureCondition[];
  resumeTime?: string;
  onResumeTimeChange?: (value: string) => void;
  handoverNote?: string;
  onHandoverNoteChange?: (value: string) => void;
}

/** Closing the incident: one button. */
export function IncidentClosureCard({ onClose, closed = false, canClose = true, className }: IncidentClosureCardProps) {
  return (
    <div className={["closure-simple", className].filter(Boolean).join(" ")}>
      <Button variant="primary" size="md" disabled={closed || !canClose} onClick={onClose}>
        {closed ? "Incident closed" : "Close incident"}
      </Button>
    </div>
  );
}
