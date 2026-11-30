import type { Action } from "@contrat/types";
import { ActionCard } from "./ActionCard";
import { Button } from "./Button";
import { ConfirmClickBox, type ConfirmClickBoxProps } from "./ConfirmClickBox";
import { StepList, type StepItem } from "./StepList";
import { TARGET_LABEL, TARGET_PLACE, formatClock } from "./labels";
import type { TaskStatus } from "./status";

/** "waiting": approved, but the décor is busy with another agent; the budget has not started. */
export type AgentRunState = "waiting" | "running" | "retrying" | "fallback" | "done" | "failed" | "stopped";

export interface AgentRunCardProps {
  action: Action;
  state: AgentRunState;
  /** Seconds since the session started. */
  elapsedS: number;
  /** The session's time budget. The back gives an agent 90 s. */
  budgetS?: number;
  /** Why it failed (state "failed"). */
  failureReason?: string;
  /** Retry number, shown when state is "retrying". */
  attempt?: number;
  /** Set while the agent waits for the regulator's final click. */
  confirmation?: ConfirmClickBoxProps;
  onWatch?: () => void;
  onStop?: () => void;
  /** Relaunch a stopped or failed action (sends action.approve again). */
  onRetry?: () => void;
  className?: string;
}

/** Steps the back adds when an action ends "stopped" after the final click was refused. */
const STOP_REASON = /^(No answer in .+: final click refused|Final click refused by the regulator)/;

const STATUS: Record<AgentRunState, TaskStatus> = {
  waiting: "pending",
  running: "running",
  retrying: "running",
  fallback: "running",
  done: "done",
  failed: "failed",
  stopped: "stopped",
};

/** A running agent: live steps, time against its budget, Watch and Stop. */
export function AgentRunCard({
  action,
  state,
  elapsedS,
  budgetS = 90,
  failureReason,
  attempt = 2,
  confirmation,
  onWatch,
  onStop,
  onRetry,
  className,
}: AgentRunCardProps) {
  const waiting = state === "waiting";
  const live = state === "running" || state === "retrying" || state === "fallback";
  const pct = waiting ? 0 : Math.min(100, (elapsedS / budgetS) * 100);
  const tone = !waiting && elapsedS > budgetS ? "over" : pct > 80 ? "late" : "ok";
  const steps: StepItem[] = action.steps.map((label, i) => ({
    label,
    state: live && !confirmation && i === action.steps.length - 1 ? "current" : "done",
  }));
  const place = TARGET_PLACE[action.target];

  const note =
    waiting ? `Waiting for the ${TARGET_LABEL[action.target]} to be free. The agent starts as soon as the previous one is done.`
    : state === "retrying" ? `The first attempt failed. Retrying (attempt ${attempt}).`
    : state === "fallback" ? `Executing directly through the ${TARGET_LABEL[action.target]} API (fallback).`
    : state === "done" ? (action.verified === true ? `Verified in ${place}` : "Done, not verified")
    : state === "failed" ? (failureReason ?? "The agent could not complete the action.")
    : state === "stopped" && action.status === "rejected" ? "Rejected by the regulator, never run."
    : state === "stopped" ? ([...action.steps].reverse().find((s) => STOP_REASON.test(s)) ?? "Stopped by the regulator.")
    : null;

  const canWatch = state !== "fallback" && (onWatch !== undefined || action.live_url !== null);
  const canRetry = (state === "failed" || state === "stopped") && onRetry !== undefined;

  return (
    <ActionCard
      className={className}
      target={TARGET_LABEL[action.target]}
      title={action.title}
      reason={action.reason}
      status={confirmation !== undefined ? "awaiting" : STATUS[state]}
      meta={waiting ? "Not started" : `${formatClock(elapsedS)} / ${formatClock(budgetS)}`}
      footer={
        live || waiting || canWatch || canRetry ? (
          <>
            {canRetry && (
              <Button variant="primary" size="sm" onClick={onRetry}>
                Retry
              </Button>
            )}
            {canWatch && (
              <Button variant="ghost" size="sm" onClick={onWatch}>
                Watch agent
              </Button>
            )}
            {(live || waiting) && onStop !== undefined && (
              <Button variant="secondary" size="sm" onClick={onStop}>Stop</Button>
            )}
          </>
        ) : undefined
      }
    >
      <div
        className={`ar-bar ar-bar-${tone}`}
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={budgetS}
        aria-valuenow={Math.min(elapsedS, budgetS)}
        aria-label="Time used of the agent budget"
      >
        <span className="ar-bar-fill" style={{ width: `${pct}%` }} />
      </div>
      {note !== null && (
        <div className={`ar-note${state === "failed" ? " ar-note-danger" : ""}`}>{note}</div>
      )}
      {steps.length > 0 && <StepList items={steps} />}
      {confirmation !== undefined && <ConfirmClickBox className="ar-confirm" {...confirmation} />}
    </ActionCard>
  );
}
