import type { ReactNode } from "react";
import { Badge } from "./Badge";
import { StatusGlyph } from "./Row";
import type { TaskStatus } from "./status";

export interface ActionCardProps {
  target: string;
  title: string;
  reason?: string;
  status: TaskStatus;
  meta?: ReactNode;
  children?: ReactNode;
  footer?: ReactNode;
  className?: string;
}

export function ActionCard({
  target,
  title,
  reason,
  status,
  meta,
  children,
  footer,
  className,
}: ActionCardProps) {
  const doneLike = status === "done" || status === "stopped";
  return (
    <div className={["actioncard", doneLike ? "actioncard-muted" : "", className].filter(Boolean).join(" ")}>
      <div className="ac-head">
        <span className="ac-glyphwrap">
          <StatusGlyph status={status} />
        </span>
        <div className="ac-main">
          <div className="ac-titleline">
            <Badge tone="neutral" className="ac-target">{target}</Badge>
            <span className={doneLike ? "ac-title ac-title-done" : "ac-title"}>{title}</span>
          </div>
          {reason !== undefined && <div className="ac-reason">{reason}</div>}
        </div>
        {meta !== undefined && <div className="ac-meta">{meta}</div>}
      </div>
      {children !== undefined && <div className="ac-body">{children}</div>}
      {footer !== undefined && <div className="ac-footer">{footer}</div>}
    </div>
  );
}
