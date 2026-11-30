// The Environment column glides down to the Agent tabs when a validation phase starts (the first agent screens
// arrive, or an approval is asked), so the person sees where the work happens: the section header lands right under
// the "Environment" title, as many cards as possible in view; then a one-shot glow on the section and a pop of its
// counter (env.css, data-glow). It never fights the person: no auto-scroll within 4 s of their own scroll, never
// when the column is a drawer (narrow screens). prefers-reduced-motion: an instant scroll, no glow.
import { NARROW_QUERY } from "./panelUi";
import { reducedMotion } from "./Flyer";

const QUIET_MS = 4000;
const SCROLL_MS = 560;
const GLOW_MS = 1000;
const EASE = (t: number) => 1 - (1 - t) ** 3;

let lastManual = 0;
let lockUntil = 0;
let cancelTween: (() => void) | null = null;

/** True while the column is gliding on its own: other code must not start a scroll of its own then. */
export const scrollLocked = (): boolean => performance.now() < lockUntil;

/** Notes the person's own scrolling (wheel, touch, drag, keys) on the column that holds `host`; returns the cleanup. */
export function watchManualScroll(host: HTMLElement): () => void {
  const sc = host.closest<HTMLElement>(".env-scroll");
  if (!sc) return () => undefined;
  const on = () => {
    lastManual = Date.now();
    cancelTween?.(); // they take over: the glide stops where it is
  };
  const events = ["wheel", "touchstart", "pointerdown", "keydown"] as const;
  events.forEach((e) => sc.addEventListener(e, on, { passive: true }));
  return () => events.forEach((e) => sc.removeEventListener(e, on));
}

function glow(host: HTMLElement) {
  host.removeAttribute("data-glow");
  void host.offsetWidth; // restart the animation
  host.setAttribute("data-glow", "1");
  window.setTimeout(() => host.removeAttribute("data-glow"), GLOW_MS + 80);
}

/** Scrolls the column to the Agent tabs and lights the section up. False when it did not (drawer, manual scroll, no cards). */
export function autoScrollToAgentTabs(host: HTMLElement): boolean {
  const sc = host.closest<HTMLElement>(".env-scroll");
  const head = host.querySelector<HTMLElement>(".apn-head");
  if (!sc || !head || window.matchMedia(NARROW_QUERY).matches) return false;
  if (Date.now() - lastManual < QUIET_MS) return false;
  const from = sc.scrollTop;
  const to = Math.max(0, Math.min(sc.scrollHeight - sc.clientHeight, from + head.getBoundingClientRect().top - sc.getBoundingClientRect().top - 6));
  cancelTween?.();
  if (reducedMotion()) {
    sc.scrollTop = to;
    return true;
  }
  glow(host);
  if (Math.abs(to - from) < 4) return true;
  const start = performance.now();
  lockUntil = start + SCROLL_MS + 120;
  let raf = 0;
  let finished = false;
  const end = () => {
    if (finished) return;
    finished = true;
    cancelAnimationFrame(raf);
    window.clearTimeout(fallback);
    cancelTween = null;
    lockUntil = 0;
  };
  const step = (now: number) => {
    if (finished) return;
    const t = Math.min(1, (now - start) / SCROLL_MS);
    sc.scrollTop = from + (to - from) * EASE(t);
    if (t < 1) raf = requestAnimationFrame(step);
    else end();
  };
  // In a background tab the frames stop: still land on the target.
  const fallback = window.setTimeout(() => {
    if (finished) return;
    sc.scrollTop = to;
    end();
  }, SCROLL_MS + 150);
  cancelTween = end;
  raf = requestAnimationFrame(step);
  return true;
}
