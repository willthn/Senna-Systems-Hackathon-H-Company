import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { STANDBY_TEXT, hasPoint, type AgentFrame as Frame, type AgentNextAction } from "./agentFrames";

export interface AgentFrameProps {
  frames: Frame[];
  /** `index` of the frame to show (the frame object's own index, not its position). */
  current: number | null;
  /** The agent is working: subtle shimmer between frames, and the action is played before the next frame. */
  live?: boolean;
  size?: "sm" | "md" | "lg";
  className?: string;
}

const FADE_MS = 280;
/** On a live arrival: time the pointer gets to glide and click on the old frame before the next one fades in. */
const ACT_MS = 750;

/**
 * The last picture of each AgentFrame that has just unmounted. A card that switches to another view (another
 * page of the tool) remounts its frame; the new one takes the old picture as its starting layer, so the
 * switch is a cross-fade instead of a flash of black. Entries older than HANDOFF_MS are stale.
 */
const HANDOFF_MS = 80;
const handoffs: { url: string; at: number }[] = [];
const takeHandoff = (): string | null => {
  const now = performance.now();
  while (handoffs.length > 0 && now - handoffs[0].at > HANDOFF_MS) handoffs.shift();
  return handoffs.shift()?.url ?? null;
};

interface Pointer {
  x: number;
  y: number;
  kind: AgentNextAction["kind"];
  label: string;
  key: number;
}

/**
 * A tiny video made of an agent's screenshots: cross-fades to each new frame and draws the pointer
 * of the step on it (a ring that glides to the click, a caret for typing, an arrow for scrolling).
 * The 16:10 box is there from the first render, so nothing moves when the first image lands.
 */
export function AgentFrame({ frames, current, live = false, size = "sm", className }: AgentFrameProps) {
  const [layers, setLayers] = useState<string[]>([]);
  // The picture inherited from the previous view: already on screen, so it must not fade in again.
  const [still, setStill] = useState<string | null>(null);
  const layersRef = useRef(layers);
  layersRef.current = layers;
  // The cursor starts at the centre, hidden: the first move glides from there, not from a corner.
  const [ptr, setPtr] = useState<Pointer>({ x: 0.5, y: 0.5, kind: "wait", label: "", key: -1 });
  const [ptrOn, setPtrOn] = useState(false);
  const framesRef = useRef(frames);
  framesRef.current = frames;
  const shownRef = useRef<number | null>(null); // Frame.index on screen
  const settle = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => () => clearTimeout(settle.current), []);

  useLayoutEffect(() => {
    const inherited = takeHandoff();
    // Only when this view has a picture of its own to fade to (else it would show another view's screen).
    if (inherited !== null && frames.length > 0) {
      setLayers([inherited]);
      setStill(inherited);
    }
    return () => {
      const l = layersRef.current;
      if (l.length > 0) handoffs.push({ url: l[l.length - 1], at: performance.now() });
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const byIndex = (i: number) => framesRef.current.find((f) => f.index === i);
    const target = current === null ? undefined : byIndex(current);
    if (target === undefined) return;

    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;

    const aim = (f: Frame) => {
      const n = f.next_action;
      // Hidden on the last frame of an agent that is done: nothing more will happen there.
      const last = framesRef.current[framesRef.current.length - 1];
      if (hasPoint(n) && (live || f.index !== last?.index)) {
        setPtr({ x: n.x, y: n.y, kind: n.kind, label: n.label, key: f.index });
        setPtrOn(true);
      } else {
        setPtrOn(false);
      }
    };
    const show = (f: Frame) => {
      const img = new Image();
      img.onload = () => {
        if (cancelled) return;
        shownRef.current = f.index;
        setLayers((l) => (l[l.length - 1] === f.url ? l : [...l.slice(-1), f.url]));
        aim(f);
        clearTimeout(settle.current);
        settle.current = setTimeout(() => setLayers((l) => l.slice(-1)), FADE_MS + 60);
      };
      img.src = f.url; // a failed image keeps the previous one on screen
    };

    const onScreen = shownRef.current;
    if (onScreen === null || onScreen === target.index) {
      if (onScreen === null) show(target);
      else aim(target);
    } else {
      const old = byIndex(onScreen);
      // Live and moving forward: first let the pointer do the old frame's step, then fade to the new frame.
      if (live && target.index > onScreen && old !== undefined && hasPoint(old.next_action)) {
        aim(old);
        timer = setTimeout(() => show(target), ACT_MS);
      } else {
        show(target);
      }
    }
    return () => {
      cancelled = true;
      if (timer !== undefined) clearTimeout(timer);
    };
  }, [current, frames, live]);

  const typed = ptr.kind === "type";
  return (
    <span className={["af", `af-${size}`, layers.length === 0 ? "af-black" : "", className].filter(Boolean).join(" ")}>
      {layers.length === 0 && (
        <span className="af-standby">
          <span className="af-standby-text">{STANDBY_TEXT}</span>
        </span>
      )}
      {layers.map((url) => (
        <img key={url} className={url === still ? "af-img af-img-still" : "af-img"} src={url} alt="" draggable={false} />
      ))}
      {live && layers.length > 0 && <span className="af-shimmer" aria-hidden="true" />}
      <span
        className={`af-ptr af-ptr-${ptr.kind}${ptrOn && layers.length > 0 ? " af-ptr-on" : ""}`}
        style={{ left: `${ptr.x * 100}%`, top: `${ptr.y * 100}%` }}
        aria-hidden="true"
      >
        {/* The tip of the arrow is the origin of this element: it sits exactly on (x, y). */}
        <svg key={ptr.key} className={`af-cursor${ptr.kind === "click" ? " af-cursor-press" : ""}`} viewBox="0 0 13 20" overflow="visible">
          <path d="M0 0 L0 16 L3.9 12.5 L6.5 18.6 L9.1 17.5 L6.5 11.6 L11.7 11.6 Z" />
        </svg>
        {ptr.kind === "scroll" && <span className="af-arrow">↓</span>}
        {typed && (
          <span className={`af-chip${ptr.x > 0.55 ? " af-chip-left" : ""}`}>
            <span className="af-chip-text">{ptr.label}</span>
            <span className="af-caret" />
          </span>
        )}
      </span>
    </span>
  );
}
