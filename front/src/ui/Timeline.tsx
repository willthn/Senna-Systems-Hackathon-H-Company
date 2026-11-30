export type TimelineState = "past" | "done" | "current" | "pending";

export interface TimelineItem {
  label: string;
  state: TimelineState;
}

export interface TimelineProps {
  items: TimelineItem[];
}

export function Timeline({ items }: TimelineProps) {
  return (
    <div className="timeline">
      {items.map((item, i) => (
        <div key={i} className={`tl-item tl-${item.state}`}>
          <span className="tl-graph">
            <span className="tl-seg" />
            <span className="tl-dot" />
            {item.state === "current" && (
              <svg className="tl-branch" viewBox="0 0 24 24" preserveAspectRatio="none" aria-hidden="true">
                <path d="M6 6 C 6 13, 12 14, 19 12" />
              </svg>
            )}
          </span>
          <span className="tl-label">{item.label}</span>
        </div>
      ))}
    </div>
  );
}
