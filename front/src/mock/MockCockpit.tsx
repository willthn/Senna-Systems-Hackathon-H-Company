import { useEffect, useRef, useState } from "react";
import {
  ActionProposalList,
  AgentRunCard,
  AnswerMessage,
  AppRail,
  AskSennaBox,
  Banner,
  BlockClearedMessage,
  Bubble,
  Button,
  CallCard,
  DriverQuestionsChecklist,
  Feed,
  IncidentCard,
  IncidentClosureCard,
  LineBadge,
  Message,
  ProcedureChecklist,
  ProcedureProposalCard,
  RecapCard,
  ReplacementRoutesCard,
  SafetyAlertMessage,
  SettingsView,
  type ChatHistoryItem,
  type ClosureCondition,
  type ProcedureChecklistStep,
} from "../ui";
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
  call1022,
  closureHandover,
  confirmationHold,
  driverQuestionsPartial,
  holdSteps,
  incident,
  partialSteps,
  procedure,
  procedureFacts,
  recap,
  replacementRoutes,
} from "./mockData";
import "./mock.css";

const CLOCK = "18:44:21";

const CONNECTIONS = [
  { name: "Back", description: "Senna server", value: "Connected", tone: "ok" as const },
  { name: "SAEIV", description: "Regulation", value: "Connected", tone: "ok" as const },
  { name: "SIV", description: "Passenger information", value: "Connected", tone: "ok" as const },
  { name: "Main courante", description: "Event log", value: "Connected", tone: "ok" as const },
];

const HISTORY: ChatHistoryItem[] = [
  { id: "inc_1022", title: "Tram 1022 breakdown", meta: "Today · 18:42", active: true },
  { id: "inc_0731", title: "Passenger taken ill at Darcy", meta: "Yesterday · 17:05" },
  { id: "inc_0724", title: "Doors fault, T1 towards Quetigny", meta: "Thursday · 07:52" },
  { id: "inc_0719", title: "Signal failure at Foch Gare", meta: "Tuesday · 21:30" },
];

// Mid-run view of the procedure: each step follows the action that carries it out.
const CHECKLIST: ProcedureChecklistStep[] = [
  { label: procedure.steps[0], state: "done" },
  { label: procedure.steps[1], state: "doing", action: { title: actionHold.title, target: "saeiv" } },
  { label: procedure.steps[2], state: "doing", action: { title: actionPartial.title, target: "saeiv" } },
  { label: procedure.steps[3], state: "todo", action: { title: actionPassenger.title, target: "siv" } },
  { label: procedure.steps[4], state: "todo", action: { title: actionMainCourante.title, target: "main_courante" } },
  { label: procedure.steps[5], state: "verified", verifiedLabel: "Verified in call", action: { title: actionSupervisor.title, target: "call" } },
  { label: procedure.steps[6], state: "todo" },
];

const CLOSURE: ClosureCondition[] = [
  { label: "All actions done and verified", met: false },
  { label: "Passengers informed", met: false },
  { label: "Main courante filled in", met: false },
  { label: "Block cleared", met: true },
];

function speakerOf(turn: { speaker: string }): "driver" | "supervisor" | "controller" | "senna" {
  return turn.speaker === "driver" || turn.speaker === "supervisor" || turn.speaker === "controller"
    ? turn.speaker
    : "senna";
}

export function MockCockpit() {
  const params = new URLSearchParams(window.location.search);
  const historyOpen = params.has("history");
  const atTop = params.has("top");
  const scrollTo = Number(params.get("scroll"));
  const [view, setView] = useState<"chat" | "settings">(params.has("settings") ? "settings" : "chat");

  // A chat shows its newest messages: start scrolled to the bottom.
  const threadRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = threadRef.current;
    if (!el) return;
    if (scrollTo > 0) el.scrollTop = scrollTo;
    else if (!atTop) el.scrollTop = el.scrollHeight;
  }, [atTop, scrollTo]);

  const transcriptTurns = call1022.turns.slice(0, 5);
  let lastSpeaker: string | null = null;

  return (
    <div className="app shell">
      <AppRail
        history={HISTORY}
        defaultHistoryOpen={historyOpen}
        onNewChat={() => setView("chat")}
        onSelectChat={() => setView("chat")}
        onSettings={() => setView((v) => (v === "settings" ? "chat" : "settings"))}
        settingsActive={view === "settings"}
      />

      <div className="shell-main">
        <Banner
          tone="danger"
          title={block.title}
          action={<Button variant="secondary" size="sm">Stop tram {block.vehicle}</Button>}
        />

        {view === "settings" ? (
          <SettingsView
            summary={{ label: "All systems connected", tone: "ok" }}
            connections={CONNECTIONS}
            session={{ Mode: "Simulated", "Simulated time": CLOCK }}
          />
        ) : (
        <main className="shell-body">
          {/* ------------------------------------------- call + transcript */}
          <section className="call-col">
            <div className="col-title">Call</div>
            <div className="call-cards">
              <CallCard
                status="active"
                direction="inbound"
                title="Tram 1022"
                elapsed="00:24"
                fields={[
                  { label: "Driver", value: call1022.caller },
                  { label: "Service", value: call1022.service },
                  {
                    label: "Line",
                    value: (
                      <>
                        <LineBadge line="T2" /> <span>Dijon Valmy</span>
                      </>
                    ),
                  },
                  { label: "Position", value: call1022.stop },
                ]}
              />
            </div>
            <Feed title="Transcript" className="feed-fill">
              {transcriptTurns.map((turn) => {
                const speaker = speakerOf(turn);
                const showLabel = speaker !== lastSpeaker;
                lastSpeaker = speaker;
                const text = speaker === "controller" ? (turn.transcript ?? turn.text) : turn.text;
                return (
                  <Bubble key={turn.index} speaker={speaker} showLabel={showLabel}>
                    {text}
                  </Bubble>
                );
              })}
              <Bubble speaker="controller" live>
                Copy. Stay on board, keep the doors…
              </Bubble>
            </Feed>
          </section>

          {/* ----------------------------------------- chatbot + validation */}
          <section className="chat-col cc-scope">
            <div className="chat-head">
              <span className="chat-title">Tram 1022 breakdown</span>
              <span className="chat-subtitle">République - Drapeau</span>
            </div>

            <div className="thread-scroll" ref={threadRef}>
              <div className="thread-inner">
                <Message role="controller" time="18:42:06">
                  Answering the 1022 call.
                </Message>

                <IncidentCard
                  incident={incident}
                  line="T2"
                  state="acknowledged"
                  saeivUrl="https://saeiv-production.up.railway.app"
                />

                <DriverQuestionsChecklist questions={driverQuestionsPartial} />

                <Message role="senna" time="18:42:45">
                  <p className="chat-p">
                    Call with tram 1022 ended. Based on the driver&apos;s answers I recommend a procedure.
                  </p>
                </Message>

                <ProcedureProposalCard
                  procedure={procedure}
                  facts={procedureFacts}
                  severity="high"
                  state="confirmed"
                />
                <ProcedureChecklist steps={CHECKLIST} onToggle={() => undefined} />

                <ReplacementRoutesCard state="ready" context={replacementRoutes} />

                <Message role="senna" time="18:42:58">
                  <p className="chat-p">
                    I started five agents, one per action. Each one asks before its final click.
                  </p>
                </Message>

                <ActionProposalList actions={[actionPassenger, actionMainCourante]} />
                <AgentRunCard
                  action={{ ...actionPartial, steps: partialSteps }}
                  state="running"
                  elapsedS={18}
                />
                <AgentRunCard
                  action={{ ...actionHold, steps: holdSteps }}
                  state="running"
                  elapsedS={31}
                  confirmation={{ request: confirmationHold, secondsLeft: 42 }}
                />

                <Message role="controller" time="18:44:02">
                  Can 1015 pass the République signal?
                </Message>
                <AnswerMessage state="answered" answer={answerText} reference={answerReference} time="18:44:10" />

                <SafetyAlertMessage block={block} time="18:44" positions={alertPositions} />
                <BlockClearedMessage
                  cleared={blockCleared}
                  vehicle="1015"
                  time="18:44"
                  actionTitle={actionCancelPass.title}
                  onViewAction={() => undefined}
                />
                <ActionProposalList actions={[actionCancelPass]} />

                <IncidentClosureCard
                  conditions={CLOSURE}
                  resumeTime="19:05"
                  handoverNote={closureHandover}
                />
                <RecapCard
                  recap={recap}
                  intercepted={{ title: "Tram 1015 was cleared into an occupied section", time: "18:44" }}
                />
              </div>
            </div>

            <div className="composer-wrap">
              <div className="composer-inner">
                <AskSennaBox state="empty" />
                <div className="agents-status">
                  <span className="trace-bullet trace-bullet-live" aria-hidden="true" />
                  <span>2 agents running · 3 waiting for you</span>
                  <Button variant="ghost" size="sm">Take over</Button>
                </div>
              </div>
            </div>
          </section>
        </main>
        )}
      </div>
    </div>
  );
}
