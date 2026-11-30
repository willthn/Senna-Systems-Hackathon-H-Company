import { useEffect, useRef, useState } from "react";
import { Button } from "./Button";

export type PassBannerView =
  /** Agents still working: "{done} of {total} verified". */
  | { kind: "progress"; done: number; total: number }
  /** Nothing runs but some actions did not complete. */
  | { kind: "blocked"; count: number; example: string | null }
  /** All done, a call is still on. */
  | { kind: "call" }
  /** The 1015 request is about to be made. `fraction` is 1 at the start and 0 at the end. */
  | { kind: "countdown"; secondsLeft: number; fraction: number }
  /** The automatic request failed. */
  | { kind: "failed" };

export interface PassBannerProps {
  /** Null: nothing to say (the banner fades out if it was showing). */
  view: PassBannerView | null;
  onContinue?: () => void;
  busy?: boolean;
  /** Reason the back gave when "Continue anyway" was refused. */
  error?: string | null;
  className?: string;
  /** Lives inside the Next card (no box of its own, one divider above, folds away softly). */
  embedded?: boolean;
}

const FADE_MS = 600;
const FADE_EMBEDDED_MS = 320;

function Text({ view }: { view: PassBannerView }) {
  switch (view.kind) {
    case "progress":
      return <>Waiting for all agents before tram 1015 calls…</>;
    case "blocked":
      return (
        <>
          {view.count} {view.count === 1 ? "action" : "actions"} not completed{view.example ? <> (e.g. {view.example})</> : null}. Retry or approve{" "}
          {view.count === 1 ? "it" : "them"}, or continue without.
        </>
      );
    case "call":
      return <>Finishing the call… tram 1015 calls next.</>;
    case "countdown":
      return <>Tram 1015 is calling Control in <b>{Math.max(1, Math.ceil(view.secondsLeft))}</b>…</>;
    case "failed":
      return <>The automatic call from tram 1015 did not go through.</>;
  }
}

/** At the top of the centre: what the demo is waiting for before tram 1015 calls Control (a progress bar while the agents finish). */
export function PassBanner({ view, onContinue, busy = false, error, className, embedded = false }: PassBannerProps) {
  // Keep showing the last view while fading out.
  const [shown, setShown] = useState<PassBannerView | null>(view);
  const [leaving, setLeaving] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => {
    clearTimeout(timer.current);
    if (view !== null) {
      setShown(view);
      setLeaving(false);
    } else if (shown !== null) {
      setLeaving(true);
      timer.current = setTimeout(() => setShown(null), embedded ? FADE_EMBEDDED_MS : FADE_MS);
    }
    return () => clearTimeout(timer.current);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [view]);
  if (shown === null) return null;

  const bar =
    shown.kind === "progress" ? (shown.total > 0 ? shown.done / shown.total : 0) : shown.kind === "countdown" ? Math.max(0, Math.min(1, shown.fraction)) : null;
  const action = shown.kind === "blocked" || shown.kind === "failed";
  const body = (
    <>
      <div className="runbar-row">
        <span className="runbar-title"><Text view={shown} /></span>
        {shown.kind === "progress" && (
          <span className="runbar-count num"><b>{shown.done}</b> of {shown.total} verified</span>
        )}
        {action && (
          <Button variant="secondary" size="sm" disabled={busy} onClick={onContinue}>
            {busy ? "Continuing…" : "Continue anyway"}
          </Button>
        )}
      </div>
      {bar !== null && (
        <div
          className="runbar-track"
          role={shown.kind === "progress" ? "progressbar" : undefined}
          aria-valuemin={shown.kind === "progress" ? 0 : undefined}
          aria-valuemax={shown.kind === "progress" ? shown.total : undefined}
          aria-valuenow={shown.kind === "progress" ? shown.done : undefined}
          aria-hidden={shown.kind === "progress" ? undefined : true}
        >
          <span className="runbar-fill" style={{ width: `${bar * 100}%` }} />
        </div>
      )}
      {error && <div className="runbar-error" role="alert">{error}</div>}
    </>
  );
  if (embedded) {
    return (
      <div className={["runbar-emb", leaving ? "runbar-out" : "", `runbar-${shown.kind}`, className].filter(Boolean).join(" ")} role="status">
        <div className="runbar-emb-in">{body}</div>
      </div>
    );
  }
  return (
    <div className={["runbar", leaving ? "runbar-out" : "", `runbar-${shown.kind}`, className].filter(Boolean).join(" ")} role="status">
      {body}
    </div>
  );
}
