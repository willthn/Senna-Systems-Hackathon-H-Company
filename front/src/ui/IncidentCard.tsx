import type { Incident } from "@contrat/types";
import { Badge } from "./Badge";
import { LineBadge, type TramLine } from "./LineBadge";

export type IncidentCardState = "new" | "acknowledged";

export interface IncidentCardProps {
  incident: Incident;
  line?: TramLine;
  /** new: just detected, nobody has picked it up. acknowledged: the regulator took the call. */
  state?: IncidentCardState;
  /** Opens the incident in the SAEIV (anchor when a URL is given, button otherwise). */
  saeivUrl?: string;
  onViewInSaeiv?: () => void;
  className?: string;
}

/** The incident that opens the thread. */
export function IncidentCard({ incident, line, state = "new", saeivUrl, onViewInSaeiv, className }: IncidentCardProps) {
  return (
    <section className={["incident", `incident-${state}`, className].filter(Boolean).join(" ")}>
      <div className="incident-head">
        <span className="incident-title">{incident.title}</span>
        {state === "new" ? <Badge tone="danger">New</Badge> : <Badge tone="neutral">Acknowledged</Badge>}
      </div>
      <div className="incident-meta">
        <span className="incident-chip">Tram {incident.vehicle}</span>
        {line !== undefined && <LineBadge line={line} />}
        <span className="incident-sep" aria-hidden="true">·</span>
        <span>{incident.location}</span>
        <span className="incident-sep" aria-hidden="true">·</span>
        <span className="num">{incident.time}</span>
      </div>
      <p className="incident-summary">{incident.summary}</p>
      {saeivUrl !== undefined ? (
        <a className="incident-link" href={saeivUrl} target="_blank" rel="noreferrer">
          View in SAEIV
        </a>
      ) : (
        onViewInSaeiv !== undefined && (
          <button type="button" className="incident-link" onClick={onViewInSaeiv}>
            View in SAEIV
          </button>
        )
      )}
    </section>
  );
}
