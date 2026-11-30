import { useState } from "react";
import type { Recap } from "@contrat/types";

export interface RecapIntercepted {
  /** What was stopped ("Tram 1015 was cleared into an occupied section"). */
  title: string;
  time?: string;
}

export interface RecapCardProps {
  recap: Recap;
  /** Highlights the unsafe order Senna caught. Hidden when absent. */
  intercepted?: RecapIntercepted;
  /** Prefix for the report link, e.g. the back URL. */
  reportBaseUrl?: string;
  className?: string;
}

const COLLAPSED_ENTRIES = 5;

// Timeline labels the back adds from the closing card (incident.close resume_time / handover_note).
const RESUMED_PREFIX = "Service resumed at ";
const HANDOVER_PREFIX = "Handover note: ";

function durationLabel(totalSeconds: number): string {
  const s = Math.max(0, Math.round(totalSeconds));
  const m = Math.floor(s / 60);
  return s % 60 === 0 ? `${m} min` : `${m} min ${s % 60} s`;
}

/** End of the incident: duration, compact timeline, verified actions, the order that was stopped. */
export function RecapCard({ recap, intercepted, reportBaseUrl = "", className }: RecapCardProps) {
  const [all, setAll] = useState(false);
  const verified = recap.actions.filter((a) => a.verified === true).length;
  // The closing note is shown at the top, so it is left out of the timeline list.
  const resumedAt = recap.timeline.find((t) => t.label.startsWith(RESUMED_PREFIX))?.label.slice(RESUMED_PREFIX.length);
  const handover = recap.timeline.find((t) => t.label.startsWith(HANDOVER_PREFIX))?.label.slice(HANDOVER_PREFIX.length);
  const timeline = recap.timeline.filter((t) => !t.label.startsWith(RESUMED_PREFIX) && !t.label.startsWith(HANDOVER_PREFIX));
  const entries = all ? timeline : timeline.slice(0, COLLAPSED_ENTRIES);
  const hidden = timeline.length - entries.length;
  return (
    <section className={["recapc", className].filter(Boolean).join(" ")}>
      <div className="recapc-head">
        <span className="recapc-title">Incident closed</span>
      </div>

      {(resumedAt !== undefined || handover !== undefined) && (
        <div className="recapc-close">
          {resumedAt !== undefined && (
            <div className="recapc-resumed">
              Service resumed at <span className="num">{resumedAt}</span>
            </div>
          )}
          {handover !== undefined && (
            <div>
              <div className="recapc-label">Handover note</div>
              <p className="recapc-note">{handover}</p>
            </div>
          )}
        </div>
      )}

      <div className="recapc-stats">
        <div>
          <div className="recapc-value">{durationLabel(recap.duration_s)}</div>
          <div className="recapc-label">Total duration</div>
        </div>
        <div>
          <div className="recapc-value">
            {verified}
            <span className="recapc-of"> of {recap.actions.length}</span>
          </div>
          <div className="recapc-label">Actions verified</div>
        </div>
      </div>

      {intercepted !== undefined && (
        <div className="recapc-caught">
          <div>
            <div className="recapc-caught-title">Unsafe order intercepted{intercepted.time !== undefined ? ` · ${intercepted.time}` : ""}</div>
            <div className="recapc-caught-text">{intercepted.title}</div>
          </div>
        </div>
      )}

      <ol className="recapc-tl">
        {entries.map((t, i) => (
          <li key={i}>
            <span className="recapc-ts num">{t.ts.slice(0, 5)}</span>
            <span>{t.label}</span>
          </li>
        ))}
      </ol>
      {(hidden > 0 || all) && timeline.length > COLLAPSED_ENTRIES && (
        <button type="button" className="recapc-more" onClick={() => setAll((v) => !v)}>
          {all ? "Show less" : `Show ${hidden} more`}
        </button>
      )}

      {recap.report_url !== null && (
        <a className="btn btn-secondary btn-sm recapc-download" href={`${reportBaseUrl}${recap.report_url}.pdf`} target="_blank" rel="noreferrer">
          Download report (PDF)
        </a>
      )}
    </section>
  );
}
