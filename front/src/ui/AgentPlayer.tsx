import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { AgentFrame } from "./AgentFrame";
import { Icon } from "./icons";
import { captionOf, dockName, isLivePhase, statusOf, type DockItem } from "./agentFrames";

export interface AgentPlayerProps {
  item: DockItem;
  onClose: () => void;
  /** Open the H platform page of the agent ("Watch agent"). */
  onOpenLive?: () => void;
}

const FOCUSABLE = "button:not([disabled]), [href], [tabindex]:not([tabindex='-1'])";

/**
 * The bigger view of one agent: the frame, play/pause (following the live frame), previous and next
 * step, the list of steps with their captions and times. Esc closes, Tab stays inside.
 */
export function AgentPlayer({ item, onClose, onOpenLive }: AgentPlayerProps) {
  const { frames } = item;
  const live = isLivePhase(item.phase);
  // null: follow the live frame. A number: the user stayed on that frame (Frame.index).
  const [pinned, setPinned] = useState<number | null>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const listRef = useRef<HTMLOListElement>(null);

  const lastPos = frames.length - 1;
  const pos = pinned === null ? lastPos : Math.max(0, frames.findIndex((f) => f.index === pinned));
  const frame = frames[pos];
  const following = pinned === null;

  const goTo = (p: number) => {
    const clamped = Math.max(0, Math.min(lastPos, p));
    setPinned(clamped >= lastPos ? null : frames[clamped].index);
  };

  // Focus goes in, and comes back where it was.
  useEffect(() => {
    const before = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    panelRef.current?.querySelector<HTMLElement>("[data-autofocus]")?.focus();
    return () => before?.focus();
  }, []);

  // The current step stays in view in the list.
  useEffect(() => {
    listRef.current?.querySelector<HTMLElement>("[aria-current='step']")?.scrollIntoView({ block: "nearest" });
  }, [pos, frames.length]);

  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    // Nothing typed in here reaches the radio (Space is push-to-talk, arrows skip call turns) or
    // the cockpit's "Esc refuses the final click".
    e.stopPropagation();
    if (e.key === "Escape") {
      e.preventDefault();
      onClose();
    } else if (e.key === "ArrowLeft") {
      e.preventDefault();
      goTo(pos - 1);
    } else if (e.key === "ArrowRight") {
      e.preventDefault();
      goTo(pos + 1);
    } else if (e.key === "Tab") {
      const nodes = [...(panelRef.current?.querySelectorAll<HTMLElement>(FOCUSABLE) ?? [])];
      if (nodes.length === 0) return;
      const first = nodes[0];
      const last = nodes[nodes.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    }
  };

  const status = statusOf(item);
  const label = dockName(item.target);

  return (
    <div className="ap-overlay" data-agent-player="" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div
        className="ap-panel"
        role="dialog"
        aria-modal="true"
        aria-label={`${label} agent: ${item.title}`}
        ref={panelRef}
        onKeyDown={onKeyDown}
        onKeyUp={(e) => e.stopPropagation()}
      >
        <div className="ap-head">
          <span className="ap-target">{label}</span>
          <span className="ap-title" title={item.title}>{item.title}</span>
          <span
            className={`ad-status ad-status-${status.tone}`}
            {...(status.tone === "live" ? { role: "img", "aria-label": "Agent working", title: "Agent working" } : {})}
          >
            <span className="ad-status-dot" aria-hidden="true" />
            {status.tone === "live" ? "" : status.text}
          </span>
          <button
            type="button"
            className="ap-btn"
            onClick={onOpenLive}
            disabled={onOpenLive === undefined}
            title="Open the agent's page on the H platform"
          >
            Open in H ↗
          </button>
          <button type="button" className="ap-close" onClick={onClose} aria-label="Close" data-autofocus="">
            <Icon name="x" size={14} />
          </button>
        </div>

        <div className="ap-body">
          <div className="ap-main">
            <AgentFrame frames={frames} current={frame?.index ?? null} live={live && following} size="lg" />
            <div className="ap-caption" aria-live="polite">{captionOf(item, frame)}</div>
            <div className="ap-controls">
              <button type="button" className="ap-ctl" onClick={() => goTo(pos - 1)} disabled={pos <= 0} aria-label="Previous step">‹</button>
              <button
                type="button"
                className="ap-ctl"
                onClick={() => (following ? setPinned(frame?.index ?? null) : setPinned(null))}
                aria-label={following ? "Pause: stay on this step" : "Play: follow the live screen"}
                aria-pressed={!following}
              >
                <Icon name={following ? "pause" : "play"} size={13} />
              </button>
              <button type="button" className="ap-ctl" onClick={() => goTo(pos + 1)} disabled={pos >= lastPos} aria-label="Next step">›</button>
              <span className="ap-count">Step {pos + 1} of {frames.length}</span>
              {!following && (
                <button type="button" className="ap-live" onClick={() => setPinned(null)}>
                  {live ? "Back to live" : "Last step"}
                </button>
              )}
            </div>
          </div>

          <ol className="ap-steps" ref={listRef} aria-label="Steps">
            {frames.map((f, i) => {
              const lastFrame = i === lastPos;
              const text = f.next_action?.label ?? (lastFrame ? (live ? "Waiting for the next step…" : "Final screen") : "…");
              return (
                <li key={f.index}>
                  <button
                    type="button"
                    className={`ap-step${i === pos ? " ap-step-on" : ""}${f.next_action === null && live ? " ap-step-wait" : ""}`}
                    aria-current={i === pos ? "step" : undefined}
                    onClick={() => goTo(i)}
                  >
                    <span className="ap-step-n">{i + 1}</span>
                    <span className="ap-step-text">{text}</span>
                    <span className="ap-step-ts">{f.ts}</span>
                  </button>
                </li>
              );
            })}
          </ol>
        </div>
      </div>
    </div>
  );
}
