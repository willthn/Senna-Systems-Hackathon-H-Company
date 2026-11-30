import type { KeyboardEvent, ReactNode } from "react";
import type { TaskStatus } from "./status";

/** Status as a small dot: ring = waiting, filled = active or settled. No icons, no symbols. */
export function StatusGlyph({ status }: { status: TaskStatus }) {
  return <span className={`glyph glyph-${status}`} aria-hidden="true" />;
}

export interface RowProps {
  status?: TaskStatus;
  title: ReactNode;
  meta?: ReactNode;
  right?: ReactNode;
  children?: ReactNode;
  onClick?: () => void;
  className?: string;
}

export function Row({ status = "idle", title, meta, right, children, onClick, className }: RowProps) {
  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (!onClick) return;
    if (e.key === "Enter") {
      e.preventDefault();
      onClick();
    }
  };

  return (
    <div className={["row", className].filter(Boolean).join(" ")}>
      <div
        className={onClick ? "row-head row-head-clickable" : "row-head"}
        onClick={onClick}
        onKeyDown={onKeyDown}
        role={onClick ? "button" : undefined}
        tabIndex={onClick ? 0 : undefined}
      >
        <span className="row-glyph">
          <StatusGlyph status={status} />
        </span>
        <div className="row-main">
          <div className="row-title">{title}</div>
          {meta !== undefined && <div className="row-meta">{meta}</div>}
        </div>
        {right !== undefined && <div className="row-right">{right}</div>}
      </div>
      {children !== undefined && <div className="row-children">{children}</div>}
    </div>
  );
}
