import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import type { Event as SennaEvent, Ts } from "@contrat/types";
import { MODE, useCockpit } from "../bus";
import { Badge, Composer, Message, ProgressPill, Spinner } from "../ui";
import { heardInCall, incidentCall, isAnswered, procedureSteps } from "./derive";
import { BlockCard, IncidentCard, LinkupCard, ProcedureCard, type QuestionView } from "./ThreadCards";
import { useAskSenna } from "./useAskSenna";
import "./thread.css";

const STICK_THRESHOLD_PX = 32;

interface Entry {
  key: string;
  ts: Ts;
  node: ReactNode;
}

/** ts of the last event matching `pick`, else `fallback` (e.g. after a state.full reload). */
function tsOf(events: SennaEvent[], pick: (e: SennaEvent) => boolean, fallback: Ts): Ts {
  for (let i = events.length - 1; i >= 0; i -= 1) {
    if (pick(events[i])) return events[i].ts;
  }
  return fallback;
}

export function ThreadPanel() {
  const state = useCockpit((s) => s.state);
  const events = useCockpit((s) => s.events);
  const clock = useCockpit((s) => s.clock);
  const currentTurn = useCockpit((s) => s.currentTurn);
  const partials = useCockpit((s) => s.partialTranscripts);
  const blockResolution = useCockpit((s) => s.blockResolution);

  const { incident, procedure, linkup, block, calls, actions } = state;

  // Manual question overrides, keyed by question index; reset when the procedure changes.
  const [overrides, setOverrides] = useState<Record<number, boolean>>({});
  const procedureId = procedure?.procedure_id ?? null;
  useEffect(() => setOverrides({}), [procedureId]);

  const readClock = useCallback(() => useCockpit.getState().clock ?? "", []);
  const { exchanges, ask } = useAskSenna(readClock, procedure);

  const call = incidentCall(calls, incident);
  const heard = useMemo(
    () => heardInCall(call, call ? currentTurn[call.id] : null, call ? partials[call.id] : undefined),
    [call, currentTurn, partials],
  );

  const questions: QuestionView[] = useMemo(() => {
    if (!procedure) return [];
    return procedure.questions.map((label, i) => {
      const heardIt = isAnswered(label, heard);
      const manual = overrides[i];
      const checked = manual ?? heardIt;
      const hint = checked ? (heardIt && manual === undefined ? "heard in call" : "checked manually") : undefined;
      return { label, checked, hint };
    });
  }, [procedure, heard, overrides]);

  const toggleQuestion = (i: number) => {
    const current = questions[i]?.checked ?? false;
    setOverrides((o) => ({ ...o, [i]: !current }));
  };

  const fallback = events[0]?.ts ?? clock ?? "";
  const entries: Entry[] = [];

  if (incident) {
    entries.push({
      key: "incident",
      ts: tsOf(events, (e) => e.type === "incident.detected", fallback),
      node: (
        <Message role="senna" time={tsOf(events, (e) => e.type === "incident.detected", incident.time)}>
                    <IncidentCard incident={incident} />
        </Message>
      ),
    });
  }

  const incidentCallId = call?.id;
  for (const c of calls) {
    if (c.direction !== "inbound") continue;
    if (procedure && c.id === incidentCallId && c.status === "ended") continue;
    const ts = tsOf(events, (e) => e.type === "call.inbound" && e.data.id === c.id, fallback);
    const who = `tram ${c.vehicle}`;
    entries.push({
      key: `call-${c.id}`,
      ts,
      node: (
        <Message role="senna" time={ts}>
          {c.status === "ringing" && (
            <>
              Driver {c.caller} ({who}, {c.stop}) is calling. Answer on the left, I&apos;m listening in.
            </>
          )}
          {c.status === "active" && (
            <span className="th-live">
              <Spinner size={11} /> Listening to the call with {who}…
            </span>
          )}
          {c.status === "ended" && <>Call with {who} ended.</>}
        </Message>
      ),
    });
  }

  if (procedure) {
    const ts = tsOf(events, (e) => e.type === "procedure.proposed", fallback);
    entries.push({
      key: `proc-${procedure.procedure_id}`,
      ts,
      node: (
        <Message role="senna" time={ts}>
          <p className="th-lead">
            {call?.status === "ended" ? `Call with tram ${call.vehicle} ended. ` : ""}Based on the
            driver&apos;s answers, I recommend this procedure.
          </p>
          <ProcedureCard
            key={procedure.procedure_id}
            procedure={procedure}
            questions={questions}
            onToggleQuestion={toggleQuestion}
            steps={procedureSteps({ procedure, actions, block, heard })}
          />
        </Message>
      ),
    });
    if (procedure.status === "confirmed") {
      const cts = tsOf(events, (e) => e.type === "procedure.confirmed", fallback);
      entries.push({
        key: "proc-confirmed",
        ts: cts,
        node: (
          <Message role="senna" time={cts}>
            Procedure confirmed. I&apos;m proposing the actions on the right; nothing runs
            until you approve it.
          </Message>
        ),
      });
    }
  }

  if (linkup) {
    const ts = tsOf(events, (e) => e.type === "context.linkup", fallback);
    entries.push({
      key: "linkup",
      ts,
      node: (
        <Message role="senna" time={ts}>
          <p className="th-lead">Replacement routes found with Linkup.</p>
          <LinkupCard linkup={linkup} />
        </Message>
      ),
    });
  }

  if (block) {
    const ts = tsOf(events, (e) => e.type === "block.alert", fallback);
    entries.push({
      key: `block-${block.block_id}`,
      ts,
      node: (
        <Message role="senna" time={ts}>
          <p className="th-lead th-danger-text">
            Stop. The safety rule caught a dangerous order for tram {block.vehicle}.
          </p>
          <BlockCard block={block} />
        </Message>
      ),
    });
    if (block.status === "cleared") {
      const cts = tsOf(events, (e) => e.type === "block.cleared", fallback);
      entries.push({
        key: `block-cleared-${block.block_id}`,
        ts: cts,
        node: (
          <Message role="senna" time={cts}>
            <span className="th-cleared">
              <Badge tone="ok">Cleared</Badge>
              <span>{blockResolution ?? `Tram ${block.vehicle} stopped, block cleared.`}</span>
            </span>
          </Message>
        ),
      });
    }
  }

  for (const x of exchanges) {
    entries.push({
      key: `q-${x.id}`,
      ts: x.askedAt,
      node: (
        <>
          <Message role="controller" time={x.askedAt}>
            {x.question}
          </Message>
          <Message role="senna" time={x.answeredAt ?? undefined}>
            {x.answer === null ? (
              <span className="th-live">
                <Spinner size={11} /> Checking the procedures…
              </span>
            ) : (
              <span className={x.error ? "th-faint" : undefined}>{x.answer}</span>
            )}
          </Message>
        </>
      ),
    });
  }

  // Stable sort keeps the insertion order above for equal timestamps.
  const ordered = entries
    .map((e, i) => ({ e, i }))
    .sort((a, b) => (a.e.ts < b.e.ts ? -1 : a.e.ts > b.e.ts ? 1 : a.i - b.i))
    .map(({ e }) => e);

  // Stick to the bottom as the thread grows, unless the controller scrolled up.
  const scrollRef = useRef<HTMLDivElement>(null);
  const stick = useRef(true);
  useEffect(() => {
    const el = scrollRef.current;
    if (el && stick.current) el.scrollTop = el.scrollHeight;
  });
  const onScroll = () => {
    const el = scrollRef.current;
    if (el) stick.current = el.scrollTop + el.clientHeight >= el.scrollHeight - STICK_THRESHOLD_PX;
  };

  return (
    <div className={MODE === "simulated" ? "th th-sim" : "th"}>
      <div className="th-scroll" ref={scrollRef} onScroll={onScroll}>
        <div className="th-inner">
          {ordered.length === 0 ? (
            <div className="th-empty">
              <div className="th-empty-title">No incident</div>
              <div className="th-faint">Senna is watching the SAEIV. Incidents will appear here.</div>
            </div>
          ) : (
            ordered.map((e) => (
              <div key={e.key} className="th-entry">
                {e.node}
              </div>
            ))
          )}
        </div>
      </div>
      <div className="th-composer">
        {(state.procedure || state.actions.length > 0) && (
          <div className="th-pills">
            {state.procedure && (
              <ProgressPill
                label="Procedure"
                value={state.procedure.status === "confirmed" ? 1 : 0}
                total={1}
              />
            )}
            {state.actions.length > 0 && (
              <ProgressPill
                label="Approvals"
                value={state.actions.filter((a) => a.status !== "proposed").length}
                total={state.actions.length}
              />
            )}
          </div>
        )}
        <Composer placeholder="Ask Senna about the procedure…" onSubmit={ask} />
      </div>
    </div>
  );
}
