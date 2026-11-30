export type DotTone = "ok" | "warn" | "danger" | "idle" | "info";

export interface StatusDotProps {
  tone?: DotTone;
  pulse?: boolean;
  label?: string;
  className?: string;
}

export function StatusDot({ tone = "idle", pulse = false, label, className }: StatusDotProps) {
  return (
    <span className={["dot-wrap", className].filter(Boolean).join(" ")}>
      <span className={["dot", `dot-${tone}`, pulse ? "dot-pulse" : ""].filter(Boolean).join(" ")} />
      {label !== undefined && <span className="dot-label">{label}</span>}
    </span>
  );
}
