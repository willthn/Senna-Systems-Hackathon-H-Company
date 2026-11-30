export interface CheckItemProps {
  checked: boolean;
  label: string;
  hint?: string;
  /** "warn": an unmet condition the regulator is about to override. */
  tone?: "warn";
  onToggle?: () => void;
}

export function CheckItem({ checked, label, hint, tone, onToggle }: CheckItemProps) {
  const className = ["checkitem", checked ? "checkitem-checked" : "", tone === "warn" ? "checkitem-warn" : ""]
    .filter(Boolean)
    .join(" ");
  return (
    <button
      type="button"
      className={className}
      onClick={onToggle}
      disabled={onToggle === undefined}
    >
      <span className="checkitem-box" aria-hidden="true">
      </span>
      <span className="checkitem-text">
        <span className="checkitem-label">{label}</span>
        {hint !== undefined && <span className="checkitem-hint">{hint}</span>}
      </span>
    </button>
  );
}
