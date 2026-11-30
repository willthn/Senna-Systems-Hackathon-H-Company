import { useEffect, useRef, useState, type CSSProperties, type KeyboardEvent } from "react";
import type { ActionTarget } from "@contrat/types";
import { AgentFrame } from "./AgentFrame";
import { AgentPlayer } from "./AgentPlayer";
import { Icon } from "./icons";
import { captionOf, dockName, isLivePhase, sessionLabel, statusOf, type DockGroup } from "./agentFrames";

export interface AgentPanelProps {
  /** One per software (SAEIV, SIV, main courante), in the order their first agent started. */
  groups: DockGroup[];
  /** The cards are shown (else only the "Agent tabs" head, to open them again). */
  open: boolean;
  /** "column": fills its parent, the Environment column (the layout gives it its width). "inline": a fixed-width panel inside its parent (gallery). */
  mode?: "column" | "inline";
  /** The chevron of the head: collapses or expands the cards. */
  onToggle?: () => void;
  /** The × of a finished card: every session of that software goes away. */
  onDismiss?: (ids: string[]) => void;
  /** The selector of a card with several sessions. */
  onSelect?: (target: ActionTarget, id: string) => void;
  /** A click on a card's screen: the selected agent's page on the H platform. */
  onOpenLive?: (id: string) => void;
}

const FINISHED = new Set(["done", "failed", "stopped"]);

/**
 * "Agent tabs": the live screens of the agents, ONE card per software like the tabs of a browser. A card
 * shows the latest screenshot of the selected session (cross-fading, with the pointer of its step); when a
 * software has several sessions a small selector under the title switches between them. A click on the
 * screen opens the agent's page on H; the small expand icon opens the bigger player.
 */
export function AgentPanel({ groups, open, mode = "column", onToggle, onDismiss, onSelect, onOpenLive }: AgentPanelProps) {
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const seen = useRef(0);

  // A new card scrolls into view at the bottom of the stack.
  useEffect(() => {
    if (groups.length > seen.current) listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: "smooth" });
    seen.current = groups.length;
  }, [groups.length]);

  const sessions = groups.flatMap((g) => g.sessions);
  const expanded = expandedId === null ? undefined : sessions.find((i) => i.id === expandedId);
  const cls = ["apn", mode === "inline" ? "apn-inline" : "apn-col", open ? "apn-open" : ""].filter(Boolean).join(" ");

  if (groups.length === 0) return null; // no cards (simulated, replay): no panel at all

  return (
    <>
      <aside className={cls} aria-label="Agent tabs">
        <div className="apn-inner">
          <div className="apn-head">
            <span>Agent tabs</span>
            <span className="apn-count">{groups.length}</span>
            {onToggle && (
              <button
                type="button"
                className="apn-btn apn-x"
                onClick={onToggle}
                aria-expanded={open}
                aria-label={open ? "Collapse the agent tabs" : "Show the agent tabs"}
                title={open ? "Collapse" : "Show"}
              >
                <Icon name="chevronDown" size={12} className={open ? undefined : "apn-chev-closed"} />
              </button>
            )}
          </div>
          {open && (
            <div className="apn-list" ref={listRef}>
              {groups.map((g, i) => {
                const it = g.selected;
                // The screen shows the selected session's picture, or the last picture of the tool's other
                // sessions while this one has none yet (then it is not "live": no sheen, no pointer).
                const shot = g.shotFrom;
                const last = shot.frames[shot.frames.length - 1];
                const lastOwn = it.frames[it.frames.length - 1];
                const s = statusOf(it);
                const link = it.liveUrl !== null && onOpenLive !== undefined;
                const go = () => link && onOpenLive?.(it.id);
                const onKey = (e: KeyboardEvent<HTMLElement>) => {
                  if (e.target === e.currentTarget && (e.key === "Enter" || e.key === " ")) {
                    e.preventDefault();
                    go();
                  }
                };
                const name = dockName(g.target);
                const allFinished = g.sessions.every((x) => FINISHED.has(x.phase));
                return (
                  <div
                    key={g.target}
                    className="apn-card"
                    data-agent-tool={g.target}
                    style={{ "--n": Math.min(i, 3) } as CSSProperties}
                  >
                    <div className="apn-top">
                      <span className="apn-name">{name}</span>
                      <span className="apn-title" title={it.title}>{it.title}</span>
                      <span
                        className={`ad-status ad-status-${s.tone}`}
                        {...(s.tone === "live" ? { role: "img", "aria-label": "Agent working", title: "Agent working" } : {})}
                      >
                        <span className="ad-status-dot" aria-hidden="true" />
                        {s.tone === "live" ? "" : s.tone === "ok" ? "✓ " + s.text : s.text}
                      </span>
                      {it.frames.length > 0 && (
                        <button
                          type="button"
                          className="apn-btn apn-expand"
                          aria-label="Expand: step by step view"
                          title="Expand"
                          onClick={() => setExpandedId(it.id)}
                        >
                          ⤢
                        </button>
                      )}
                      {allFinished && (
                        <button
                          type="button"
                          className="apn-btn"
                          aria-label={`Dismiss the ${name} card`}
                          title="Dismiss"
                          onClick={() => onDismiss?.(g.sessions.map((x) => x.id))}
                        >
                          <Icon name="x" size={12} />
                        </button>
                      )}
                    </div>
                    {g.sessions.length > 1 && (
                      <div className="apn-sessions" role="tablist" aria-label={`${name} sessions`}>
                        {g.sessions.map((x) => (
                          <button
                            key={x.id}
                            type="button"
                            role="tab"
                            aria-selected={x.id === it.id}
                            className={`apn-session${x.id === it.id ? " apn-session-on" : ""}`}
                            title={x.title}
                            onClick={() => onSelect?.(g.target, x.id)}
                          >
                            {sessionLabel(x)}
                          </button>
                        ))}
                      </div>
                    )}
                    <span
                      className={`apn-shot${link ? " apn-shot-link" : ""}`}
                      {...(link ? { role: "link", tabIndex: 0, "aria-label": `${name} agent: ${it.title}. Open it in H`, onClick: go, onKeyDown: onKey } : {})}
                    >
                      <AgentFrame key={shot.id} frames={shot.frames} current={last?.index ?? null} live={shot === it && isLivePhase(it.phase)} size="md" />
                      {link && <span className="apn-open-hint" aria-hidden="true">Open in H ↗</span>}
                    </span>
                    <div className="apn-caption">{captionOf(it, lastOwn)}</div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </aside>
      {expanded !== undefined && expanded.frames.length > 0 && (
        <AgentPlayer
          item={expanded}
          onClose={() => setExpandedId(null)}
          onOpenLive={onOpenLive && expanded.liveUrl !== null ? () => onOpenLive(expanded.id) : undefined}
        />
      )}
    </>
  );
}
