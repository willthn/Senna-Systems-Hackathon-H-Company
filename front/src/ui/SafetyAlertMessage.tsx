import type { Block } from "@contrat/types";
import { Badge } from "./Badge";

export interface SafetyAlertPosition {
  vehicle: string;
  /** Where the tram is and what it is doing ("at the République signal, stopped"). */
  where: string;
}

export interface SafetyAlertMessageProps {
  block: Block;
  /** Clock time of the alert ("18:44"). */
  time: string;
  /** The two trams involved. */
  positions: SafetyAlertPosition[];
  className?: string;
}

/** Red message in the thread when the coded safety rule catches a dangerous order. */
export function SafetyAlertMessage({ block, time, positions, className }: SafetyAlertMessageProps) {
  return (
    <section className={["alertmsg", block.status === "active" ? "alertmsg-flash" : "", className].filter(Boolean).join(" ")} role="alert">
      <div className="alertmsg-head">
        <span className="alertmsg-kicker">Unsafe order</span>
        <span className="alertmsg-time num">{time}</span>
      </div>
      <div className="alertmsg-title">{block.title}</div>
      <div className="alertmsg-order">
        <span className="alertmsg-label">Order given</span>
        <span>{block.order}</span>
        <Badge tone="danger">{block.source === "radio" ? "Radio" : "SAEIV"}</Badge>
      </div>
      <p className="alertmsg-why">{block.explanation}</p>
      <ul className="alertmsg-positions">
        {positions.map((p) => (
          <li key={p.vehicle}>
            <span className="alertmsg-tram">Tram {p.vehicle}</span>
            <span>{p.where}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
