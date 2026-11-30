import { useState } from "react";
import type { LinkupContext } from "@contrat/types";
import { Badge } from "./Badge";
import { Button } from "./Button";

export type ReplacementRoutesState = "loading" | "ready" | "fallback";

export interface ReplacementRoutesCardProps {
  state: ReplacementRoutesState;
  /** Required for "ready" and "fallback". */
  context?: LinkupContext;
  /** Called after the passenger message is copied. */
  onCopy?: (message: string) => void;
  className?: string;
}

/** Replacement itineraries and the passenger message ready for the SIV displays. */
export function ReplacementRoutesCard({ state, context, onCopy, className }: ReplacementRoutesCardProps) {
  const [copied, setCopied] = useState(false);
  const cls = ["routes", className].filter(Boolean).join(" ");

  if (state === "loading" || context === undefined) {
    return (
      <section className={cls} aria-busy="true">
        <div className="routes-head">
          <span className="routes-title">Replacement routes</span>
          <span className="routes-status">Looking up Emirates Mobilités routes…</span>
        </div>
        <div className="routes-skeleton">
          <span className="skeleton" style={{ width: "62%" }} />
          <span className="skeleton" style={{ width: "88%" }} />
          <span className="skeleton" style={{ width: "74%" }} />
        </div>
      </section>
    );
  }

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(context.passenger_message);
    } catch {
      // clipboard blocked: the callback still fires so the host can react
    }
    onCopy?.(context.passenger_message);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1500);
  };

  return (
    <section className={cls}>
      <div className="routes-head">
        <span className="routes-title">{context.title}</span>
        {state === "fallback" && <Badge tone="warn">Cached result</Badge>}
      </div>
      <ul className="routes-list">
        {context.routes.map((r, i) => (
          <li key={i} className="routes-row">
            <Badge tone="neutral" className="routes-line">{r.line}</Badge>
            <span className="routes-stops">
              {r.from_stop} to {r.to_stop}
            </span>
            <span className="routes-advice">{r.advice}</span>
          </li>
        ))}
      </ul>
      <div className="routes-message">
        <div className="routes-message-text">
          <span className="routes-message-label">Passenger message for the SIV displays</span>
          <span>{context.passenger_message}</span>
        </div>
        <Button variant="secondary" size="sm" onClick={copy}>
          {copied ? "Copied" : "Copy"}
        </Button>
      </div>
      {context.sources.length > 0 && (
        <div className="routes-sources">
          {context.sources.map((s) => (
            <a key={s.url} className="routes-source" href={s.url} target="_blank" rel="noreferrer">
              {s.title}
            </a>
          ))}
        </div>
      )}
    </section>
  );
}
