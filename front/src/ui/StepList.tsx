export type StepState = "done" | "current" | "pending" | "failed";

export interface StepItem {
  label: string;
  state: StepState;
}

export interface StepListProps {
  items: StepItem[];
}

export function StepList({ items }: StepListProps) {
  return (
    <ol className="steplist">
      {items.map((item, i) => (
        <li key={i} className={`steplist-item steplist-${item.state}`}>
          <span className="steplist-glyph" aria-hidden="true">
            <span className="steplist-dot" />
          </span>
          <span className="steplist-label">{item.label}</span>
        </li>
      ))}
    </ol>
  );
}
