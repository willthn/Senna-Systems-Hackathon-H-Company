export interface ProgressPillProps {
  label: string;
  value: number;
  total: number;
}

export function ProgressPill({ label, value, total }: ProgressPillProps) {
  const pct = total > 0 ? Math.min(1, value / total) : 0;
  const r = 7;
  const c = 2 * Math.PI * r;
  return (
    <span className="progresspill">
      <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true">
        <circle cx="9" cy="9" r={r} fill="none" strokeWidth="2.5" className="pp-ring" />
        <circle
          cx="9"
          cy="9"
          r={r}
          fill="none"
          strokeWidth="2.5"
          strokeLinecap="round"
          className="pp-arc"
          strokeDasharray={c}
          strokeDashoffset={c * (1 - pct)}
          transform="rotate(-90 9 9)"
        />
      </svg>
      <span className="pp-label">{label}</span>
      <span className="pp-count">
        {value} of {total}
      </span>
    </span>
  );
}
