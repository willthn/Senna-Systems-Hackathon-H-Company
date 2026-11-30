import { useLayoutEffect, useRef, type ReactNode } from "react";
import { Icon } from "./icons";

export interface GuideStep {
  label: string;
  state: "done" | "current" | "todo";
}

export interface StepGuideProps {
  steps: GuideStep[];
  /** One short sentence for the current step. */
  hint?: string;
  /** Something is about to happen: an indeterminate bar under the hint. */
  busy?: boolean;
  /**
   * Centred in the middle of the column (nothing in the thread yet; the wrapper positions it, the card keeps the exact
   * same size and type). When it turns false the card glides up to its place at the top (and back), a pure move
   * (FLIP translate); no motion with prefers-reduced-motion.
   */
  hero?: boolean;
  className?: string;
  /** Status shown inside the same card, between the hint and the segmented bar (e.g. the "n of N verified" progress). */
  children?: ReactNode;
}

export const GUIDE_MOVE_MS = 420;
const EASE = "cubic-bezier(0.22, 1, 0.36, 1)";

/**
 * A compact "what to do now" chip: the current instruction ("Next: Validate the context"), a small n/N, a short
 * hint, and a thin segmented bar that fills as the demo moves on (hover a segment for the step's name).
 */
export function StepGuide({ steps, hint, busy = false, hero = false, className, children }: StepGuideProps) {
  const ref = useRef<HTMLElement>(null);
  const last = useRef<{ rect: DOMRect; hero: boolean } | null>(null);
  // FLIP: remember where the card was after each commit; when `hero` flips, glide from there to the new place.
  // Same size at both places, so it is a plain translate (no resize, no squashed text).
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const before = last.current;
    last.current = { rect, hero };
    if (!before || before.hero === hero || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    el.getAnimations().forEach((a) => a.cancel());
    el.animate(
      [{ transform: `translate(${before.rect.left - rect.left}px, ${before.rect.top - rect.top}px)` }, { transform: "translate(0, 0)" }],
      { duration: GUIDE_MOVE_MS, easing: EASE },
    );
  });
  const total = steps.length;
  const at = steps.findIndex((s) => s.state === "current");
  const finished = at < 0 && steps.every((s) => s.state === "done");
  const doneCount = steps.filter((s) => s.state === "done").length;
  const shown = finished ? total : at >= 0 ? at + 1 : Math.min(doneCount + 1, total);
  return (
    <nav ref={ref} data-guide-strip className={["sg", hero ? "sg-hero" : "", finished ? "sg-finished" : "", className].filter(Boolean).join(" ")} aria-label="Demo steps">
      <div className="sg-row">
        <span className="sg-count num" aria-label={`Step ${shown} of ${total}`}>
          <span key={finished ? "done" : shown} className="sg-swap">{finished ? <Icon name="check" size={11} /> : `${shown}/${total}`}</span>
        </span>
        <span className="sg-next">
          {finished ? (
            <b key="done" className="sg-label sg-swap">All steps done</b>
          ) : (
            <>
              <span className="sg-kicker">Next</span>
              <b key={at} className="sg-label sg-swap">{at >= 0 ? steps[at].label : steps[Math.min(doneCount, total - 1)].label}</b>
            </>
          )}
        </span>
      </div>
      {hint !== undefined && hint !== "" && <div key={hint} className="sg-hint sg-swap" aria-live="polite">{hint}</div>}
      {children}
      <ol className="sg-bar">
        {steps.map((s) => (
          <li key={s.label} className={`sg-seg sg-${s.state}`} title={s.label} aria-label={`${s.label}: ${s.state}`} aria-current={s.state === "current" ? "step" : undefined} />
        ))}
      </ol>
      {busy && <div className="sg-busy" role="progressbar" aria-label="Waiting for tram 1015" />}
    </nav>
  );
}
