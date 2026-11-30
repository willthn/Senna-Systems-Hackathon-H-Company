// The centre of the cockpit. Everything a first-time juror must follow happens here, step by step:
//   1. the context approval: a compact bar above the chat box; Confirm flies it into the Context slot, then the
//      plan (a message of the thread) flies into the Procedure slot (both in the right-hand Environment column);
//   2. the orchestration view: one block per agent (reasoning typed live, steps, status); the validation of
//      that tool's final click is asked in the same black bar as the context approval, above the chat box, one
//      question at a time (Enter = Yes, Esc = No);
//   3. the red STOP alert for the dangerous order, the 'Close incident' button and the recap.
// The thread reads like a chat that only grows downwards: each action is a small box of fixed height (tool, short
// title, one status chip) that never opens or closes by itself (a click shows its details); Senna adds one short
// sentence before the boxes and one when all are done. The box the black bar is asking about gets a selected state.
// Presentation only: every decision goes out through sendCommand (see actionCommands.ts).
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import type { Action, Call, Event as SennaEvent, Procedure, Ts } from "@contrat/types";
import { BACK_URL, sendCommand, useCockpit } from "../bus";
import { Icon, IncidentClosureCard, RecapCard, StartDemoCard } from "../ui";
import { actionTimings, isActive } from "../actions/labels";
import { playCue, silenceSiren } from "../call/alarms";
import { callTimes, isDeclined } from "../call/model";
import { heardInCall, incidentCall, procedureSteps } from "../thread/derive";
import { useAskSenna } from "../thread/useAskSenna";
import { AgentBlock } from "./AgentBlock";
import { announceFocusTool } from "./useChainState";
import { actionCommands, isBusy, useSentActions } from "./actionCommands";
import { ChatBox } from "./ChatBox";
import { InfoBar, InfoSlot } from "./InfoBar";
import { CONFIRM_WAIT_S, autoConfirmS } from "./ConfirmCard";
import { demoAvailable, startDemo, useDemo } from "./demo";
import { Flyer, reducedMotion, useSlotHold } from "./Flyer";
import { usePassWait } from "./flow";
import { PassBannerLive } from "./PassBannerLive";
import { PlanCard, type PlanStep } from "./PlanCard";
import { SennaLine } from "./DidMessage";
import { StopAlertView } from "./StopAlert";
import { SuggestCard, SuggestPopup } from "./SuggestPopup";
import { ValidationBar } from "./ValidationBar";
import { resetTypewriter, revealed } from "./typewriter";
import { useCountdowns } from "./useCountdowns";
import { usePassStatus } from "./usePassStatus";
import "./center.css";
import "./orchestra.css";

const STICK_THRESHOLD_PX = 32;
/** How long the plan stays large in the centre before it flies into the Environment column. */
const PLAN_SHOW_MS = 2000;
/** How long the green "tram stopped" state stays before it gives way to the cancel order. */
const ALERT_OK_MS = 9000;

const ROLE_LABEL: Record<string, string> = { supervisor: "Field supervisor", driver: "Driver" };
/** One short line for an outbound call, when its action carries no reason of its own. */
const callWhy = (c: Call): string =>
  c.role === "supervisor" ? `Briefing the supervisor to go on site to tram ${c.vehicle}.` : c.role === "driver" ? `Giving tram ${c.vehicle}'s driver the order.` : `On the line with ${c.caller}.`;

const CHECK_STATE = { done: "done", current: "doing", failed: "alert", pending: "todo" } as const;

/** True when the key press happened while typing in a field or on a control that answers Enter itself. */
function typingTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  return target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName);
}
const onControl = (target: EventTarget | null) => target instanceof HTMLElement && ["BUTTON", "A", "SUMMARY"].includes(target.tagName);

/** When each action last started (first status after its last proposal): start order and time of the blocks. */
function startsOf(events: SennaEvent[]): Map<string, { at: number; ts: Ts }> {
  const out = new Map<string, { at: number; ts: Ts }>();
  events.forEach((e, at) => {
    if (e.type === "action.proposed") out.delete(e.data.id); // a relaunch starts over
    else if (e.type === "action.updated" && e.data.status !== "proposed" && !out.has(e.data.action_id)) out.set(e.data.action_id, { at, ts: e.ts });
  });
  return out;
}

/** ts of the latest event matching `pick`, else "" (e.g. after a state.full reload). */
function lastTs(events: SennaEvent[], pick: (e: SennaEvent) => boolean): Ts {
  for (let i = events.length - 1; i >= 0; i -= 1) if (pick(events[i])) return events[i].ts;
  return "";
}
const firstTs = (events: SennaEvent[], pick: (e: SennaEvent) => boolean): Ts => events.find(pick)?.ts ?? "";

interface ThreadItem {
  key: string;
  ts: Ts;
  node: ReactNode;
}

const EASE_OUT = "cubic-bezier(.2, .7, .2, 1)";
const ENTER_MS = 200;

/**
 * Wrapper of one thread item. A new item fades and slides in softly (WAAPI rather than a CSS class, so a re-render or
 * a DOM move never replays it). Nothing else moves: items never change height by themselves. No motion with reduced motion.
 */
function ThreadRow({ enter, children }: { enter: boolean; children: ReactNode }) {
  const outer = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = outer.current;
    if (!enter || !el || reducedMotion()) return;
    const a = el.animate([{ opacity: 0, transform: "translateY(6px)" }, { opacity: 1, transform: "none" }], { duration: ENTER_MS, easing: EASE_OUT });
    return () => a.cancel();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  return (
    <div ref={outer} className="thread-row">
      {children}
    </div>
  );
}

function Note({ children, tone, action }: { children: ReactNode; tone?: "ok" | "bad"; action?: { label: string; onClick: () => void } }) {
  return (
    <div className={`note${tone ? ` note-${tone}` : ""}`}>
      <span className="note-mark" aria-hidden="true">
        {tone === "ok" && <Icon name="check" size={11} />}
        {tone === "bad" && <Icon name="x" size={11} />}
      </span>
      <span className="note-text">{children}</span>
      {action && (
        <button type="button" className="note-link" onClick={action.onClick}>
          {action.label}
        </button>
      )}
    </div>
  );
}

type Stage =
  | { name: "none" }
  | { name: "context"; rect: DOMRect; procedure: Procedure }
  | { name: "plan" }
  | { name: "planfly"; rect: DOMRect };

export function LiveChat() {
  const state = useCockpit((s) => s.state);
  const events = useCockpit((s) => s.events);
  const currentTurn = useCockpit((s) => s.currentTurn);
  const partials = useCockpit((s) => s.partialTranscripts);
  const confirmations = useCockpit((s) => s.confirmations);
  const sentAt = useSentActions((s) => s.sentAt);

  const { incident, procedure, block, calls, actions, recap } = state;
  const procedureId = procedure?.procedure_id ?? null;

  // Local echo of what was just sent, until the back's event comes back.
  const [procedureSent, setProcedureSent] = useState<{ kind: "confirm" | "change"; title?: string } | null>(null);
  const [closing, setClosing] = useState(false);
  // Every procedure.proposed (also the answer to a refusal) starts the choice again.
  const proposals = events.reduce((n, e) => n + (e.type === "procedure.proposed" ? 1 : 0), 0);
  useEffect(() => {
    setProcedureSent(null);
  }, [procedureId, proposals]);

  const readClock = useCallback(() => useCockpit.getState().clock ?? "", []);
  const { exchanges, ask } = useAskSenna(readClock, procedure);

  const call = incidentCall(calls, incident);
  const heard = useMemo(
    () => heardInCall(call, call ? currentTurn[call.id] : null, call ? partials[call.id] : undefined),
    [call, currentTurn, partials],
  );

  // ----------------------------------------------- information: Senna is calling (an outbound call)
  // Not a question: an information bar above the approvals while Senna's own call rings or is on. It keeps its last
  // content while it slides out. The person can dismiss it (per call).
  const [infoDismissed, setInfoDismissed] = useState<Set<string>>(new Set());
  const outbound = [...calls].reverse().find((c) => c.direction === "outbound" && c.status !== "ended") ?? null;
  const lastOutbound = useRef<{ call: Call; reason: string | null } | null>(null);
  if (outbound) {
    const act = actions.find((a) => a.target === "call" && a.title.toLowerCase().includes(outbound.caller.toLowerCase()));
    const reason = act?.reason && act.reason.length <= 100 ? act.reason : null;
    if (lastOutbound.current?.call !== outbound || lastOutbound.current.reason !== reason) lastOutbound.current = { call: outbound, reason };
  }
  const infoShow = outbound !== null && !infoDismissed.has(outbound.id);
  const infoBar = lastOutbound.current ? (
    <InfoBar
      label="Senna is calling"
      title={`${lastOutbound.current.call.caller} · ${ROLE_LABEL[lastOutbound.current.call.role] ?? lastOutbound.current.call.role}`}
      text={lastOutbound.current.reason ?? callWhy(lastOutbound.current.call)}
      icon={<Icon name="phone" size={14} />}
      onDismiss={() => setInfoDismissed((s) => new Set(s).add(lastOutbound.current?.call.id ?? ""))}
    />
  ) : null;

  // ----------------------------------------------------------- accept: the two flights
  const [stage, setStage] = useState<Stage>({ name: "none" });
  const cardRef = useRef<HTMLDivElement>(null);
  const planRef = useRef<HTMLDivElement>(null);
  useSlotHold(stage.name === "context" ? ["context", "procedure"] : stage.name === "plan" || stage.name === "planfly" ? ["procedure"] : []);
  useEffect(() => {
    if (stage.name !== "plan") return;
    const t = setTimeout(() => {
      const rect = planRef.current?.getBoundingClientRect();
      setStage(rect ? { name: "planfly", rect } : { name: "none" });
    }, PLAN_SHOW_MS);
    return () => clearTimeout(t);
  }, [stage.name]);
  const planSteps: PlanStep[] = procedure
    ? procedureSteps({ procedure, actions, block, heard }).map((s) => ({
        label: s.label,
        state: CHECK_STATE[s.state as keyof typeof CHECK_STATE] ?? "todo",
      }))
    : [];

  // ------------------------------------------------------------------- validations
  const awaiting = actions.filter((a) => a.status === "awaiting_confirmation");
  // The dangerous order has its own countdown (Block.auto_stop_s), started by block.alert.
  const alertActive = block?.status === "active";
  const autoStopS = block?.auto_stop_s ?? 0;
  const blockKey = `block:${block?.block_id ?? ""}`;
  const secondsLeft = useCountdowns([
    ...awaiting.map((a) => ({
      id: a.id,
      total: CONFIRM_WAIT_S,
      ts: lastTs(events, (e) => e.type === "action.confirmation_requested" && e.data.action_id === a.id),
    })),
    ...(block && alertActive && autoStopS > 0 ? [{ id: blockKey, total: autoStopS, ts: lastTs(events, (e) => e.type === "block.alert") }] : []),
  ]);

  // The red alert: shown while the order is active; once the tram is stopped it turns green for a few seconds.
  const [stopping, setStopping] = useState<string | null>(null);
  const [alertDismissed, setAlertDismissed] = useState<string | null>(null);
  const [alertSeen, setAlertSeen] = useState<string | null>(null);
  useEffect(() => {
    if (block?.status === "active") setAlertSeen(block.block_id);
  }, [block?.block_id, block?.status]);
  const showAlert = block !== null && alertDismissed !== block.block_id && (alertActive || alertSeen === block.block_id);
  useEffect(() => {
    if (!block || block.status !== "cleared" || alertSeen !== block.block_id) return;
    const t = setTimeout(() => setAlertDismissed(block.block_id), ALERT_OK_MS);
    return () => clearTimeout(t);
  }, [block?.block_id, block?.status, alertSeen]);
  // The cancel order's validation must never hide behind the alert.
  useEffect(() => {
    if (block?.status === "cleared" && awaiting.length > 0) setAlertDismissed(block.block_id);
  }, [block?.block_id, block?.status, awaiting.length]);

  // The question the bar above the chat box asks: the oldest validation the regulator has to answer (the ones
  // Senna validates by itself, auto_confirm_s, are not questions). One at a time; the next slides in after it.
  const asks = awaiting.filter((a) => autoConfirmS(confirmations[a.id]) === null);
  const asked = asks[0] ?? null;
  // Enter accepts and Esc refuses the final click wherever the focus is: it always answers the question on screen.
  // Capture phase, so Esc runs before the call engine's Escape (mute).
  const awaitingOne = asked;
  // Yes: the tool's tab is announced first, while the Yes button is still on screen (a chip flies from it to the tab).
  const yes = (a: Action) => {
    playCue("yes");
    announceFocusTool(a);
    actionCommands.confirmClick(a, true);
  };
  const no = (a: Action) => {
    playCue("no");
    actionCommands.confirmClick(a, false);
  };
  const awaitingBusy = awaitingOne !== null && isBusy(awaitingOne, sentAt);
  useEffect(() => {
    if (awaitingOne === null || awaitingBusy) return;
    const onKey = (e: KeyboardEvent) => {
      if (alertActive || e.defaultPrevented || e.metaKey || e.ctrlKey || e.altKey || typingTarget(e.target)) return;
      // The agent player is open: Esc closes it, it must not refuse the final click.
      if (document.querySelector("[data-agent-player]")) return;
      if (e.key === "Escape") {
        e.preventDefault();
        no(awaitingOne);
      } else if (e.key === "Enter" && !e.repeat && !onControl(e.target)) {
        e.preventDefault();
        yes(awaitingOne);
      }
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [awaitingOne?.id, awaitingBusy, alertActive]);

  // ------------------------------------------------------------ where the demo stands
  const confirmed = procedure?.status === "confirmed";
  // Actions settled: nothing proposed, nothing running. Then the tram 1015 pass is the next thing to happen.
  const settled = confirmed && actions.length > 0 && !actions.some((a) => a.status === "proposed" || isActive(a));
  const otherCall = calls.some((c) => c.direction === "inbound" && c.id !== call?.id && c.status !== "ended");
  // The back says where the automatic 1015 request is (see usePassStatus); without that route the
  // cockpit falls back on its own timers (flow.ts).
  const pass = usePassStatus(confirmed && recap === null);
  const phase = pass.status?.pass ?? null;
  const viaBack = phase !== null && !pass.unsupported;
  const timerWait = usePassWait(settled && recap === null && !viaBack, block !== null, otherCall);
  const afterFire = usePassWait(settled && recap === null && phase === "fired", block !== null, otherCall);
  const passPending = viaBack
    ? phase === "waiting_actions" || phase === "waiting_call" || phase === "countdown" || phase === "cancelled" || (phase === "fired" && afterFire)
    : timerWait;
  const demo = useDemo();
  const times = useMemo(() => callTimes(events), [events]);

  // ---------------------------------------------------------------- the agents' blocks
  if (actions.length === 0) resetTypewriter();
  for (const a of actions) revealed(a); // first sight of an action: what it already carries is not typed again
  const starts = useMemo(() => startsOf(events), [events]);
  const started = actions
    .map((a, i) => ({ a, i }))
    .filter(({ a }) => a.status !== "proposed")
    .sort((x, y) => (starts.get(x.a.id)?.at ?? Infinity) - (starts.get(y.a.id)?.at ?? Infinity) || x.i - y.i)
    .map(({ a }) => a);
  const waiting = actions.filter((a) => a.status === "proposed").length;
  // Details open ONLY when the person clicks a box: nothing opens or closes by itself.
  const [userOpen, setUserOpen] = useState<Record<string, boolean>>({});
  const isOpen = (a: Action) => userOpen[a.id] === true;

  // ------------------------------------------------------------------------ thread
  const items: ThreadItem[] = [];
  if (procedure && procedureSent?.kind === "change") {
    items.push({
      key: "proc-change",
      ts: readClock(),
      node: <Note>{procedureSent.title ? `Switching to “${procedureSent.title}”…` : `You refused “${procedure.title}”. Senna looks for another procedure…`}</Note>,
    });
  }
  if (procedure && (confirmed || procedureSent?.kind === "confirm")) {
    items.push({
      key: "proc",
      ts: firstTs(events, (e) => e.type === "procedure.confirmed") || readClock(),
      node: (
        <div className="center-accept">
          <Note tone="ok">
            You accepted <b>{procedure.title}</b>. Its checklist and context are in the right column.
          </Note>
        </div>
      ),
    });
  }
  if (procedure && (stage.name === "plan" || stage.name === "planfly")) {
    // The plan, as a message of the thread, until it flies into the Environment column (its place is kept while it flies).
    items.push({
      key: "plan",
      ts: firstTs(events, (e) => e.type === "procedure.confirmed") || readClock(),
      node: (
        <div style={{ visibility: stage.name === "planfly" ? "hidden" : "visible" }}>
          <PlanCard ref={planRef} title={procedure.title} steps={planSteps} />
        </div>
      ),
    });
  }
  const timings = useMemo(() => actionTimings(events), [events]);
  // The first batch of actions (everything proposed before the dangerous order): Senna introduces it with one short
  // sentence and sums it up with one short sentence when every action is done.
  const firstActions = useMemo(() => {
    const later = new Set<string>();
    let alerted = false;
    for (const e of events) {
      if (e.type === "block.alert") alerted = true;
      else if (e.type === "action.proposed" && alerted) later.add(e.data.id);
    }
    return actions.filter((a) => !later.has(a.id));
  }, [events, actions]);
  const firstStart = firstActions.reduce<Ts>((t, a) => {
    const at = starts.get(a.id)?.ts ?? "";
    return at !== "" && (t === "" || at < t) ? at : t;
  }, "");
  if (confirmed && firstActions.length > 0 && firstStart !== "") {
    items.push({
      key: "intro",
      ts: firstStart,
      node: <SennaLine>I’m running {firstActions.length} actions for you.</SennaLine>,
    });
  }
  for (const a of started) {
    const busy = isBusy(a, sentAt);
    items.push({
      key: a.id,
      // A box stays where it started: finishing never moves it.
      ts: starts.get(a.id)?.ts ?? "",
      node: (
        <AgentBlock
          action={a}
          open={isOpen(a)}
          onToggle={() => toggleBox(a.id, !isOpen(a))}
          confirmation={confirmations[a.id]}
          secondsLeft={secondsLeft(a.id)}
          busy={busy}
          keys={awaitingOne?.id === a.id}
          confirmInline={false}
          onAccept={() => actionCommands.confirmClick(a, true)}
          onRefuse={() => actionCommands.confirmClick(a, false)}
          onRetry={() => actionCommands.approve(a)}
          onStop={() => actionCommands.stop(a)}
        />
      ),
    });
  }
  if (confirmed && firstActions.length > 0 && firstActions.every((a) => a.status === "done")) {
    const checked = firstActions.every((a) => a.verified === true);
    items.push({
      key: "did",
      ts: firstActions.reduce<Ts>((t, a) => ((timings[a.id]?.end ?? "") > t ? (timings[a.id]?.end ?? "") : t), ""),
      node: <SennaLine>{checked ? "All done, and I checked each one in the software." : "All done."}</SennaLine>,
    });
  }
  // While the order is active the red card above the chat box says it all; once the tram is stopped the green card stays here.
  if (block && block.status === "cleared") {
    items.push({
      key: "block",
      ts: firstTs(events, (e) => e.type === "block.alert"),
      node: <StopAlertView block={block} secondsLeft={null} />,
    });
  }
  for (const x of exchanges) {
    items.push({
      key: `q-${x.id}`,
      ts: x.askedAt,
      node: (
        <div className="center-qa">
          <div className="center-q">{x.question}</div>
          <div className={`center-a${x.error ? " center-a-error" : ""}`}>{x.answer ?? "Senna is thinking…"}</div>
        </div>
      ),
    });
  }
  // Chronological and stable: an item never changes place once it is in the thread (the thread only grows downwards).
  const ordered = items
    .map((h, i) => ({ h, i }))
    .sort((a, b) => (a.h.ts < b.h.ts ? -1 : a.h.ts > b.h.ts ? 1 : a.i - b.i))
    .map(({ h }) => h);

  // What is already in the thread when the cockpit opens (or reloads) shows at once; only later arrivals ease in.
  const booted = useRef(false);
  useEffect(() => {
    booted.current = true;
  }, []);

  // The closure waits for the tram 1015 cycle (the banner at the top says why): one button, nothing to fill in.
  const showClosure = !recap && incident !== null && settled && block?.status !== "active" && !passPending && !otherCall;
  const closure = incident ? (
    <IncidentClosureCard
      closed={closing}
      canClose={!(block && block.status === "active")}
      onClose={() => {
        setClosing(true);
        void sendCommand("incident.close", { incident_id: incident.incident_id });
      }}
    />
  ) : null;

  // The thread follows its end as it grows, unless the operator scrolled up to read it. Only a scroll the operator
  // causes (wheel, touch, keys, scrollbar) stops the following.
  const scrollRef = useRef<HTMLDivElement>(null);
  const historyInnerRef = useRef<HTMLDivElement>(null);
  const stick = useRef(true);
  const userAt = useRef(0);
  const pressed = useRef(false);
  useEffect(() => {
    const up = () => {
      pressed.current = false;
    };
    window.addEventListener("pointerup", up);
    return () => window.removeEventListener("pointerup", up);
  }, []);
  const follow = () => {
    const el = scrollRef.current;
    if (!el || !stick.current) return;
    const top = Math.max(0, el.scrollHeight - el.clientHeight);
    const delta = top - el.scrollTop;
    if (Math.abs(delta) <= 1) return;
    // A big step (the bar above the chat box came or went) glides; a small one just follows.
    if (Math.abs(delta) > 40 && !reducedMotion()) el.scrollTo({ top, behavior: "smooth" });
    else el.scrollTop = top;
  };
  const followRef = useRef(follow);
  followRef.current = follow;
  useEffect(follow);
  // An item easing its height (see ThreadRow) grows the thread without a render: keep following it.
  useEffect(() => {
    const inner = historyInnerRef.current;
    if (!inner) return;
    const ro = new ResizeObserver(() => followRef.current());
    ro.observe(inner);
    return () => ro.disconnect();
  }, []);
  const nearBottom = () => {
    const el = scrollRef.current;
    return !el || el.scrollTop + el.clientHeight >= el.scrollHeight - STICK_THRESHOLD_PX;
  };
  /** Scrolls the thread, only when the box is cut off, just enough to see it (and not past its own top). True if it moved. */
  const revealBox = (id: string): boolean => {
    const sc = scrollRef.current;
    const el = sc?.querySelector(`[data-action="${id}"]`);
    if (!sc || !el) return false;
    const r = el.getBoundingClientRect();
    const c = sc.getBoundingClientRect();
    let delta = 0;
    if (r.bottom > c.bottom - 8) delta = Math.min(r.bottom - c.bottom + 12, r.top - c.top - 8);
    else if (r.top < c.top + 8) delta = r.top - c.top - 12;
    if (Math.abs(delta) < 2) return false;
    stick.current = false; // our own glide: the follow must not fight it
    sc.scrollBy({ top: delta, behavior: reducedMotion() ? "auto" : "smooth" });
    window.setTimeout(() => {
      stick.current = nearBottom();
    }, 500);
    return true;
  };
  /** The person clicked a box. Opening it never moves it: the thread stops following the end for now, and only
   * scrolls (smoothly) if the details end up cut off. Closing it hands the end back to the follow. */
  const toggleBox = (id: string, opening: boolean) => {
    setUserOpen((m) => ({ ...m, [id]: opening }));
    if (opening) {
      stick.current = false;
      window.setTimeout(() => revealBox(id), 280);
    } else {
      window.setTimeout(() => {
        stick.current = nearBottom();
      }, 300);
    }
  };
  // A validation pops up in the bar: its box is the one that gets scrolled into view, only if it is off-screen.
  useEffect(() => {
    if (!asked) return;
    const t = window.setTimeout(() => revealBox(asked.id), 80);
    return () => window.clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [asked?.id]);
  const onScroll = () => {
    const el = scrollRef.current;
    if (!el) return;
    if (!pressed.current && Date.now() - userAt.current > 700) return; // not the operator: our own glide
    stick.current = el.scrollTop + el.clientHeight >= el.scrollHeight - STICK_THRESHOLD_PX;
  };
  const touch = () => {
    userAt.current = Date.now();
  };

  const last = exchanges[exchanges.length - 1];
  const askState = !last ? "empty" : last.answer === null ? "thinking" : last.error ? "error" : "answered";
  const blockTime = firstTs(events, (e) => e.type === "block.alert").slice(0, 5);

  let waitLine: string | null = null;
  if (!incident) waitLine = "No incident. Senna is watching the SAEIV.";
  else if (!procedure)
    waitLine =
      call && call.status === "ended" && isDeclined(call, times[call.id])
        ? `Call from tram ${call.vehicle} declined. Senna goes on with the SAEIV data.`
        : call?.status === "ringing"
          ? `Tram ${call.vehicle} is calling.`
          : call?.status === "active"
            ? "Senna AI agent is listening…"
            : "Senna is preparing a procedure…";
  else if (confirmed && started.length === 0 && waiting > 0) waitLine = "Senna is starting the agents…";

  return (
    <section className="chat-col center-col cc-scope">
      {incident && viaBack && (
        <div className="center-head">
          <div className="center-inner">
            <PassBannerLive pass={pass} actions={actions} />
          </div>
        </div>
      )}
      <div
        className="center-history"
        ref={scrollRef}
        onScroll={onScroll}
        onWheel={touch}
        onTouchStart={touch}
        onKeyDown={touch}
        onPointerDown={() => {
          pressed.current = true;
          touch();
        }}
      >
        <div ref={historyInnerRef} className={`center-inner center-history-inner${incident ? "" : " center-history-empty"}`}>
          {ordered.map((h) => (
            <ThreadRow key={h.key} enter={booted.current}>
              {h.node}
            </ThreadRow>
          ))}
          {waitLine && <div className="center-wait">{waitLine}</div>}
          {!incident && demoAvailable && demo.status !== "unsupported" && demo.status !== "started" && (
            <StartDemoCard
              state={demo.status === "starting" ? "starting" : demo.status === "error" ? "error" : "idle"}
              error={demo.error}
              onStart={() => void startDemo()}
            />
          )}
          {!incident && demo.status === "started" && <div className="center-wait">Starting the demo…</div>}
          {showClosure && <div className="center-closure">{closure}</div>}
          {recap && (
            <div className="center-recap-inline">
              <RecapCard
                recap={recap}
                intercepted={block ? { title: `Tram ${block.vehicle} was cleared into an occupied section`, time: blockTime } : undefined}
                reportBaseUrl={BACK_URL}
              />
            </div>
          )}
        </div>
      </div>

      {block && alertActive && showAlert && (
        <div className="stopal-zone">
          <StopAlertView
            block={block}
            secondsLeft={alertActive && autoStopS > 0 ? secondsLeft(blockKey) : null}
            stopping={stopping === block.block_id}
            onStop={() => {
              silenceSiren();
              setStopping(block.block_id);
              void sendCommand("block.stop", { block_id: block.block_id });
            }}
          />
        </div>
      )}

      <div className="center-dock">
        <div className="center-inner center-dock-inner">
          <InfoSlot show={infoShow} bar={infoBar} />
          {procedure && procedure.status === "proposed" && procedureSent === null && stage.name === "none" && (
            <SuggestPopup
              procedure={procedure}
              cardRef={cardRef}
              onAccept={() => {
                const rect = cardRef.current?.getBoundingClientRect();
                setProcedureSent({ kind: "confirm" });
                void sendCommand("procedure.confirm", { procedure_id: procedure.procedure_id });
                setStage(rect ? { name: "context", rect, procedure } : { name: "plan" });
              }}
              onRefuse={() => {
                setProcedureSent({ kind: "change" });
                void sendCommand("procedure.change", { procedure_id: procedure.procedure_id });
              }}
              onChoose={(o) => {
                // No "choose this procedure" command in the contract yet: ask for another one.
                setProcedureSent({ kind: "change", title: o.title });
                void sendCommand("procedure.change", { procedure_id: procedure.procedure_id });
              }}
            />
          )}
          {asked && (
            <ValidationBar
              action={asked}
              summary={confirmations[asked.id]?.summary}
              fields={confirmations[asked.id]?.fields ?? asked.fields}
              secondsLeft={secondsLeft(asked.id)}
              busy={isBusy(asked, sentAt)}
              keys
              position={{ n: 1, of: asks.length }}
              onAccept={() => yes(asked)}
              onRefuse={() => no(asked)}
            />
          )}
          <ChatBox onSubmit={ask} thinking={askState === "thinking"} />
        </div>
      </div>

      {stage.name === "context" && (
        <Flyer from={stage.rect} slot="context" onDone={() => setStage({ name: "plan" })}>
          <SuggestCard procedure={stage.procedure} frozen />
        </Flyer>
      )}
      {procedure && stage.name === "planfly" && (
        <Flyer from={stage.rect} slot="procedure" onDone={() => setStage({ name: "none" })}>
          <PlanCard title={procedure.title} steps={planSteps} />
        </Flyer>
      )}
    </section>
  );
}
