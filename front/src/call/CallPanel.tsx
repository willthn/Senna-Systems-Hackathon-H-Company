import { Fragment, useEffect, useMemo, useState, type ReactNode } from "react";
import type { Call, Turn } from "@contrat/types";
import { useCockpit } from "../bus";
import {
  Bubble,
  CallCard,
  Feed,
  Icon,
  StatusDot,
  type CallField,
} from "../ui";
import { answer, hangup, installKeys, sync, toggleMute, useCallUi } from "./engine";
import {
  callSectionLabel,
  callTimes,
  callTitle,
  formatDuration,
  isDeclined,
  layoutCalls,
  lineOf,
  spokenTurns,
  tsSeconds,
  type CallTimes,
} from "./model";
import "./call.css";

// ------------------------------------------------------------- elapsed time

/** Seconds since the call went active, on the simulated SAEIV clock, ticking between events. */
function useElapsed(call: Call | null, times: CallTimes | undefined, clock: string | null): number {
  const [clockSeenAt, setClockSeenAt] = useState(() => Date.now());
  const [, setTick] = useState(0);
  const [firstSeen] = useState(() => new Map<string, number>());

  useEffect(() => setClockSeenAt(Date.now()), [clock]);

  const running = call?.status === "active";
  useEffect(() => {
    if (!running) return;
    const id = setInterval(() => setTick((t) => t + 1), 1000);
    return () => clearInterval(id);
  }, [running]);

  if (!call || call.status === "ringing") return 0;
  if (times?.activeTs) {
    const start = tsSeconds(times.activeTs);
    if (call.status === "ended") return times.endedTs ? tsSeconds(times.endedTs) - start : 0;
    const base = clock ? tsSeconds(clock) - start : 0;
    return base + (Date.now() - clockSeenAt) / 1000;
  }
  // Reloaded mid-call (state.full only): count from when we first saw it.
  if (!firstSeen.has(call.id)) firstSeen.set(call.id, Date.now());
  return (Date.now() - (firstSeen.get(call.id) ?? Date.now())) / 1000;
}

// ------------------------------------------------------------------ fields

function cardFields(call: Call): CallField[] {
  // Line 1: who. Line 2: the line and its terminus ("T2 Valmy") on the left, the service on the
  // right. Position and vehicle are left out: the incident title and the thread carry them.
  const line = lineOf(call.vehicle);
  const fields: CallField[] = [{ label: call.role === "supervisor" ? "Supervisor" : "Driver", value: call.caller }];
  if (line) {
    fields.push({ label: "Line", value: `${line.line} ${(line.destination ?? "").replace(/^Emirates\s+/, "")}`.trim() });
  }
  fields.push({ label: "Service", value: call.service });
  return fields;
}

// ----------------------------------------------------------- ringing card

function RingingCard({ call }: { call: Call }) {
  // Same phone icon as everywhere (grey while it rings), and one green "Answer" where the
  // hang-up button sits during the call.
  const fields = cardFields(call);
  return (
    <div className="callcard callcard-ringing">
      <div className="callcard-head">
        <span className="callcard-icon callcard-icon-idle" aria-hidden="true">
          <Icon name="phoneSolid" size={16} />
        </span>
        <div className="callcard-titles">
          <div className="callcard-label">Incoming</div>
          <div className="callcard-title">{callTitle(call)}</div>
        </div>
        <div className="callcard-actions">
          <button type="button" className="call-answer-pill" onClick={() => answer(call.id)}>
            Answer
          </button>
        </div>
      </div>
      <div className="callcard-fields">
        {fields.map((f, i) => (
          <div key={i} className="field field-dark">
            {f.label && <div className="field-label">{f.label}</div>}
            <div className="field-value">{f.value}</div>
          </div>
        ))}
      </div>
    </div>
  );
}

// ------------------------------------------------------------- radio strip

type StripKind = "receiving" | "yourturn" | "transmitting" | "senna" | "calling";

const STRIP_LABEL: Record<StripKind, string> = {
  receiving: "Receiving",
  yourturn: "Your turn",
  transmitting: "Transmitting",
  senna: "Transmitting",
  calling: "Calling",
};

function Kbd({ children }: { children: ReactNode }) {
  return <span className="call-kbd">{children}</span>;
}

function RadioStrip({ kind, hint, muted }: { kind: StripKind; hint: string; muted: boolean }) {
  const tone =
    kind === "receiving" ? "info" : kind === "yourturn" ? "warn" : kind === "calling" ? "idle" : "danger";
  return (
    <div className={`call-strip call-strip-${kind}`}>
      <StatusDot tone={tone} pulse={kind !== "yourturn"} />
      <span className="call-strip-state">{STRIP_LABEL[kind]}</span>
      <span className="call-strip-hint">{hint}</span>
      {muted && (
        <button type="button" className="call-muted-tag btn-reset" onClick={toggleMute}>
          Muted
        </button>
      )}
      <span className="call-strip-keys" aria-hidden="true">
        {kind === "yourturn" || kind === "transmitting" ? <Kbd>Space</Kbd> : null}
        <Kbd>←</Kbd>
        <Kbd>→</Kbd>
        <Kbd>Esc</Kbd>
      </span>
    </div>
  );
}

const SPEAKER_NAME: Record<Turn["speaker"], string> = {
  driver: "Driver",
  supervisor: "Supervisor",
  controller: "Control",
  senna: "Senna",
};

// --------------------------------------------------------------- the panel

export function CallPanel() {
  const state = useCockpit((s) => s.state);
  const currentTurn = useCockpit((s) => s.currentTurn);
  const partials = useCockpit((s) => s.partialTranscripts);
  const events = useCockpit((s) => s.events);
  const clock = useCockpit((s) => s.clock);
  const ui = useCallUi();

  useEffect(() => installKeys(), []);
  useEffect(() => sync(state.calls, currentTurn), [state.calls, currentTurn]);

  const times = useMemo(() => callTimes(events), [events]);
  const { focus, ringing } = layoutCalls(state.calls);
  const elapsed = useElapsed(focus, focus ? times[focus.id] : undefined, clock);

  // ------------------------------------------------------ strip for focus
  let strip: { kind: StripKind; hint: string } | null = null;
  if (focus?.status === "ringing" && focus.direction === "outbound") {
    strip = { kind: "calling", hint: `Senna is calling ${focus.caller}…` };
  } else if (focus?.status === "active") {
    const idx = currentTurn[focus.id] ?? 0;
    const turn = focus.turns.find((t) => t.index === idx);
    if (turn?.speaker === "controller") {
      const talking =
        (ui.transmitting?.callId === focus.id && ui.transmitting.index === idx) ||
        partials[focus.id]?.index === idx;
      strip = talking
        ? { kind: "transmitting", hint: "Release to send" }
        : { kind: "yourturn", hint: "Hold Space to talk" };
    } else if (turn?.speaker === "senna") {
      strip = { kind: "senna", hint: "Senna is speaking for Control" };
    } else if (turn) {
      strip = { kind: "receiving", hint: `${SPEAKER_NAME[turn.speaker]} speaking` };
    }
  }

  // -------------------------------------------------------------- feed
  // A declined call was never heard: nothing of its script belongs in the transcript.
  const declined = (c: Call) => isDeclined(c, times[c.id]);
  const feedCalls = state.calls.filter((c) => c.status !== "ringing" && !declined(c));
  const multi = feedCalls.length > 1;
  const focusDeclined = focus !== null && declined(focus);

  // Nothing on the radio yet: just a grey phone and one line, no card, no transcript.
  if (focus === null && ringing.length === 0 && feedCalls.length === 0) {
    return (
      <div className="call-col call-col-empty">
        <div className="call-empty">
          <span className="call-empty-icon">
            <Icon name="phoneSolid" size={15} />
          </span>
          <div className="call-empty-text">No call in progress</div>
        </div>
      </div>
    );
  }

  return (
    <div className="call-col">
      {ringing.map((call) => (
        <CallCard
          key={call.id}
          status="ringing"
          direction="inbound"
          title={callTitle(call)}
          compact
          detail={`${call.caller} · ${call.stop}`}
          onAnswer={() => answer(call.id)}
          onHangup={() => hangup(call.id)}
        />
      ))}

      {focus === null ? (
        <div className="call-idle">
          <span className="ccb ccb-off">
            <Icon name="radio" size={20} />
          </span>
          <div>
            <div className="call-idle-title">Radio standing by</div>
            <div className="call-idle-sub">Incoming driver calls ring here</div>
          </div>
        </div>
      ) : focus.status === "ringing" && focus.direction === "inbound" ? (
        <RingingCard call={focus} />
      ) : (
        <CallCard
          status={focus.status}
          direction={focus.direction}
          title={callTitle(focus)}
          elapsed={formatDuration(elapsed)}
          fields={cardFields(focus)}
          declined={focusDeclined}
          onHangup={() => hangup(focus.id)}
        />
      )}

      {strip && <RadioStrip kind={strip.kind} hint={strip.hint} muted={ui.muted} />}

      <Feed title="Transcript">
        {feedCalls.length === 0 && (
          <div className="call-feed-empty">
            {focusDeclined
              ? `Call from ${callTitle(focus).toLowerCase()} declined, nothing was heard.`
              : "The call transcript will appear here."}
          </div>
        )}
        {feedCalls.map((call) => (
          <Fragment key={call.id}>
            {multi && (
              <div className="call-feed-head">
                <span className="call-feed-head-title">{callSectionLabel(call)}</span>
                <span className="call-feed-head-ts">{times[call.id]?.activeTs ?? ""}</span>
              </div>
            )}
            <CallTurns
              call={call}
              currentTurn={currentTurn[call.id]}
              times={times[call.id]}
              partial={partials[call.id]}
            />
          </Fragment>
        ))}
      </Feed>
    </div>
  );
}

// ----------------------------------------------------------- turn bubbles

function CallTurns({
  call,
  currentTurn,
  times,
  partial,
}: {
  call: Call;
  currentTurn: number | null | undefined;
  times: CallTimes | undefined;
  partial: { index: number; text: string } | undefined;
}) {
  const ui = useCallUi();
  const { done, current } = spokenTurns(call, currentTurn, times);
  const shown = current ? [...done, current] : done;
  let lastSpeaker: string | null = null;

  return (
    <>
      {shown.map((turn) => {
        const showLabel = turn.speaker !== lastSpeaker;
        lastSpeaker = turn.speaker;
        const isCurrent = turn === current;

        if (turn.speaker === "controller") {
          const finalText =
            turn.transcript ?? ui.localFinals[`${call.id}:${turn.index}`] ?? null;
          if (!isCurrent) {
            return (
              <Bubble key={turn.index} speaker="controller" showLabel={showLabel}>
                {finalText ?? turn.text}
              </Bubble>
            );
          }
          const mine = ui.transmitting?.callId === call.id && ui.transmitting.index === turn.index;
          // Without Gladia text yet, the scripted line stands in while Space is held.
          const liveText =
            mine && ui.liveText
              ? ui.liveText
              : partial?.index === turn.index
                ? partial.text
                : mine
                  ? turn.text
                  : "";
          if (finalText) {
            return (
              <Bubble key={turn.index} speaker="controller" showLabel={showLabel}>
                {finalText}
              </Bubble>
            );
          }
          if (mine || liveText) {
            return (
              <Bubble key={turn.index} speaker="controller" showLabel={showLabel} live>
                {liveText}
              </Bubble>
            );
          }
          return (
            <div key={turn.index} className="call-suggest-row">
              <div className="call-suggest">
                <div className="call-suggest-bubble">{turn.text}</div>
                <div className="call-suggest-tag">Suggested · hold Space</div>
              </div>
            </div>
          );
        }

        return (
          <Bubble key={turn.index} speaker={turn.speaker} showLabel={showLabel}>
            {turn.text}
          </Bubble>
        );
      })}
    </>
  );
}
