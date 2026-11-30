import type { ReactNode } from "react";
import { Icon } from "./icons";

export type CallStatus = "ringing" | "active" | "ended";
export type CallDirection = "inbound" | "outbound";

export interface CallField {
  label: string;
  value: ReactNode;
}

export interface CallCardProps {
  status: CallStatus;
  direction: CallDirection;
  title: string;
  elapsed?: string;
  detail?: ReactNode;
  fields?: CallField[];
  position?: { label: string; value: ReactNode };
  compact?: boolean;
  muted?: boolean;
  /** The call ended without being answered (declined while ringing): no duration, no transcript. */
  declined?: boolean;
  onAnswer?: () => void;
  onHangup?: () => void;
  onMute?: () => void;
  className?: string;
}

function headerLabel(status: CallStatus, direction: CallDirection, elapsed?: string, declined = false): string {
  if (status === "ringing") return direction === "inbound" ? "Incoming" : "Calling…";
  if (status === "active") return elapsed ?? "00:00";
  if (declined) return "Declined";
  return `Ended · ${elapsed ?? "00:00"}`;
}

export function CallCard({
  status,
  direction,
  title,
  elapsed,
  detail,
  fields = [],
  position,
  compact = false,
  muted = false,
  declined = false,
  onAnswer,
  onHangup,
  onMute,
  className,
}: CallCardProps) {
  const ringingInbound = status === "ringing" && direction === "inbound";
  const ringingOutbound = status === "ringing" && direction === "outbound";
  const active = status === "active";

  const leadTone = status === "ended" ? "ended" : ringingInbound ? "ringing" : "active";
  const canHangup = active || ringingInbound || ringingOutbound;

  return (
    <div className={[
      "callcard",
      compact ? "callcard-compact" : "",
      muted ? "callcard-muted" : "",
      ringingInbound ? "callcard-ringing" : "",
      className ?? "",
    ].filter(Boolean).join(" ")}>
      <div className="callcard-head">
        <span className={`callcard-icon callcard-icon-${leadTone}`}>
          <Icon name="phoneSolid" size={compact ? 14 : 16} />
        </span>
        <div className="callcard-titles">
          <div className="callcard-label">{headerLabel(status, direction, elapsed, declined)}</div>
          <div className="callcard-title">{title}</div>
          {compact && detail !== undefined && <div className="callcard-detail">{detail}</div>}
        </div>
        <div className="callcard-actions">
          {ringingInbound && (
            <button type="button" className="callcard-answer" aria-label="Answer" onClick={onAnswer}>
              <Icon name="phoneSolid" size={12} />
              Answer
            </button>
          )}
          {active && !compact && onMute !== undefined && (
            <button type="button" className="ccb ccb-ink" aria-label="Mute" onClick={onMute}>
              <Icon name="micSolid" size={15} />
            </button>
          )}
          {canHangup && (
            <button
              type="button"
              className={`ccb ccb-danger${compact ? " ccb-sm" : ""}`}
              aria-label={active ? "Hang up" : "Decline"}
              onClick={onHangup}
            >
              <Icon name="hangupSolid" size={compact ? 14 : 17} />
            </button>
          )}
        </div>
      </div>
      {!compact && fields.length > 0 && (
        <div className="callcard-fields">
          {fields.map((f, i) => (
            <FieldDark key={i} label={f.label} value={f.value} />
          ))}
        </div>
      )}
      {!compact && position !== undefined && (
        <div className="callcard-position">
          <span className="callcard-position-label">{position.label}</span>
          <span className="callcard-position-value">{position.value}</span>
        </div>
      )}
    </div>
  );
}

function FieldDark({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="field field-dark">
      {label && <div className="field-label">{label}</div>}
      <div className="field-value">{value}</div>
    </div>
  );
}
