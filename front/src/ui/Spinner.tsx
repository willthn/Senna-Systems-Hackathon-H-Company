export interface SpinnerProps {
  size?: number;
  className?: string;
}

export function Spinner({ size = 12, className }: SpinnerProps) {
  return (
    <span
      className={["spinner", className].filter(Boolean).join(" ")}
      style={{ width: size, height: size }}
      aria-hidden="true"
    />
  );
}
