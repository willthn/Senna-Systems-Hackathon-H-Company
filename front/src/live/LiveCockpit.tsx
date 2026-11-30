// The real cockpit, on the proportions of the Claude desktop app: a horizontal top menu, then
// call | chat | environment. Fed by the store (WebSocket in real mode, simulator otherwise).
import { useEffect, useRef, useState } from "react";
import { demoAvailable, useDemo } from "./demo";
import { sendCommand, useCockpit, MODE } from "../bus";
import { CallPanel } from "../call/CallPanel";
import { silenceSiren } from "../call/alarms";
import { DemoBar } from "../layout/DemoBar";
import { DebugDrawer } from "../layout/DebugDrawer";
import { Banner, Button } from "../ui";
import { DemoControls } from "./DemoControls";
import { reducedMotion } from "./Flyer";
import { EnvironmentPanel } from "./EnvironmentPanel";
import { LiveAlerts, SoundLockBar } from "./LiveAlerts";
import { LiveChat } from "./LiveChat";
import { AgentTabsToggle, LiveDock } from "./LiveDock";
import { SettingsPage } from "./SettingsPage";
import { TopNav } from "./TopNav";
import { Welcome } from "./Welcome";
import "./live.css";

/** The green banner goes away by itself this long after the tram is stopped (it waits while the pointer is on it). */
const GREEN_BANNER_MS = 5000;
const RETRACT_MS = 260;

/** One line under the rail: red on block.alert, neutral once the tram is stopped (then it retracts upward by itself). */
function SafetyBanner() {
  const block = useCockpit((s) => s.state.block);
  const [stopping, setStopping] = useState<string | null>(null);
  const [dismissed, setDismissed] = useState<string | null>(null);
  const [leaving, setLeaving] = useState<string | null>(null);
  const [hovered, setHovered] = useState(false);
  const clearedId = block?.status === "cleared" ? block.block_id : null;
  // What is left of the 5 s: it stops while the pointer is on the banner and goes on when it leaves.
  const left = useRef(GREEN_BANNER_MS);
  const wrap = useRef<HTMLDivElement>(null);
  const retract = (id: string) => {
    // Pin the current height first, so the fold to 0 has a starting point to transition from.
    if (wrap.current) wrap.current.style.height = `${wrap.current.offsetHeight}px`;
    requestAnimationFrame(() => setLeaving(id));
    window.setTimeout(() => setDismissed(id), reducedMotion() ? 0 : RETRACT_MS + 60);
  };
  useEffect(() => {
    left.current = GREEN_BANNER_MS;
  }, [clearedId]);
  useEffect(() => {
    if (clearedId === null || hovered || dismissed === clearedId || leaving === clearedId) return;
    const from = Date.now();
    const t = window.setTimeout(() => retract(clearedId), left.current);
    return () => {
      window.clearTimeout(t);
      left.current = Math.max(800, left.current - (Date.now() - from));
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [clearedId, hovered, dismissed, leaving]);
  if (!block || dismissed === block.block_id) return null;

  if (block.status === "cleared") {
    return (
      <div
        ref={wrap}
        className={`safety-wrap${leaving === block.block_id ? " safety-out" : ""}`}
        onMouseEnter={() => setHovered(true)}
        onMouseLeave={() => setHovered(false)}
      >
        <div className="safety-in">
          <Banner
            tone="ok"
            title={`Tram ${block.vehicle} stopped, block cleared`}
            action={
              <Button variant="secondary" size="sm" onClick={() => retract(block.block_id)}>
                Dismiss
              </Button>
            }
          />
        </div>
      </div>
    );
  }
  const busy = stopping === block.block_id;
  return (
    <Banner
      tone="danger"
      title={block.title}
      action={
        <Button
          variant="secondary"
          size="sm"
          disabled={busy}
          onClick={() => {
            silenceSiren();
            setStopping(block.block_id);
            void sendCommand("block.stop", { block_id: block.block_id });
          }}
        >
          {busy ? `Stopping tram ${block.vehicle}…` : `Stop tram ${block.vehicle}`}
        </Button>
      }
    />
  );
}

export function LiveCockpit() {
  const [view, setView] = useState<"chat" | "settings">("chat");
  const incident = useCockpit((s) => s.state.incident);
  const demoStatus = useDemo((s) => s.status);
  // Nothing started yet: the welcome screen takes the middle of the workspace.
  const welcome = incident === null && demoAvailable && demoStatus !== "unsupported";

  return (
    <div className="app live-app">
      <TopNav
        settingsActive={view === "settings"}
        onSettings={() => setView((v) => (v === "settings" ? "chat" : "settings"))}
        extra={<DemoControls />}
      />
      <SoundLockBar />
      <SafetyBanner />
      {view === "settings" ? (
        <SettingsPage />
      ) : (
        <main className="live-body">
          <section className="live-call">
            <CallPanel />
          </section>
          {/* Incident title: one bar over the chat and the Environment column, like Claude's. */}
          <div className="live-titlebar">
            <span className="live-title">{incident?.title ?? "No incident"}</span>
            <AgentTabsToggle />
          </div>
          {welcome ? <Welcome /> : <LiveChat />}
          <EnvironmentPanel />
        </main>
      )}
      {MODE === "simulated" && <DemoBar />}
      <LiveDock />
      <LiveAlerts />
      <DebugDrawer />
    </div>
  );
}
