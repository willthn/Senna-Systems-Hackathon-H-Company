import type { ReactNode } from "react";

export interface FieldProps {
  label: string;
  value: ReactNode;
  onDark?: boolean;
}

export function Field({ label, value, onDark = false }: FieldProps) {
  return (
    <div className={onDark ? "field field-dark" : "field"}>
      <div className="field-label">{label}</div>
      <div className="field-value">{value}</div>
    </div>
  );
}
