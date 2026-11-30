// FLIP flight of a card into a slot of the Environment column (`data-env-slot="context" | "procedure"`).
// The card is drawn in a fixed layer at the rect it had, then moves and shrinks onto the slot (~500 ms). The
// destination is the slot's REAL rect, read again at every frame: the column keeps moving while the card is in
// the air (the Procedure block fills up and pushes Context down, a placeholder line becomes the real row), so
// a rect read at take-off would land too high. At the end the card has exactly the slot's rect; it fades out
// over the last stretch while the real block fades in (the slot is released from `data-hold` at that point), so
// there is no jump. With prefers-reduced-motion, or when the slot is not on screen (narrow viewport: the column
// is a closed drawer), it just fades. The slot's content is held back while the card is in the air
// (`data-hold` on <body>, see popup.css).
// Look: the card takes off exactly as it was (the black bar, the light plan card) and lands as the row of the
// Environment column. The card (scaled, so its text gets small) cross-fades into a "landing face" at real size,
// made of the real row's own classes: the card renders it with <FlyerLanding> (portalled into the flyer's
// unscaled layer). The faces swap over the middle of the flight, so there is no visual jump at landing.
import { createContext, useContext, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";

export const FLIGHT_MS = 500;
const FADE_MS = 220;
/** Share of the flight after which the card may fade out and the real block start to appear. */
const LAND_AT = 0.78;
const FADE_OUT_MS = 140;
/** How long the card waits on a slot that still shows its placeholder (the back has not answered yet). */
const WAIT_MAX_MS = 2500;

export type EnvSlot = "context" | "procedure";

export const reducedMotion = (): boolean => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** The slot's body, when it is really on screen (a closed drawer is translated out of the viewport). */
export function slotRect(slot: EnvSlot): DOMRect | null {
  const el = document.querySelector<HTMLElement>(`[data-env-slot="${slot}"]`);
  if (!el) return null;
  const r = el.getBoundingClientRect();
  if (r.width < 40) return null;
  const onScreen = r.right > 0 && r.left < window.innerWidth && r.bottom > 0 && r.top < window.innerHeight;
  if (!onScreen) return null;
  const panel = el.closest<HTMLElement>(".envpanel");
  if (panel && (panel.hasAttribute("inert") || getComputedStyle(panel).visibility === "hidden")) return null;
  return r;
}

/** Holds the content of Environment slots (space separated names) while a card is flying into them. */
export function useSlotHold(slots: EnvSlot[]): void {
  const key = slots.join(" ");
  useEffect(() => {
    if (key === "") return;
    document.body.dataset.hold = key;
    return () => {
      delete document.body.dataset.hold;
    };
  }, [key]);
}

/** Lets one slot go (it fades in) while the others stay held. */
function releaseSlot(slot: EnvSlot): void {
  const held = (document.body.dataset.hold ?? "").split(" ").filter((n) => n !== "" && n !== slot);
  if (held.length > 0) document.body.dataset.hold = held.join(" ");
  else delete document.body.dataset.hold;
}

const FlyerContext = createContext<HTMLElement | null>(null);

/** Content shown (unscaled) in the landing face of the Flyer that contains it; nothing outside a Flyer. */
export function FlyerLanding({ children }: { children: ReactNode }) {
  const target = useContext(FlyerContext);
  return target ? createPortal(children, target) : null;
}

const smooth = (t: number): number => {
  const x = Math.max(0, Math.min(1, t));
  return x * x * (3 - 2 * x);
};
const ease = (t: number): number => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
const lerp = (a: number, b: number, t: number): number => a + (b - a) * t;

export interface FlyerProps {
  /** Where the card was, in viewport coordinates. */
  from: DOMRect;
  slot: EnvSlot;
  onDone: () => void;
  children: ReactNode;
}

export function Flyer({ from, slot, onDone, children }: FlyerProps) {
  const el = useRef<HTMLDivElement>(null);
  const inner = useRef<HTMLDivElement>(null);
  const land = useRef<HTMLDivElement>(null);
  const [landNode, setLandNode] = useState<HTMLElement | null>(null);
  const done = useRef(onDone);
  done.current = onDone;

  useLayoutEffect(() => {
    const node = el.current;
    const content = inner.current;
    const landing = land.current;
    if (!node || !content || !landing) return;
    // A cleanup (React StrictMode runs effects twice in development) is not a landing.
    let finished = false;
    let dead = false;
    const finish = () => {
      if (finished || dead) return;
      finished = true;
      done.current();
    };

    const start = slotRect(slot);
    if (start === null || reducedMotion()) {
      const fade = node.animate([{ opacity: 1 }, { opacity: 0 }], { duration: FADE_MS, easing: "ease-out", fill: "forwards" });
      fade.finished.then(finish, finish);
      const safety = setTimeout(finish, FADE_MS + 400);
      return () => {
        dead = true;
        clearTimeout(safety);
        fade.cancel();
      };
    }

    let last: DOMRect = start;
    let shown = { left: from.left, top: from.top, width: from.width, height: from.height };
    let raf = 0;
    let fadeStart: number | null = null;
    const t0 = performance.now();
    const frame = (now: number) => {
      if (dead) return;
      const elapsed = now - t0;
      const t = Math.min(1, elapsed / FLIGHT_MS);
      const target = slotRect(slot) ?? last;
      last = target;
      if (t < 1) {
        const p = ease(t);
        shown = {
          left: lerp(from.left, target.left, p),
          top: lerp(from.top, target.top, p),
          width: lerp(from.width, target.width, p),
          height: lerp(from.height, target.height, p),
        };
      } else {
        // Landed: stay glued to the slot, gliding if it still moves (the column fills up as the back answers).
        const k = 0.25;
        shown = {
          left: lerp(shown.left, target.left, k),
          top: lerp(shown.top, target.top, k),
          width: lerp(shown.width, target.width, k),
          height: lerp(shown.height, target.height, k),
        };
      }
      const gap = Math.max(
        Math.abs(shown.left - target.left),
        Math.abs(shown.top - target.top),
        Math.abs(shown.width - target.width),
        Math.abs(shown.height - target.height),
      );
      if (t >= 1 && gap < 0.5) shown = { left: target.left, top: target.top, width: target.width, height: target.height };
      const scale = shown.width / from.width;
      node.style.left = `${shown.left}px`;
      node.style.top = `${shown.top}px`;
      node.style.width = `${shown.width}px`;
      node.style.height = `${shown.height}px`;
      // The card keeps its own width and is scaled by the width ratio; its height is set so that, once scaled, it fills the box.
      content.style.height = `${shown.height / scale}px`;
      content.style.transform = `scale(${scale})`;
      // Cross-fade of the faces over the end of the flight (the card is nearly at slot size by then, so the two
      // line up); after landing only the landing face is left.
      const swap = smooth((t - 0.6) / 0.32);
      content.style.opacity = String(1 - swap);
      landing.style.opacity = String(swap);

      // The card gives way to the real block once it is there: nearly landed, the slot filled with its real content
      // (not the "will appear here" placeholder), or at the latest after WAIT_MAX_MS.
      const placeholder = document.querySelector(`[data-env-slot="${slot}"] .env-empty`) !== null;
      const ready = t >= LAND_AT && gap < 3 && (!placeholder || elapsed > FLIGHT_MS + WAIT_MAX_MS);
      if (fadeStart === null && ready) {
        fadeStart = now;
        releaseSlot(slot);
      }
      const fade = fadeStart === null ? 0 : (now - fadeStart) / FADE_OUT_MS;
      node.style.opacity = String(Math.max(0, 1 - fade));
      if (fade >= 1) finish();
      else raf = requestAnimationFrame(frame);
    };
    raf = requestAnimationFrame(frame);
    const safety = setTimeout(finish, FLIGHT_MS + WAIT_MAX_MS + 1200);
    return () => {
      dead = true;
      cancelAnimationFrame(raf);
      clearTimeout(safety);
    };
    // The flight starts once, with the rect it was given.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return createPortal(
    <div
      ref={el}
      className="flyer"
      style={{ left: from.left, top: from.top, width: from.width, height: from.height }}
      aria-hidden="true"
    >
      <FlyerContext.Provider value={landNode}>
        <div ref={inner} className="flyer-inner" style={{ width: from.width, height: from.height }}>
          {children}
        </div>
      </FlyerContext.Provider>
      <div
        ref={(n) => {
          land.current = n;
          setLandNode(n);
        }}
        className="flyer-land"
      />
    </div>,
    document.body,
  );
}
