import { Button } from "./Button";
import { Row, type RowProps } from "./Row";
import type { TaskStatus } from "./status";

export interface TaskRowProps extends Omit<RowProps, "status"> {
  status: TaskStatus;
  onApprove?: () => void;
  onInspect?: () => void;
  onReject?: () => void;
}

export function TaskRow({
  status,
  onApprove,
  onInspect,
  onReject,
  children,
  ...row
}: TaskRowProps) {
  const settled = status === "done" || status === "stopped" || status === "failed";
  return (
    <Row status={status} {...row} className={["taskrow", settled ? "taskrow-settled" : ""].filter(Boolean).join(" ")}>
      {status === "pending" && (
        <div className="taskrow-actions">
          <Button size="sm" variant="primary" onClick={onApprove}>
            Approve
          </Button>
          <Button size="sm" variant="secondary" onClick={onInspect}>
            Inspect &amp; edit
          </Button>
          <Button size="sm" variant="ghost" onClick={onReject}>
            Reject
          </Button>
        </div>
      )}
      {children}
    </Row>
  );
}
