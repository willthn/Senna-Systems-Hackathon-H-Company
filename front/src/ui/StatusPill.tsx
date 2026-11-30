import { StatusDot, type DotTone } from "./StatusDot";

export interface StatusPillProps {
  name: string;
  value: string;
  tone?: DotTone;
  pulse?: boolean;
}

export function StatusPill({ name, value, tone = "idle", pulse = false }: StatusPillProps) {
  return (
    <span className="statuspill">
      <StatusDot tone={tone} pulse={pulse} />
      <span className="statuspill-name">{name}</span>
      <span className="statuspill-value">{value}</span>
    </span>
  );
}
