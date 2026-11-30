// The "Agent tabs" section of the Environment column: ONE live card per tool (SAEIV, SIV, main courante),
// each with a selector when the tool has several agent sessions. A card appears when that tool's first agent
// starts. Nothing at all when the back has no frames (simulated and replay mode).
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import type { Action, ActionTarget } from "@contrat/types";
import { useCockpit } from "../bus";
import { AgentPanel, type DockItem, type DockPhase } from "../ui";
import { groupByTarget, isActivePhase } from "../ui/agentFrames";
import { NARROW_QUERY, setDrawer, useNarrow, usePanelUi } from "./panelUi";
import { useActionFrames } from "./useActionFrames";
import { autoScrollToAgentTabs, scrollLocked, watchManualScroll } from "./agentScroll";
import { flightOrigin, flyToTool } from "./toolFlight";
import { watchAgent } from "./watch";

/** Without a frame yet (the first screenshot takes 5 to 8 s), a working agent keeps its card this long. */
const FIRST_FRAME_WAIT_MS = 25_000;
/** The user's own open/close choice, remembered until the demo is reset. */
const CHOICE_KEY = "senna.agentpanel";

const FOCUS_TOOLS: readonly string[] = ["saeiv", "siv", "main_courante"];
/** How long a "focus this tool" request waits for the tool's card (or the validated action's page) to exist. */
const FOCUS_WAIT_MS = 60_000;
const PULSE_MS = 650;

interface FocusRequest {
  tool: ActionTarget;
  actionId: string;
  at: number;
  pulsed: boolean;
  picked: boolean;
  scheduled: boolean;
  /** The chip flew to the tab (or there is nothing to fly): the tab can pulse now. */
  landed: boolean;
}

/** The tabs always come in this order, whatever is active (the order never moves: only a soft highlight says who works). */
const TOOL_ORDER: readonly string[] = ["saeiv", "main_courante", "siv"];
const rankOf = (t: string) => (TOOL_ORDER.includes(t) ? TOOL_ORDER.indexOf(t) : TOOL_ORDER.length);

const reducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Brings a tool's card into view. Returns false while that card is not on screen. */
function revealCard(tool: ActionTarget): HTMLElement | null {
  const el = document.querySelector<HTMLElement>(`.apn-card[data-agent-tool="${tool}"]`);
  if (!scrollLocked()) el?.scrollIntoView({ block: "nearest", behavior: reducedMotion() ? "auto" : "smooth" }); // not while the column glides to the tabs
  return el;
}

/** One-shot ring + header flash on a card (the CSS reads data-pulse). Restarts if it is already running. */
function pulseCard(el: HTMLElement) {
  el.removeAttribute("data-pulse");
  void el.offsetWidth; // restart the animation
  el.setAttribute("data-pulse", "1");
  window.setTimeout(() => el.removeAttribute("data-pulse"), PULSE_MS);
}

/** The scenario file's stand-in for an H agent-view link (contrat/events.md): no real agent behind it. */
const isPlaceholder = (a: Action) => a.live_url !== null && a.live_url.includes("example.com");

function phaseOf(a: Action): DockPhase | null {
  switch (a.status) {
    case "approved":
      return "waiting";
    case "running":
      return "running";
    case "awaiting_confirmation":
      return "awaiting";
    case "done":
      return "done";
    case "failed":
      return "failed";
    case "stopped":
      return "stopped";
    default:
      return null; // proposed, rejected: no screen
  }
}

function readChoice(): "open" | "closed" | null {
  try {
    const v = sessionStorage.getItem(CHOICE_KEY);
    return v === "open" || v === "closed" ? v : null;
  } catch {
    return null;
  }
}
function writeChoice(v: "open" | "closed" | null) {
  try {
    if (v === null) sessionStorage.removeItem(CHOICE_KEY);
    else sessionStorage.setItem(CHOICE_KEY, v);
  } catch {
    /* storage blocked: the choice just is not remembered */
  }
}

export function LiveDock() {
  const actions = useCockpit((s) => s.state.actions);
  const { frames, everServed } = useActionFrames(actions);
  // null: automatic (expanded when there are cards, unless the user collapsed it before).
  const [userOpen, setUserOpen] = useState<boolean | null>(null);
  const [dismissed, setDismissed] = useState<Set<string>>(new Set());
  // The session the user picked in a card's selector, per tool. Without a pick the newest working one shows.
  const [picks, setPicks] = useState<Partial<Record<ActionTarget, string>>>({});

  // AUTO-FOLLOW: as soon as a view (a page of a tool, or another tool) gets its FIRST image, the panel goes
  // to it: that session becomes the one its card shows (the cards cross-fade) and the card scrolls into
  // view. The user's own click on a page tab sets the same pick, so it holds until a NEW view starts.
  const imaged = useRef<Set<string>>(new Set());
  useEffect(() => {
    const fresh: Action[] = [];
    for (const a of actions) {
      if ((frames[a.id]?.length ?? 0) === 0) imaged.current.delete(a.id); // emptied (retry): its next image is new again
      else if (!imaged.current.has(a.id)) {
        imaged.current.add(a.id);
        if (a.mode === "agent" && a.target !== "call") fresh.push(a);
      }
    }
    const a = fresh[fresh.length - 1];
    if (a === undefined) return;
    setPicks((p) => (p[a.target] === a.id ? p : { ...p, [a.target]: a.id }));
    const t = window.setTimeout(() => revealCard(a.target), 80); // after the card has rendered
    return () => window.clearTimeout(t);
  }, [frames, actions]);

  // FOCUS ON VALIDATE: the cockpit dispatches "senna:focus-tool" when the person validates a card. Open the
  // panel, go to that tool's card and the validated action's page, and pulse the card. The agent's card may
  // not exist yet (it appears when the agent starts), so the request waits for it.
  const focusReq = useRef<FocusRequest | null>(null);
  const [focusTick, setFocusTick] = useState(0);
  // The chip takes off once the panel is open and the tool's tab is drawn (when the panel has tabs at all), flies to
  // it, and only then does the tab pulse. Polling with timers, not frames: it must also work in a hidden tab.
  const flyThenLand = async (req: FocusRequest, from: DOMRect | null) => {
    const t0 = Date.now();
    while (usePanelUi.getState().count > 0 && !document.querySelector(`.apn-card[data-agent-tool="${req.tool}"]`) && Date.now() - t0 < 700) {
      await new Promise((r) => window.setTimeout(r, 40));
    }
    await flyToTool(req.tool, from);
    req.landed = true;
    setFocusTick((n) => n + 1);
  };
  useEffect(() => {
    const onFocus = (e: Event) => {
      const d = (e as CustomEvent<{ tool?: string; actionId?: string }>).detail;
      if (!d || typeof d.tool !== "string" || !FOCUS_TOOLS.includes(d.tool)) return;
      const req: FocusRequest = { tool: d.tool as ActionTarget, actionId: typeof d.actionId === "string" ? d.actionId : "", at: Date.now(), pulsed: false, picked: false, scheduled: false, landed: false };
      focusReq.current = req;
      // Where the answer was given (the Yes button is still on screen at this very moment).
      const from = flightOrigin(req.actionId);
      void flyThenLand(req, from);
      setUserOpen(true);
      writeChoice("open");
      if (window.matchMedia(NARROW_QUERY).matches) setDrawer(true);
      setFocusTick((n) => n + 1);
    };
    window.addEventListener("senna:focus-tool", onFocus);
    // Manual test hook: sennaFocusTool("saeiv", "act_hold_1003") in the console.
    const w = window as unknown as { sennaFocusTool?: (tool: string, actionId?: string) => void };
    w.sennaFocusTool = (tool, actionId = "") =>
      window.dispatchEvent(new CustomEvent("senna:focus-tool", { detail: { tool, actionId } }));
    return () => {
      window.removeEventListener("senna:focus-tool", onFocus);
      delete w.sennaFocusTool;
    };
  }, []);

  // When each agent was first seen starting, to give up on a first frame that never comes (replay).
  const since = useRef<Record<string, number>>({});
  const [, tick] = useState(0);
  const now = Date.now();
  for (const a of actions) {
    if ((a.status === "approved" || a.status === "running") && since.current[a.id] === undefined) since.current[a.id] = now;
    if (a.status === "proposed") delete since.current[a.id];
  }
  const empty = actions.some(
    (a) => (a.status === "approved" || a.status === "running" || a.status === "awaiting_confirmation") && !frames[a.id]?.length,
  );
  useEffect(() => {
    if (!empty) return;
    const t = setInterval(() => tick((n) => n + 1), 3000);
    return () => clearInterval(t);
  }, [empty]);

  // A queued agent only gets a card once a real agent is working (a placeholder one means replay).
  const realRunning = actions.some(
    (a) => (a.status === "running" || a.status === "awaiting_confirmation") && a.live_url !== null && !isPlaceholder(a),
  );

  // Cards in the order the agents started.
  const order = useRef<string[]>([]);
  const built: DockItem[] = actions.flatMap((a) => {
    const phase = phaseOf(a);
    const f = frames[a.id] ?? [];
    if (phase === null || a.mode !== "agent" || a.target === "call") return [];
    if (phase === "waiting" && f.length === 0 && !everServed && !realRunning) return [];
    if (f.length === 0) {
      // An agent that is queued or just starting gets a card at once. No card for a placeholder agent
      // (replay), nor when no frame came for a long time and the back never served one.
      if (phase !== "waiting" && (isPlaceholder(a) || (!everServed && now - (since.current[a.id] ?? now) > FIRST_FRAME_WAIT_MS))) return [];
      if (phase === "done" || phase === "failed" || phase === "stopped") return [];
    }
    return [
      {
        id: a.id,
        target: a.target,
        title: a.title,
        phase,
        verified: a.verified,
        frames: f,
        stepCount: a.steps.length,
        lastStep: a.steps[a.steps.length - 1] ?? null,
        liveUrl: a.live_url,
      },
    ];
  });
  for (const it of built) if (!order.current.includes(it.id)) order.current.push(it.id);
  const items = built
    .filter((it) => !dismissed.has(it.id))
    .sort((x, y) => order.current.indexOf(x.id) - order.current.indexOf(y.id));

  // A card that starts working again (retry) comes back.
  const liveKey = built.filter((i) => i.phase === "running" || i.phase === "awaiting").map((i) => i.id).join(",");
  useEffect(() => {
    setDismissed((d) => {
      const back = liveKey.split(",").filter((id) => id && d.has(id));
      if (back.length === 0) return d;
      const next = new Set(d);
      back.forEach((id) => next.delete(id));
      return next;
    });
  }, [liveKey]);

  // Reset (demo restart): the panel empties and closes, and the user's choice is forgotten.
  // (Only when the actions disappear: an empty state at page load is not a reset.)
  const prevActions = useRef(0);
  useEffect(() => {
    if (prevActions.current > 0 && actions.length === 0) {
      order.current = [];
      setDismissed(new Set());
      setPicks({});
      setUserOpen(null);
      writeChoice(null);
    }
    prevActions.current = actions.length;
  }, [actions.length]);

  // One card per tool. The section is expanded by itself with the first card, unless the user collapsed it.
  const groups = groupByTarget(items, picks).sort((x, y) => rankOf(x.target) - rankOf(y.target));
  const open = userOpen ?? readChoice() !== "closed";
  const shown = open && groups.length > 0;
  const host = usePanelUi((s) => s.host);

  // The tabs sit in a FIXED order. The tab that becomes active (its agent is queued, working or waits for a Yes)
  // only gets the soft highlight: nothing moves.
  const activeKey = groups.filter((g) => g.sessions.some((s) => isActivePhase(s.phase))).map((g) => g.target).sort().join(",");
  const wasActive = useRef<Set<string>>(new Set());
  useEffect(() => {
    const now = new Set(activeKey === "" ? [] : activeKey.split(","));
    const fresh = [...now].filter((t) => !wasActive.current.has(t));
    wasActive.current = now;
    if (fresh.length === 0 || !host) return;
    const timer = window.setTimeout(() => {
      for (const t of fresh) {
        const el = host.querySelector<HTMLElement>(`.apn-card[data-agent-tool="${t}"]`);
        if (el) pulseCard(el);
      }
    }, 60);
    return () => window.clearTimeout(timer);
  }, [activeKey, host]);

  // AUTO-SCROLL to the Agent tabs when a validation phase starts: the cards begin to exist, or an approval is asked.
  // (agentScroll.ts: it never fights a manual scroll and never runs when the column is a drawer.)
  useEffect(() => {
    if (!host) return;
    return watchManualScroll(host);
  }, [host]);
  const awaitingKey = actions.filter((a) => a.status === "awaiting_confirmation").map((a) => a.id).sort().join(",");
  const phaseSeen = useRef({ cards: false, awaiting: new Set<string>() });
  useEffect(() => {
    const seen = phaseSeen.current;
    const nowAwaiting = new Set(awaitingKey === "" ? [] : awaitingKey.split(","));
    const hasCards = groups.length > 0;
    const cardsStarted = hasCards && !seen.cards;
    const newApproval = [...nowAwaiting].some((id) => !seen.awaiting.has(id));
    seen.cards = hasCards;
    seen.awaiting = nowAwaiting;
    if (!host || !shown || (!cardsStarted && !newApproval)) return;
    const timer = window.setTimeout(() => autoScrollToAgentTabs(host), 140); // after the cards have rendered
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [shown, groups.length, awaitingKey, host]);
  useEffect(() => {
    usePanelUi.setState({
      open: shown,
      count: groups.length,
      toggle: () => {
        setUserOpen(!open);
        writeChoice(!open ? "open" : "closed");
      },
    });
  });
  useEffect(() => () => usePanelUi.setState({ open: false, count: 0, toggle: null }), []);

  // Apply a pending focus request as soon as what it points at exists.
  useEffect(() => {
    const req = focusReq.current;
    if (req === null) return;
    if (Date.now() - req.at > FOCUS_WAIT_MS) {
      focusReq.current = null;
      return;
    }
    const group = groups.find((g) => g.target === req.tool);
    if (group === undefined || !open) return;
    if (!req.picked && group.sessions.some((x) => x.id === req.actionId)) {
      req.picked = true;
      setPicks((p) => (p[req.tool] === req.actionId ? p : { ...p, [req.tool]: req.actionId }));
    }
    if (!req.landed) return; // the chip is still flying: the effect runs again when it lands
    if (!req.pulsed && !req.scheduled) {
      req.scheduled = true; // once: this effect runs on every render
      requestAnimationFrame(() => {
        req.scheduled = false;
        const el = revealCard(req.tool);
        if (el === null) return setFocusTick((n) => n + 1); // card not drawn yet: look again
        req.pulsed = true;
        pulseCard(el);
        setFocusTick((n) => n + 1);
      });
      return;
    }
    if (req.pulsed && (req.picked || req.actionId === "")) focusReq.current = null;
  }, [groups, open, focusTick]);

  const byId = (id: string) => actions.find((a) => a.id === id);
  const panel = (
    <AgentPanel
      groups={groups}
      open={open}
      mode="column"
      onToggle={() => {
        setUserOpen(!open);
        writeChoice(!open ? "open" : "closed");
      }}
      onDismiss={(ids) => setDismissed((d) => new Set([...d, ...ids]))}
      onSelect={(target, id) => setPicks((p) => ({ ...p, [target]: id }))}
      onOpenLive={(id) => {
        const a = byId(id);
        if (a) watchAgent(a)?.();
      }}
    />
  );
  return host ? createPortal(panel, host) : null;
}

/**
 * In the title bar. Wide screens: "Agent tabs · N" expands or collapses the Agent tabs section (nothing
 * while there is no card). Narrow screens: "Environment" opens the drawer that holds the whole column.
 */
export function AgentTabsToggle() {
  const count = usePanelUi((s) => s.count);
  const open = usePanelUi((s) => s.open);
  const toggle = usePanelUi((s) => s.toggle);
  const drawer = usePanelUi((s) => s.drawer);
  const narrow = useNarrow();
  if (narrow) {
    return (
      <button type="button" className="tabstoggle" aria-pressed={drawer} aria-expanded={drawer} onClick={() => setDrawer(!drawer)} title={drawer ? "Close the environment panel" : "Open the environment panel"}>
        Environment
        {count > 0 && <span className="tabstoggle-n">{count}</span>}
      </button>
    );
  }
  if (count === 0 || toggle === null) return null;
  return (
    <button type="button" className="tabstoggle" aria-pressed={open} onClick={toggle} title={open ? "Collapse the agent tabs" : "Show the agent tabs"}>
      Agent tabs <span className="tabstoggle-n">{count}</span>
    </button>
  );
}
