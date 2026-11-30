// One box of the thread, per agent (one per tool action): a small box of FIXED height, like a line of a chat:
// the tool chip, a short title and ONE status chip (Working / Waiting for you / Checking… / Done ✓ / Stopped).
// It never grows or shrinks by itself: the status chip cross-fades in place, whatever the agent does. The details
// (why, the fields the agent filled in, "What it is doing", the agent's notes) are hidden until the person clicks
// the box (smooth expand); nothing opens or closes automatically.
// When this action is the question of the black bar above the chat box, the box shows the selected state
// (accent outline, "Waiting for you"), and settles to Done ✓ / Declined when the person answers.
// The live screenshot stays in the Agent tabs of the Environment column, not here.
import { useEffect, useRef, useState } from "react";
import type { Action, ConfirmationRequested } from "@contrat/types";
import { Icon, Spinner } from "../ui";
import { chipLabel, chipTitle } from "./toolChip";
import { Collapse } from "./Collapse";
import { ConfirmCard, autoConfirmS } from "./ConfirmCard";
import { confirmView } from "./confirmTemplates";
import { announceFocusTool, useChainState } from "./useChainState";
import { Orchestration } from "./Orchestration";
import { liveLine } from "./liveLine";
import { plainThought } from "./plainSteps";
import { useHoverStep } from "./hoverStep";
import { TICK_MS, advance, revealed } from "./typewriter";

export type Reasoning = { kind: "thinking" | "saying"; text: string; typing: boolean; full?: string }[];

type Tone = "idle" | "work" | "wait" | "ok" | "warn" | "bad";

const VALIDATED_MS = 4000;
/** How long the result line stays under a finished row before it folds away. */
const RESULT_HOLD_MS = 2600;

/** Plain-English status of an action, as a chip. `auto`: Senna checks the fields by itself (auto_confirm_s). */
export function statusOf(a: Action, opts: { auto?: boolean; validated?: boolean } = {}): { label: string; tone: Tone; busy: boolean } {
  if (opts.validated && a.status !== "awaiting_confirmation") return { label: "Validated by Senna ✓", tone: "ok", busy: false };
  switch (a.status) {
    case "proposed":
      return { label: "Waiting to start", tone: "idle", busy: false };
    case "approved":
      return { label: "Starting…", tone: "work", busy: true };
    case "running":
      if (a.target === "call") return { label: "On the phone", tone: "work", busy: true };
      return a.steps.length === 0 ? { label: "Starting…", tone: "work", busy: true } : { label: "Working", tone: "work", busy: true };
    case "awaiting_confirmation":
      return opts.auto ? { label: "Checking…", tone: "work", busy: true } : { label: "Waiting for you", tone: "wait", busy: false };
    case "done":
      if (a.verified === false) return { label: "Done, not verified", tone: "warn", busy: false };
      return { label: "Done ✓", tone: "ok", busy: false };
    case "failed":
      return { label: "Failed", tone: "bad", busy: false };
    case "stopped":
      return { label: "Stopped", tone: "bad", busy: false };
    case "rejected":
      return { label: "Declined", tone: "idle", busy: false };
  }
}

/** The agent has nothing left to do. */
export function isFinished(a: Action): boolean {
  return a.status === "done" || a.status === "rejected" || a.status === "stopped" || a.status === "failed";
}

export interface AgentBlockViewProps {
  action: Action;
  /** Force the card's place in the validation chain (the gallery); by default it comes from the store. */
  chain?: "next" | "waiting" | "auto" | "none";
  open: boolean;
  onToggle: () => void;
  reasoning: Reasoning;
  confirmation?: ConfirmationRequested;
  secondsLeft: number;
  busy?: boolean;
  /** Enter / Esc answer the validation (exactly one agent waits). */
  keys?: boolean;
  /**
   * The question card sits in the block (default). The cockpit turns it off: the question is asked in the dock above
   * the chat box (ValidationBar), the block keeps its status and what the agent is doing.
   */
  confirmInline?: boolean;
  onAccept?: () => void;
  onRefuse?: () => void;
  onRetry?: () => void;
  onStop?: () => void;
}

/** The agent's notes are often a French quote from the tool ("Évènement enregistré – n° 505800"): not for this line. */
const looksFrench = (t: string) => /[àâçéèêëîïôùûœ]|\b(enregistr\w*|évènement|le|la|les|des|une?|diffusion|prêt)\b/i.test(t);

/** At most ONE line: the newest English thought of the agent, shortened. Two lines saying the same thing never show. */
export function lastWords(reasoning: Reasoning): { text: string; typing: boolean; kind: Reasoning[number]["kind"]; cut: boolean } | null {
  for (let i = reasoning.length - 1; i >= 0; i -= 1) {
    const t = reasoning[i];
    if (t.text === "" || looksFrench(t.text)) continue;
    const p = plainThought(t.text);
    return { text: p.text, typing: t.typing, kind: t.kind, cut: p.cut };
  }
  return null;
}

/** "What it is doing": the flow, the agent's last words (one line), and the raw notes on demand. */
function Doing({ action, reasoning, withFlow = true, withSays = true }: { action: Action; reasoning: Reasoning; withFlow?: boolean; withSays?: boolean }) {
  const last = withSays ? lastWords(reasoning) : null;
  return (
    <div className="ab-doing">
      <div className="ab-doing-title">What it is doing</div>
      {withFlow && <Orchestration action={action} />}
      {last && (
        <div className="ab-says" aria-label="What the agent says">
          <p className={`ab-say ab-${last.kind}`}>
            {last.text}
            {last.typing && !last.cut && <span className="ab-caret" aria-hidden="true" />}
          </p>
        </div>
      )}
      {(reasoning.length > 0 || action.steps.length > 0) && (
        <details className="ab-raw">
          <summary>Show the agent’s own notes</summary>
          {reasoning.map((t, i) =>
            t.text === "" ? null : (
              <p key={i} className={`ab-thought ab-${t.kind}${t.typing ? " ab-typing" : ""}`}>
                {t.text}
                {t.typing && <span className="ab-caret" aria-hidden="true" />}
              </p>
            ),
          )}
          {action.steps.length > 0 && (
            <ol className="ab-raw-steps" aria-label="Steps">
              {action.steps.map((s, i) => (
                <li key={i}>{s}</li>
              ))}
            </ol>
          )}
        </details>
      )}
    </div>
  );
}

export function AgentBlockView({
  action,
  chain: chainProp,
  open,
  onToggle,
  reasoning,
  confirmation,
  secondsLeft,
  busy = false,
  keys = false,
  confirmInline = true,
  onAccept,
  onRefuse,
  onRetry,
  onStop,
}: AgentBlockViewProps) {
  const awaiting = action.status === "awaiting_confirmation";
  const chainStore = useChainState(action.id);
  const chain = chainProp ?? chainStore;

  // Senna validates by itself (auto_confirm_s): the chip says "Checking…", then "Validated by Senna ✓" for a few
  // seconds, then the normal status. Same box, same height: only the chip's text changes.
  const auto = autoConfirmS(confirmation);
  const sawAuto = useRef(false);
  const [validated, setValidated] = useState(false);
  if (awaiting && auto !== null) sawAuto.current = true;
  useEffect(() => {
    if (awaiting || !sawAuto.current) return;
    setValidated(true);
    const t = setTimeout(() => setValidated(false), VALIDATED_MS);
    return () => clearTimeout(t);
  }, [awaiting]);
  const status = statusOf(action, { auto: auto !== null, validated });
  const canRetry = (action.status === "failed" || action.status === "stopped") && action.target !== "call";
  const canStop = (action.status === "running" || action.status === "approved") && action.target !== "call";
  const selected = chain === "next";

  // The live line under the title: reserved while the action works or waits, so nothing moves during the work.
  // When it ends the line says the result for a moment, then folds away smoothly (the one calm height change).
  const finished = isFinished(action);
  const wasFinished = useRef(finished);
  const [holding, setHolding] = useState(false);
  useEffect(() => {
    if (finished && !wasFinished.current) {
      setHolding(true);
      const t = setTimeout(() => setHolding(false), RESULT_HOLD_MS);
      wasFinished.current = true;
      return () => clearTimeout(t);
    }
    wasFinished.current = finished;
  }, [finished]);
  const lineOn = !finished || holding;
  const lineText = liveLine(action, { auto: auto !== null, thought: lastWords(reasoning)?.text ?? null });
  const lastLine = useRef(lineText);
  if (lineOn) lastLine.current = lineText; // while it folds away it keeps its last words

  // Focus on validate: the Agent tabs panel brings this tool to the front (and a chip flies to its tab, see
  // toolFlight.ts) when the regulator says Yes (click or Enter) or when Senna's own check completes. Once per waiting episode.
  const focused = useRef(false);
  const wasAwaiting = useRef(awaiting);
  const [justValidated, setJustValidated] = useState(false);
  const focusOnce = () => {
    if (focused.current) return;
    focused.current = true;
    announceFocusTool(action);
  };
  useEffect(() => {
    if (awaiting) {
      // Senna's own check (auto_confirm_s): the tab is announced when the check completes, not when it starts.
      if (auto === null) focused.current = false;
    } else if (wasAwaiting.current && (action.status === "running" || action.status === "approved" || action.status === "done")) {
      // The Yes came from the keyboard (LiveChat binds Enter), or Senna's check just completed: same event, once.
      focusOnce();
      if (auto === null) setJustValidated(true);
    }
    wasAwaiting.current = awaiting;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [awaiting, action.status]);
  useEffect(() => {
    if (!justValidated) return;
    const t = setTimeout(() => setJustValidated(false), 1600);
    return () => clearTimeout(t);
  }, [justValidated]);
  const accept = () => {
    focusOnce();
    setJustValidated(true);
    onAccept?.();
  };

  // Mouse over, or keyboard focus in, the card: the Environment column lights up the procedure step it serves.
  const point = useRef({ hover: false, focus: false });
  const setHover = useHoverStep((s) => s.set);
  const clearHover = useHoverStep((s) => s.clear);
  const update = (patch: Partial<typeof point.current>) => {
    point.current = { ...point.current, ...patch };
    if (point.current.hover || point.current.focus) setHover(action.id);
    else clearHover(action.id);
  };
  useEffect(() => () => clearHover(action.id), [action.id, clearHover]);

  const fields = confirmation?.fields ?? action.fields;
  const rows = confirmView(action, fields, confirmation?.summary).rows;
  const hasDoing = action.steps.length > 0 || reasoning.length > 0;

  return (
    <article
      className={`ab ab-${status.tone}${open ? " ab-open" : ""}${selected ? " ab-selected" : ""}${chain === "waiting" ? " ab-queued" : ""}${justValidated ? " ab-just" : ""}`}
      data-action={action.id}
      data-chain={chain}
      aria-label={action.title}
      onMouseEnter={() => update({ hover: true })}
      onMouseLeave={() => update({ hover: false })}
      onFocus={() => update({ focus: true })}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node | null)) update({ focus: false });
      }}
    >
      {/* The whole row opens the details (the button inside is the keyboard way in). */}
      <header
        className="ab-head"
        onClick={(e) => {
          // A mouse click must not leave the focus on the box: Enter / Esc then keep answering the black bar.
          if (e.detail > 0) (document.activeElement as HTMLElement | null)?.blur();
          onToggle();
        }}
      >
        <button type="button" className="ab-toggle" aria-expanded={open} title={action.title}>
          <Icon name="chevronRight" size={12} className="ab-chev" />
          <span className="ab-chip" title={chipTitle(action.target)} aria-label={chipTitle(action.target)}>{chipLabel(action.target)}</span>
          <span className="ab-goal">{action.title}</span>
        </button>
        <span className="ab-side">
          {canRetry && (
            <button
              type="button"
              className="ab-link ab-retry"
              disabled={busy}
              onClick={(e) => {
                e.stopPropagation();
                onRetry?.();
              }}
            >
              Retry
            </button>
          )}
          {canStop && (
            <button
              type="button"
              className="ab-link ab-link-quiet"
              disabled={busy}
              onClick={(e) => {
                e.stopPropagation();
                onStop?.();
              }}
            >
              Stop
            </button>
          )}
          <span className={`ab-status ab-status-${status.tone}`} role="status" title={action.status === "done" && action.verified ? "Verified in the software" : undefined}>
            {/* keyed: a new status cross-fades in place, the chip never changes height */}
            <span className="ab-status-in" key={status.label}>
              {status.busy && <Spinner size={10} />}
              {status.label}
            </span>
          </span>
        </span>
      </header>

      <div className={`ab-live${lineOn ? "" : " ab-live-off"}`}>
        <div className="ab-live-clip">
          <div className="ab-live-in">
            {/* keyed: a new sentence cross-fades in place, the line never changes height */}
            <span className={`ab-live-text${finished ? " ab-live-done" : ""}`} key={lastLine.current}>
              {lastLine.current}
            </span>
          </div>
        </div>
      </div>

      <Collapse open={open}>
        <div className="ab-body">
          {awaiting && confirmInline && auto === null ? (
            <ConfirmCard
              action={action}
              summary={confirmation?.summary}
              fields={fields}
              secondsLeft={secondsLeft}
              busy={busy}
              keys={keys}
              autoSeconds={auto}
              onAccept={accept}
              onRefuse={onRefuse}
              details={
                <>
                  {action.reason && <p className="ab-reason">Why: {action.reason}</p>}
                  <Doing action={action} reasoning={reasoning} withSays={false} />
                </>
              }
            />
          ) : (
            <>
              {action.reason && <p className="ab-reason">{action.reason}</p>}
              {rows.length > 0 && (
                <dl className="cc-fields" aria-label="What Senna filled in">
                  {rows.map(({ label, value }, i) => (
                    <div className="cc-field" key={`${label}-${i}`}>
                      <dt>{label}</dt>
                      <dd>{value}</dd>
                    </div>
                  ))}
                </dl>
              )}
              {hasDoing && <Doing action={action} reasoning={reasoning} withSays={!awaiting} />}
            </>
          )}
        </div>
      </Collapse>
    </article>
  );
}

export interface AgentBlockProps extends Omit<AgentBlockViewProps, "reasoning"> {}

/** The block wired to the typewriter: it owns the reveal clock of its agent's reasoning. */
export function AgentBlock(props: AgentBlockProps) {
  const [, setTick] = useState(0);
  const id = props.action.id;
  useEffect(() => {
    const timer = setInterval(() => {
      if (advance(id)) setTick((n) => n + 1);
    }, TICK_MS);
    return () => clearInterval(timer);
  }, [id]);
  return <AgentBlockView {...props} reasoning={revealed(props.action)} />;
}
