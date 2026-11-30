import { useEffect, useState, type ReactNode } from "react";
import {
  ActionProposalCard,
  ActionProposalList,
  AgentRunCard,
  AnswerMessage,
  AskSennaBox,
  BlockClearedMessage,
  ConfirmClickBox,
  DriverQuestionsChecklist,
  IncidentCard,
  IncidentClosureCard,
  AgentFrame,
  AgentPanel,
  ProcedureChecklist,
  ProcedureProposalCard,
  RecapCard,
  PassBanner,
  ReplacementRoutesCard,
  SafetyAlertMessage,
  SoundBar,
  SoundToggle,
  StartDemoCard,
  StepGuide,
  type GuideStep,
  type ProcedureChecklistStep,
} from "./index";
import {
  actionCancelPass,
  actionHold,
  actionMainCourante,
  actionPartial,
  actionPassenger,
  actionSupervisor,
  alertPositions,
  answerReference,
  answerText,
  block,
  blockCleared,
  closureHandover,
  confirmationHold,
  confirmationPassenger,
  confirmationMainCourante,
  actionPassengerAwaiting,
  actionMainCouranteAwaiting,
  driverQuestionsAll,
  driverQuestionsNone,
  driverQuestionsPartial,
  holdSteps,
  incident,
  partialSteps,
  procedure,
  procedureFacts,
  recap,
  replacementRoutes,
  stepsOf,
} from "../mock/mockData";
import { sampleFrames } from "./previewSample";
import { previewSound, testSound } from "../call/alarms";
import { unlockAudio } from "../call/radio";
import { SOUNDS, type SoundId } from "../call/sounds";
import { groupByTarget, type DockItem } from "./agentFrames";
import { EnvContextView } from "../live/EnvContext";
import { EnvProcedureView } from "../live/EnvProcedure";
import { AgentBlockView } from "../live/AgentBlock";
import { ConfirmCard } from "../live/ConfirmCard";
import { PlanCard } from "../live/PlanCard";
import { StopAlertView } from "../live/StopAlert";
import { SuggestCard } from "../live/SuggestPopup";
import "../live/popup.css";
import "../live/orchestra.css";
import "../live/center.css";
import { renderMarkdown } from "../guide/markdown";
import { SennaLogo } from "./SennaLogo";
import { Button } from "./Button";
import "../live/env.css";
import "../live/welcome.css";
import "../guide/guide.css";

function Sub({ title, children, wide = false }: { title: string; children: ReactNode; wide?: boolean }) {
  return (
    <div className="gallery-card-sub">
      <div className="gallery-sub">{title}</div>
      <div style={{ width: wide ? 640 : 520, maxWidth: "100%" }}>{children}</div>
    </div>
  );
}

/** Like Sub, but the content keeps its own width (the centre's cards are 560 to 760 px wide). */
function Free({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="gallery-card-sub">
      <div className="gallery-sub">{title}</div>
      <div>{children}</div>
    </div>
  );
}

const CHECKLIST: ProcedureChecklistStep[] = [
  { label: procedure.steps[0], state: "done" },
  { label: procedure.steps[1], state: "doing", action: { title: "Hold tram 1003 at Godrans Les Halles", target: "saeiv" } },
  { label: procedure.steps[2], state: "verified", verifiedLabel: "Verified in SAEIV", action: { title: "Partial terminus on T2", target: "saeiv" } },
  { label: procedure.steps[3], state: "todo", action: { title: "Passenger message on T2 stops", target: "siv" } },
  { label: procedure.steps[4], state: "todo" },
];

function ChecklistDemo() {
  const [steps, setSteps] = useState(CHECKLIST);
  return (
    <ProcedureChecklist
      steps={steps}
      onToggle={(i) =>
        setSteps((s) => s.map((x, j) => (j === i ? { ...x, state: x.state === "done" ? "todo" : "done" } : x)))
      }
    />
  );
}

/**
 * A scripted fake feed for the agent panel: three agents start 2 s apart (the third waits 5 s for its software), the first frame comes 6 s after a start, then one every 4 s, like the
 * back does. The second one waits for the regulator at its 4th frame, all end verified at the 6th.
 */
function DockDemo() {
  const [t, setT] = useState(0);
  const [round, setRound] = useState(0);
  const [gone, setGone] = useState<string[]>([]);
  const [picks, setPicks] = useState<Partial<Record<DockItem["target"], string>>>({});
  useEffect(() => {
    const id = setInterval(() => setT((x) => x + 1), 1000);
    return () => clearInterval(id);
  }, []);
  // The first screenshot comes 6 s after the start, then one every 4 s. Agent c is queued for 5 s first.
  const agents: { id: string; target: DockItem["target"]; title: string; start: number; queued?: number }[] = [
    { id: "a", target: "saeiv", title: "Hold tram 1003 at Godrans Les Halles", start: 0 },
    { id: "b", target: "siv", title: "Passenger message on T2 stops", start: 2 },
    { id: "c", target: "main_courante", title: "Log the incident in the main courante", start: 4, queued: 5 },
    { id: "d", target: "saeiv", title: "Partial terminus on T2 at République and Nation", start: 7 },
  ];
  const items: DockItem[] = agents.flatMap((a) => {
    const begin = a.start + (a.queued ?? 0);
    const waiting = t >= a.start && t < begin;
    if (t < a.start) return [];
    const n = waiting ? 0 : Math.min(6, t - begin >= 6 ? Math.floor((t - begin - 6) / 4) + 1 : 0);
    const done = n >= 6;
    const awaiting = a.id === "b" && n === 4;
    const frames = sampleFrames(n, a.start);
    return [{
      id: `${a.id}${round}`,
      target: a.target,
      title: a.title,
      phase: waiting ? "waiting" : done ? "done" : awaiting ? "awaiting" : "running",
      verified: done ? true : null,
      frames,
      stepCount: waiting ? 0 : Math.max(0, n - 1),
      lastStep: frames[n - 2]?.next_action?.label ?? null,
      liveUrl: "https://example.com/agent-view/" + a.id,
    }];
  });
  return (
    <div className="gallery-stack">
      <div className="ad-stage">
        <AgentPanel
          mode="inline"
          open
          groups={groupByTarget(items.filter((i) => !gone.includes(i.id)), picks)}
          onDismiss={(ids) => setGone((g) => [...g, ...ids])}
          onSelect={(target, id) => setPicks((p) => ({ ...p, [target]: id }))}
          onOpenLive={() => undefined}
        />
      </div>
      <button type="button" className="apc-more" onClick={() => { setT(0); setGone([]); setPicks({}); setRound((r) => r + 1); }}>
        Restart the feed (t = {t}s)
      </button>
    </div>
  );
}

/** Plays every candidate sound until stopped (the full sound lab, with the choice, is at ?sounds=1). */
function AlarmDemo() {
  const [playing, setPlaying] = useState<SoundId | null>(null);
  const [muted, setMuted] = useState(false);
  useEffect(() => () => previewSound(null), []);
  const play = (id: SoundId | null) => {
    unlockAudio();
    setPlaying(id);
    setTimeout(() => previewSound(id), id === null ? 0 : 150);
  };
  return (
    <div className="gallery-stack">
      <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
        {SOUNDS.map((x) => (
          <button key={x.id} type="button" className="restartdemo" aria-pressed={playing === x.id} onClick={() => play(playing === x.id ? null : x.id)}>
            {playing === x.id ? "■" : "▶"} {x.id}
          </button>
        ))}
        <button type="button" className="restartdemo" onClick={testSound}>Test sound (2 s)</button>
        <SoundToggle muted={muted} onToggle={() => setMuted((m) => !m)} />
      </div>
      <span className="ar-note">{playing ? `Playing ${playing}` : "Silent"} · <a href="?sounds=1">open the sound lab</a></span>
    </div>
  );
}

const GUIDE_SAMPLES: { title: string; steps: GuideStep[]; hint: string; busy?: boolean }[] = [
  {
    title: "actions settled, waiting for the 1015 call",
    steps: [["Answer the call", "done"], ["Validate the context", "done"], ["Validate each tool’s final click", "done"], ["Stop tram 1015", "current"], ["Close the incident", "todo"]].map(([label, state]) => ({ label, state }) as GuideStep),
    hint: "Next, tram 1015 calls Control. The banner below says what we are waiting for.",
  },
  {
    title: "step 1, the call rings",
    steps: [["Answer the call", "current"], ["Validate the context", "todo"], ["Validate each tool’s final click", "todo"], ["Stop tram 1015", "todo"], ["Close the incident", "todo"]].map(([label, state]) => ({ label, state }) as GuideStep),
    hint: "The driver of tram 1022 is calling: press Answer, then hold the space bar to reply.",
  },
  {
    title: "step 3, agents working",
    steps: [["Answer the call", "done"], ["Validate the context", "done"], ["Validate each tool’s final click", "current"], ["Stop tram 1015", "todo"], ["Close the incident", "todo"]].map(([label, state]) => ({ label, state }) as GuideStep),
    hint: "The agents are working. When one asks for the final click, check it and answer Yes or No.",
  },
  {
    title: "step 4, dangerous order",
    steps: [["Answer the call", "done"], ["Validate the context", "done"], ["Validate each tool’s final click", "done"], ["Stop tram 1015", "current"], ["Close the incident", "todo"]].map(([label, state]) => ({ label, state }) as GuideStep),
    hint: "Unsafe order caught. Press Stop tram 1015 to cancel it.",
  },
  {
    title: "closed",
    steps: [["Answer the call", "done"], ["Validate the context", "done"], ["Validate each tool’s final click", "done"], ["Stop tram 1015", "done"], ["Close the incident", "done"]].map(([label, state]) => ({ label, state }) as GuideStep),
    hint: "Incident closed. The recap is below.",
  },
];

/** The countdown banner running for real: 5 s, then it fades out (fired). */
function CountdownDemo() {
  const [t, setT] = useState(0);
  useEffect(() => {
    const id = setInterval(() => setT((x) => (x >= 6.5 ? 0 : x + 0.1)), 100);
    return () => clearInterval(id);
  }, []);
  const left = Math.max(0, 5 - t);
  return <PassBanner view={t >= 5 ? null : { kind: "countdown", secondsLeft: left, fraction: left / 5 }} />;
}

function ClosureDemo({ allMet, blockActive = false }: { allMet: boolean; blockActive?: boolean }) {
  const [time, setTime] = useState("19:05");
  const [note, setNote] = useState(closureHandover);
  const [closed, setClosed] = useState(false);
  return (
    <IncidentClosureCard
      conditions={[
        { label: "All actions done and verified", met: true },
        { label: "Passengers informed", met: true },
        { label: "Main courante filled in", met: allMet },
        { label: "Block cleared", met: allMet && !blockActive },
      ]}
      resumeTime={time}
      onResumeTimeChange={setTime}
      handoverNote={note}
      onHandoverNoteChange={setNote}
      onClose={() => setClosed(true)}
      closed={closed}
      canClose={!blockActive}
    />
  );
}

/** Every card of the cockpit in every state. Rendered at the end of ?gallery=1. */
export function CardsGallery() {
  const runSteps = (id: string, n: number) => stepsOf(id).slice(0, n);
  const runAction = (steps: string[]) => ({ ...actionPartial, steps });
  const stopped = { ...actionPartial, status: "stopped" as const };
  return (
    <div className="gallery-section">
      <h2>Cards (presentational)</h2>

      <div className="gallery-sub">1 · IncidentCard</div>
      <div className="gallery-row">
        <Sub title="new"><IncidentCard incident={incident} line="T2" state="new" saeivUrl="https://saeiv-production.up.railway.app" /></Sub>
        <Sub title="acknowledged"><IncidentCard incident={incident} line="T2" state="acknowledged" saeivUrl="https://saeiv-production.up.railway.app" /></Sub>
      </div>

      <div className="gallery-sub">2 · DriverQuestionsChecklist</div>
      <div className="gallery-row">
        <Sub title="nothing heard yet"><DriverQuestionsChecklist questions={driverQuestionsNone} /></Sub>
        <Sub title="in progress"><DriverQuestionsChecklist questions={driverQuestionsPartial} /></Sub>
        <Sub title="all answered"><DriverQuestionsChecklist questions={driverQuestionsAll} /></Sub>
      </div>

      <div className="gallery-sub">3 · ProcedureProposalCard</div>
      <div className="gallery-row">
        <Sub title="proposed (high)"><ProcedureProposalCard procedure={procedure} facts={procedureFacts} severity="high" /></Sub>
        <Sub title="proposed (critical, busy)"><ProcedureProposalCard procedure={procedure} facts={procedureFacts.slice(0, 3)} severity="critical" busy /></Sub>
        <Sub title="confirmed"><ProcedureProposalCard procedure={procedure} facts={procedureFacts} severity="high" state="confirmed" /></Sub>
        <Sub title="changed"><ProcedureProposalCard procedure={procedure} facts={procedureFacts} severity="high" state="changed" /></Sub>
      </div>

      <div className="gallery-sub">4 · ProcedureChecklist (todo, doing, done, verified; the steps without action can be ticked)</div>
      <div className="gallery-row"><Sub title="interactive"><ChecklistDemo /></Sub></div>

      <div className="gallery-sub">5 · ActionProposalCard and list</div>
      <div className="gallery-row">
        <Sub title="card"><ActionProposalCard action={actionPassenger} /></Sub>
        <Sub title="editing"><ActionProposalCard action={actionPassenger} defaultEditing /></Sub>
        <Sub title="busy"><ActionProposalCard action={actionHold} busy /></Sub>
        <Sub title="list with Approve all"><ActionProposalList actions={[actionPassenger, actionMainCourante, actionCancelPass]} /></Sub>
      </div>

      <div className="gallery-sub">6 · AgentRunCard</div>
      <div className="gallery-row">
        <Sub title="waiting for the décor"><AgentRunCard action={{ ...actionPartial, status: "approved", steps: [] }} state="waiting" elapsedS={0} onStop={() => undefined} /></Sub>
        <Sub title="running"><AgentRunCard action={runAction(partialSteps)} state="running" elapsedS={18} /></Sub>
        <Sub title="late (over 80% of the budget)"><AgentRunCard action={runAction(partialSteps)} state="running" elapsedS={76} /></Sub>
        <Sub title="retrying"><AgentRunCard action={runAction(partialSteps.slice(0, 2))} state="retrying" elapsedS={34} attempt={2} /></Sub>
        <Sub title="fallback"><AgentRunCard action={{ ...actionPartial, steps: [], live_url: null, mode: "fallback" }} state="fallback" elapsedS={41} /></Sub>
        <Sub title="done and verified"><AgentRunCard action={{ ...actionPartial, status: "done", verified: true, steps: runSteps("act_partial_terminus_t2", 7) }} state="done" elapsedS={52} /></Sub>
        <Sub title="failed"><AgentRunCard action={runAction(partialSteps.slice(0, 3))} state="failed" elapsedS={90} failureReason="The agent could not complete it: 'Terminus partiel' was not found in SAEIV." /></Sub>
        <Sub title="stopped"><AgentRunCard action={stopped} state="stopped" elapsedS={23} /></Sub>
      </div>

      <div className="gallery-sub">6b · AgentPanel ("Agent tabs": one card per software, a selector when it has several sessions; fake feed: queued, starting, working, done; click a screen to open H, ⤢ for the player, × dismisses a finished card) and AgentPlayer</div>
      <div className="gallery-row">
        <Sub title="AgentFrame: no screenshot yet (black, standing by)"><AgentFrame frames={[]} current={null} size="md" /></Sub>
        <Sub title="AgentFrame: click (cursor tip on the target)"><AgentFrame frames={sampleFrames(3)} current={1} live size="md" /></Sub>
        <Sub title="AgentFrame: typing (cursor + caret chip)"><AgentFrame frames={sampleFrames(4)} current={2} live size="md" /></Sub>
        <Sub title="AgentFrame: scroll (cursor + arrow)"><AgentFrame frames={sampleFrames(5)} current={3} live size="md" /></Sub>
      </div>
      <div className="gallery-row"><div style={{ width: "100%", maxWidth: 980 }}><DockDemo /></div></div>

      <div className="gallery-sub">6c · Environment column blocks (EnvProcedure, EnvContext: empty, then filled). The two bodies carry data-env-slot</div>
      <div className="gallery-row">
        <Sub title="empty (nothing validated yet)">
          <div className="env-gallery"><EnvProcedureView steps={[]} /><EnvContextView /></div>
        </Sub>
        <Sub title="validated procedure">
          <div className="env-gallery">
            <EnvProcedureView
              title="Tram broken down on the line"
              steps={[
                { label: "Tell the driver to stay on board, keep the doors closed and make an announcement", state: "done" },
                { label: "Hold the next tram behind at the next stop ahead of it", state: "done" },
                { label: "Set partial terminus on each side of the blocked section", state: "doing" },
                { label: "Inform passengers with the replacement routes", state: "todo" },
                { label: "Log the event in the main courante", state: "todo" },
                { label: "Send the field supervisor on site", state: "todo" },
                { label: "Never authorise a tram into the occupied section", state: "alert" },
              ]}
            />
            <EnvContextView
              title="Tram broken down on the line"
              confidence={92}
              severity="high"
              answers={[
                { question: "Where is the tram?", answer: "Between République and Drapeau" },
                { question: "How many passengers?", answer: "80 passengers" },
                { question: "Any injuries?", answer: "No injuries" },
                { question: "Are the doors closed?", answer: "Doors closed" },
                { question: "Has a reset been attempted?", answer: "Reset tried" },
              ]}
            />
          </div>
        </Sub>
      </div>

      <div className="gallery-sub">6e · The centre: suggestion popup, plan, agent blocks, the big validation, the red STOP alert (live/)</div>
      <div className="gallery-row">
        <Free title="SuggestCard: the 'Senna suggests' popup (two facts still pending, the chips fill in live)">
          <div className="cc-scope" style={{ width: 640 }}>
            <SuggestCard
              procedure={{
                ...procedure,
                severity: "high",
                confidence: 74,
                confidence_why: "2 of 5 facts confirmed: Between République and Drapeau, 80 passengers",
                answers: ["Between République and Drapeau", "80 passengers", null, null, null],
                alternatives: [
                  { procedure_id: "proc_signal_pass_request", title: "Request to pass a closed signal", confidence: 8 },
                  { procedure_id: "proc_passenger_incident", title: "Passenger incident on board", confidence: 5 },
                ],
              }}
            />
          </div>
        </Free>
        <Free title="PlanCard: the checklist shown large for 1.2 s, then it flies into the Procedure slot">
          <div style={{ width: 560 }}>
            <PlanCard
              title={procedure.title}
              steps={procedure.steps.map((label, i) => ({ label, state: i < 2 ? "done" : i === 2 ? "doing" : "todo" }))}
            />
          </div>
        </Free>
      </div>
      <div className="gallery-row">
        <Free title="AgentBlockView: working (thinking in grey italics, saying in normal text, steps timeline)">
          <div className="cc-scope" style={{ width: 720 }}>
            <AgentBlockView
              action={{ ...actionPartial, status: "running", steps: partialSteps }}
              open
              onToggle={() => undefined}
              secondsLeft={0}
              reasoning={[
                { kind: "thinking", text: "The form is pre-filled. The summary line reads PRÊT À VALIDER. No changes needed.", typing: false },
                { kind: "saying", text: "Selecting the second terminus now.", typing: true },
              ]}
            />
          </div>
        </Free>
        <Free title="AgentBlockView: finished (folds to one line) and failed (Retry)">
          <div className="cc-scope" style={{ width: 720, display: "flex", flexDirection: "column", gap: 12 }}>
            <AgentBlockView action={{ ...actionSupervisor, status: "done", verified: true }} open={false} onToggle={() => undefined} secondsLeft={0} reasoning={[]} />
            <AgentBlockView action={{ ...actionMainCourante, status: "failed" }} open={false} onToggle={() => undefined} secondsLeft={0} reasoning={[]} />
          </div>
        </Free>
      </div>
      <div className="gallery-row">
        <Free title="ConfirmCard: the ONE big validation of a tool's final click (Enter = Accept, Esc = Refuse when one waits)">
          <div className="cc-scope" style={{ width: 720 }}>
            <ConfirmCard action={actionHold} summary={confirmationHold.summary} fields={confirmationHold.fields} secondsLeft={42} keys />
          </div>
        </Free>
      </div>
      <div className="gallery-row">
        <Free title="ConfirmCard, auto-validation (SIV message, main courante): Senna checks the fields itself, no Yes / No. Left: checking (the line fills over auto_confirm_s = 6 s), right: validated">
          <div className="cc-scope" style={{ width: 720, display: "flex", flexDirection: "column", gap: 12 }}>
            <ConfirmCard action={actionPassengerAwaiting} summary={confirmationPassenger.summary} fields={confirmationPassenger.fields} secondsLeft={0} autoSeconds={6} defaultOpen />
            <ConfirmCard action={actionMainCouranteAwaiting} summary={confirmationMainCourante.summary} fields={confirmationMainCourante.fields} secondsLeft={0} validated />
          </div>
        </Free>
      </div>
      <div className="gallery-row">
        <Free title="StopAlertView: red (the juror can click, the countdown shrinks)">
          <div className="gallery-stopal">
            <StopAlertView block={{ ...block, auto_stop_s: 10 }} incident={incident} secondsLeft={7} />
          </div>
        </Free>
        <Free title="StopAlertView: after the stop, calm and green (stopped by Senna)">
          <div className="gallery-stopal">
            <StopAlertView block={{ ...block, status: "cleared", stopped_by: "senna" }} incident={incident} secondsLeft={null} />
          </div>
        </Free>
      </div>

      <div className="gallery-sub">6f · Welcome screen and demo guide (Markdown renderer)</div>
      <div className="gallery-row">
        <Sub title="Welcome (static copy; the real one starts the demo)">
          <div className="welcome-demo">
            <SennaLogo size={48} className="welcome-logo" />
            <div className="welcome-title">Welcome to Senna Systems</div>
            <p className="welcome-text">Senna is an AI copilot for public-transport control centres. When a driver calls, Senna suggests what to do and AI agents operate your control-centre tools, while you keep every decision.</p>
            <span className="welcome-link">Read the demo guide</span>
            <Button variant="primary" size="md" className="welcome-btn">Start the demo</Button>
          </div>
        </Sub>
        <Sub title="Markdown (guide)">
          <article className="md md-demo">
            {renderMarkdown("## A step\n\nSenna **suggests**, you *decide*. See [the guide](/guide) and `Start the demo`.\n\n- first\n- second\n  - nested\n\n| Tool | Role |\n|---|---|\n| SAEIV | Regulation |")}
          </article>
        </Sub>
      </div>

      <div className="gallery-sub">7 · ConfirmClickBox (alone, and inside the card)</div>
      <div className="gallery-row">
        <Sub title="alone, countdown"><ConfirmClickBox request={confirmationHold} secondsLeft={42} /></Sub>
        <Sub title="inside AgentRunCard">
          <AgentRunCard
            action={{ ...actionHold, steps: holdSteps }}
            state="running"
            elapsedS={31}
            confirmation={{ request: confirmationHold, secondsLeft: 42 }}
          />
        </Sub>
      </div>

      <div className="gallery-sub">8 · ReplacementRoutesCard</div>
      <div className="gallery-row">
        <Sub title="loading"><ReplacementRoutesCard state="loading" /></Sub>
        <Sub title="ready"><ReplacementRoutesCard state="ready" context={replacementRoutes} /></Sub>
        <Sub title="fallback (cached result)"><ReplacementRoutesCard state="fallback" context={replacementRoutes} /></Sub>
      </div>

      <div className="gallery-sub">9 · SafetyAlertMessage and 10 · BlockClearedMessage</div>
      <div className="gallery-row">
        <Sub title="alert"><SafetyAlertMessage block={block} time="18:44" positions={alertPositions} /></Sub>
        <Sub title="cleared"><BlockClearedMessage cleared={blockCleared} vehicle="1015" time="18:44" actionTitle={actionCancelPass.title} onViewAction={() => undefined} /></Sub>
      </div>

      <div className="gallery-sub">11 · AskSennaBox and AnswerMessage</div>
      <div className="gallery-row">
        <Sub title="empty"><AskSennaBox state="empty" /></Sub>
        <Sub title="thinking"><div className="gallery-stack"><AskSennaBox state="thinking" value="What if the tram is full?" /><AnswerMessage state="thinking" time="18:44:50" /></div></Sub>
        <Sub title="answered"><div className="gallery-stack"><AskSennaBox state="answered" /><AnswerMessage state="answered" answer={answerText} reference={answerReference} time="18:44:52" /></div></Sub>
        <Sub title="error"><div className="gallery-stack"><AskSennaBox state="error" /><AnswerMessage state="error" time="18:44:52" onRetry={() => undefined} /></div></Sub>
      </div>

      <div className="gallery-sub">12 · IncidentClosureCard</div>
      <div className="gallery-row">
        <Sub title="conditions missing (Close anyway)"><ClosureDemo allMet={false} /></Sub>
        <Sub title="block still active (button disabled)"><ClosureDemo allMet={false} blockActive /></Sub>
        <Sub title="all met"><ClosureDemo allMet /></Sub>
      </div>

      <div className="gallery-sub">13 · RecapCard</div>
      <div className="gallery-row">
        <Sub title="with the intercepted order"><RecapCard recap={recap} intercepted={{ title: "Tram 1015 was cleared into an occupied section", time: "18:44" }} /></Sub>
        <Sub title="without"><RecapCard recap={recap} /></Sub>
        <Sub title="with the closing note">
          <RecapCard
            recap={{
              ...recap,
              timeline: [
                ...recap.timeline.slice(0, -1),
                { ts: "18:52:00", label: "Service resumed at 19:05" },
                { ts: "18:52:00", label: `Handover note: ${closureHandover}` },
                ...recap.timeline.slice(-1),
              ],
            }}
          />
        </Sub>
      </div>

      <div className="gallery-sub">14 · Start the demo, step guide, alarms</div>
      <div className="gallery-row">
        <Sub title="StartDemoCard: idle"><StartDemoCard state="idle" /></Sub>
        <Sub title="starting"><StartDemoCard state="starting" /></Sub>
        <Sub title="error (Retry)"><StartDemoCard state="error" error="The SAEIV did not answer." /></Sub>
        <Sub title="sound-off bar and toggle (on, off)">
          <div className="gallery-stack">
            <div style={{ width: 360 }}><SoundBar /></div>
            <div style={{ display: "flex", gap: 8 }}><SoundToggle muted={false} /><SoundToggle muted /></div>
          </div>
        </Sub>
        <Sub title="alarms (ringtone, siren)"><AlarmDemo /></Sub>
        <Sub title="dangerous order card (flashes while active)"><SafetyAlertMessage block={block} time="18:44" positions={alertPositions} /></Sub>
      </div>
      <div className="gallery-sub">15 · PassBanner (what the demo waits for before tram 1015 calls)</div>
      <div className="gallery-row">
        <Sub title="agents still working" wide><PassBanner view={{ kind: "progress", done: 3, total: 5 }} /></Sub>
        <Sub title="nothing running, actions not completed" wide>
          <PassBanner view={{ kind: "blocked", count: 2, example: "'Hold tram 1003 at Godrans…': stopped" }} onContinue={() => undefined} />
        </Sub>
        <Sub title="Continue anyway refused" wide>
          <PassBanner view={{ kind: "blocked", count: 1, example: "'Passenger message on T2 stops': not approved" }} onContinue={() => undefined} error="A call is still active." />
        </Sub>
        <Sub title="continuing…" wide><PassBanner view={{ kind: "blocked", count: 1, example: null }} busy onContinue={() => undefined} /></Sub>
        <Sub title="finishing the call" wide><PassBanner view={{ kind: "call" }} /></Sub>
        <Sub title="countdown (runs, then fades out)" wide><CountdownDemo /></Sub>
        <Sub title="automatic call failed" wide><PassBanner view={{ kind: "failed" }} onContinue={() => undefined} /></Sub>
      </div>
      <div className="gallery-row">
        {GUIDE_SAMPLES.map((g) => (
          <Sub key={g.title} title={`StepGuide: ${g.title}`} wide><StepGuide steps={g.steps} hint={g.hint} busy={g.busy} /></Sub>
        ))}
      </div>
    </div>
  );
}
