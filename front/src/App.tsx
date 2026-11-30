import { ActionsPanel } from "./actions/ActionsPanel";
import { BlockBanner } from "./block/BlockBanner";
import { CallPanel } from "./call/CallPanel";
import { MODE } from "./bus";
import { DemoBar } from "./layout/DemoBar";
import { DebugDrawer } from "./layout/DebugDrawer";
import { TopBar } from "./layout/TopBar";
import { ThreadPanel } from "./thread/ThreadPanel";
import { LiveCockpit } from "./live/LiveCockpit";

export default function App() {
  // The previous three-panel layout stays reachable at ?classic=1.
  if (!new URLSearchParams(window.location.search).has("classic")) return <LiveCockpit />;
  return (
    <div className="app">
      <TopBar />
      <BlockBanner />
      <main className="cockpit-grid">
        <CallPanel />
        <ThreadPanel />
        <ActionsPanel />
      </main>
      {MODE === "simulated" && <DemoBar />}
      <DebugDrawer />
    </div>
  );
}
