import { useState } from "react";
import { sendCommand, useBusStatus, type CommandLogEntry } from "../bus";
import { Badge, Button } from "../ui";

const RESULT_TONE = {
  simulated: "info",
  pending: "warn",
  ok: "ok",
  error: "danger",
} as const;

function CommandRow({ cmd }: { cmd: CommandLogEntry }) {
  return (
    <div className="cmd">
      <div className="cmd-head">
        <span className="cmd-at">{cmd.at}</span>
        <span className="cmd-type">{cmd.type}</span>
        <Badge tone={RESULT_TONE[cmd.result]}>{cmd.result}</Badge>
      </div>
      <pre className="cmd-data">{JSON.stringify(cmd.data)}</pre>
      {cmd.error !== undefined && <div className="cmd-error">{cmd.error}</div>}
    </div>
  );
}

export function DebugDrawer() {
  const [open, setOpen] = useState(false);
  const commands = useBusStatus((s) => s.commands);

  return (
    <>
      <button type="button" className="debug-toggle" onClick={() => setOpen((o) => !o)}>
        Commands ({commands.length})
      </button>
      {open && (
        <aside className="debug-drawer">
          <div className="debug-head">
            <span className="debug-title">Commands</span>
            <Button size="sm" variant="ghost" onClick={() => setOpen(false)}>
              Close
            </Button>
          </div>
          <div className="debug-actions">
            <Button
              size="sm"
              variant="secondary"
              onClick={() => void sendCommand("demo.reset", {})}
            >
              Send demo.reset
            </Button>
            <Button
              size="sm"
              variant="secondary"
              onClick={() => void sendCommand("action.approve", { action_id: "act_hold_1003" })}
            >
              Send action.approve act_hold_1003
            </Button>
          </div>
          <div className="debug-list">
            {commands.length === 0 ? (
              <div className="debug-empty">No commands sent yet.</div>
            ) : (
              [...commands].reverse().map((c) => <CommandRow key={c.id} cmd={c} />)
            )}
          </div>
        </aside>
      )}
    </>
  );
}
