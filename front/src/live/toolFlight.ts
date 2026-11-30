// The small flight that tells the person where their Yes went: when a validation belongs to an agent doing
// computer use (SAEIV, SIV, main courante), a chip (tool label + check) takes off from the Yes button (or the
// matching box of the thread) and flies to that tool's tab in the Agent tabs panel. LiveDock then pulses the tab.
// ~520 ms, ease-out, transform and opacity only. With prefers-reduced-motion nothing flies (the pulse is enough).
// Presentation only: the DOM is read (rects), nothing is sent anywhere.
import type { ActionTarget } from "@contrat/types";
import { chipLabel } from "./toolChip";
import { reducedMotion } from "./Flyer";

const FLIGHT_MS = 520;
const EASE_OUT = "cubic-bezier(.2, .7, .2, 1)";
const EASE_IN = "cubic-bezier(.4, 0, .8, .6)";

const center = (r: DOMRect) => ({ x: r.left + r.width / 2, y: r.top + r.height / 2 });
const visible = (r: DOMRect) => r.width > 0 && r.height > 0;

/** Where the chip takes off: the Yes button of the black bar (still there when the click was a mouse click),
 * else the status of the box of the thread, else the box itself. */
export function flightOrigin(actionId: string): DOMRect | null {
  const pick = (sel: string) => {
    const el = actionId ? document.querySelector<HTMLElement>(sel.replace("$", CSS.escape(actionId))) : null;
    const r = el?.getBoundingClientRect() ?? null;
    return r && visible(r) ? r : null;
  };
  return pick('[data-confirm-card="$"] .sp-accept') ?? pick('[data-action="$"] .ab-status') ?? pick('[data-action="$"]');
}

/** The tab header of the tool in the Agent tabs panel; before its card exists, the panel's own header. */
function target(tool: ActionTarget): { rect: DOMRect; exact: boolean } | null {
  const own = document.querySelector<HTMLElement>(`.apn-card[data-agent-tool="${tool}"] .apn-top`) ?? document.querySelector<HTMLElement>(`[data-agent-tab="${tool}"]`);
  if (own) {
    own.scrollIntoView({ block: "nearest" }); // the card may sit below the fold of the Environment column
    const r = own.getBoundingClientRect();
    if (visible(r)) return { rect: r, exact: true };
  }
  const head = document.querySelector<HTMLElement>('.env-section[aria-label="Agent tabs"] .env-section-head, .apn-head, .tabstoggle');
  const r = head?.getBoundingClientRect();
  return r && visible(r) ? { rect: r, exact: false } : null;
}

function chip(tool: ActionTarget): HTMLElement {
  const outer = document.createElement("div");
  outer.className = "tflight";
  outer.setAttribute("aria-hidden", "true");
  const inner = document.createElement("div");
  inner.className = "tflight-chip";
  inner.innerHTML = `<svg width="10" height="10" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M3 8.5l3.2 3.2L13 4.6"/></svg>`;
  const label = document.createElement("span");
  label.textContent = chipLabel(tool);
  inner.appendChild(label);
  outer.appendChild(inner);
  return outer;
}

/**
 * Flies the chip from `from` (read by flightOrigin at the moment of the answer, before the bar goes away) to the
 * tool's tab. Resolves when it has landed (at once without a flight: reduced motion, nothing to fly from or to).
 * The target is looked up when called, so the panel must already be open (LiveDock opens it and waits for the card).
 */
export function flyToTool(tool: ActionTarget, from: DOMRect | null): Promise<void> {
  if (reducedMotion()) return Promise.resolve();
  const to = target(tool);
  if (!from || !to) return Promise.resolve();
  const a = center(from);
  const b = center(to.rect);
  // The landing point sits on the left part of the header, where the tool's name is.
  const bx = to.exact ? to.rect.left + Math.min(40, to.rect.width / 2) : b.x;
  const outer = chip(tool);
  document.body.appendChild(outer);
  const inner = outer.firstElementChild as HTMLElement;
  // The chip is positioned by its own centre: left/top at the origin, then translated. x and y use two easings: an arc.
  outer.style.left = `${a.x}px`;
  outer.style.top = `${a.y}px`;
  const dx = bx - a.x;
  const dy = b.y - a.y;
  const opts: KeyframeAnimationOptions = { duration: FLIGHT_MS, fill: "forwards" };
  const x = outer.animate([{ transform: "translateX(0)" }, { transform: `translateX(${dx}px)` }], { ...opts, easing: EASE_OUT });
  const y = inner.animate(
    [
      { transform: "translate(-50%, -50%) translateY(0) scale(1)", opacity: 0, offset: 0 },
      { transform: `translate(-50%, -50%) translateY(${dy * 0.35}px) scale(1)`, opacity: 1, offset: 0.14 },
      { transform: `translate(-50%, -50%) translateY(${dy * 0.82}px) scale(.82)`, opacity: 1, offset: 0.82 },
      { transform: `translate(-50%, -50%) translateY(${dy}px) scale(.6)`, opacity: 0, offset: 1 },
    ],
    { ...opts, easing: EASE_IN },
  );
  return Promise.all([x.finished, y.finished])
    .catch(() => undefined)
    .then(() => {
      outer.remove();
    });
}
