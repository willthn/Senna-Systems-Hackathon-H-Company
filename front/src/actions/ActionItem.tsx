import { useState } from "react";
import type { Action, ActionStatus, ConfirmationRequested } from "@contrat/types";
import { sendCommand } from "../bus";
import { ActionCard, Button, Icon, Row, TaskRow, actionStatusToTask } from "../ui";
import { AgentSteps } from "./AgentSteps";
import { FieldList } from "./FieldList";
import {
  TARGET_LABEL,
  TARGET_PLACE,
  formatDuration,
  tsSeconds,
  type ActionTiming,
} from "./labels";

export interface ActionItemProps {
  action: Action;
  confirmation: ConfirmationRequested | undefined;
  timing: ActionTiming | undefined;
  clock: string | null;
}

function elapsed(timing: ActionTiming | undefined, clock: string | null): string | null {
  if (!timing?.start) return null;
  const end = timing.end ?? clock;
  if (!end) return null;
  return formatDuration(tsSeconds(end) - tsSeconds(timing.start));
}

function verifiedMeta(a: Action, took: string | null): string {
  const place = TARGET_PLACE[a.target];
  const parts: string[] = [];
  if (a.mode === "fallback") parts.push("Executed in fallback");
  if (a.verified === true) parts.push(a.mode === "fallback" ? `verified in ${place}` : `Verified in ${place}`);
  else if (a.verified === false) parts.push(`Not verified in ${place}`);
  else if (parts.length === 0) parts.push("Done, not verified");
  if (took) parts.push(took);
  return parts.join(" · ");
}

export function ActionItem({ action, confirmation, timing, clock }: ActionItemProps) {
  const a = action;
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<Record<string, string>>({});
  // Local echo of edits: the back has no "fields updated" event, so keep what was sent.
  const [edited, setEdited] = useState<Record<string, string>>({});
  // Status at the moment a command was sent: buttons stay disabled until it changes.
  const [sentAt, setSentAt] = useState<ActionStatus | null>(null);
  const busy = sentAt === a.status;

  const fields = { ...a.fields, ...edited };
  const target = TARGET_LABEL[a.target];
  const status = actionStatusToTask(a.status);
  const took = elapsed(timing, clock);
  const isCall = a.target === "call";

  const send = (fn: () => Promise<void>) => {
    setSentAt(a.status);
    void fn();
  };
  const approve = () => send(() => sendCommand("action.approve", { action_id: a.id }));
  const reject = () => send(() => sendCommand("action.reject", { action_id: a.id }));
  const stop = () => send(() => sendCommand("action.stop", { action_id: a.id }));
  const confirmClick = (approved: boolean) =>
    send(() => sendCommand("action.confirm_click", { action_id: a.id, approved }));

  const startEdit = () => {
    setDraft(fields);
    setEditing(true);
  };
  const saveEdit = () => {
    const changed = Object.fromEntries(Object.entries(draft).filter(([k, v]) => fields[k] !== v));
    if (Object.keys(changed).length > 0) {
      void sendCommand("action.edit", { action_id: a.id, fields: changed });
      setEdited((prev) => ({ ...prev, ...changed }));
    }
    setEditing(false);
  };

  const viewAgent =
    a.live_url !== null ? (
      <Button
        variant="ghost"
        size="sm"
        icon={<Icon name="externalLink" size={13} />}
        onClick={() => window.open(a.live_url ?? undefined, `agent_${a.id}`, "noopener,width=1280,height=820")}
      >
        View agent
      </Button>
    ) : null;

  switch (a.status) {
    // ------------------------------------------------------------ settled rows
    case "done":
      return <Row status="done" title={a.title} meta={verifiedMeta(a, took)} right={<span className="a4-target-chip">{target}</span>} />;

    case "rejected":
      return <TaskRow status="stopped" title={a.title} meta="Rejected by the regulator" right={<span className="a4-target-chip">{target}</span>} />;

    case "stopped":
      return (
        <TaskRow
          status="stopped"
          title={a.title}
          meta={`Stopped${took ? ` after ${took}` : ""}${a.steps.length ? ` · ${a.steps.length} steps` : ""}`}
          right={<span className="a4-target-chip">{target}</span>}
        />
      );

    // ----------------------------------------------------------------- proposed
    case "proposed":
      return (
        <ActionCard
          target={target}
          title={a.title}
          reason={a.reason}
          status={status}
          meta={Object.keys(edited).length > 0 ? "Edited" : undefined}
          footer={
            editing ? (
              <>
                <Button variant="primary" size="sm" onClick={saveEdit}>Save fields</Button>
                <Button variant="ghost" size="sm" onClick={() => setEditing(false)}>Cancel</Button>
              </>
            ) : (
              <>
                <Button variant="primary" size="sm" onClick={approve} disabled={busy}>
                  {busy ? "Approving…" : "Approve"}
                </Button>
                <Button variant="secondary" size="sm" onClick={startEdit} disabled={busy}>
                  Inspect &amp; edit
                </Button>
                <Button variant="ghost" size="sm" onClick={reject} disabled={busy}>Reject</Button>
              </>
            )
          }
        >
          {editing ? (
            <div className="a4-edit">
              {Object.entries(draft).map(([k, v]) => (
                <label key={k} className="a4-edit-row">
                  <span className="kv-key">{k}</span>
                  {v.length > 48 ? (
                    <textarea
                      className="a4-input a4-textarea"
                      value={v}
                      rows={3}
                      onChange={(e) => setDraft((d) => ({ ...d, [k]: e.target.value }))}
                    />
                  ) : (
                    <input
                      className="a4-input"
                      value={v}
                      onChange={(e) => setDraft((d) => ({ ...d, [k]: e.target.value }))}
                    />
                  )}
                </label>
              ))}
              <details className="a4-instruction">
                <summary>Agent instruction</summary>
                <p>{a.instruction}</p>
              </details>
            </div>
          ) : Object.keys(fields).length > 0 ? (
            <FieldList fields={fields} maxRows={3} onMore={startEdit} />
          ) : undefined}
        </ActionCard>
      );

    // --------------------------------------------------- approved / running
    case "approved":
    case "running": {
      const fallback = a.mode === "fallback";
      const meta = a.status === "approved"
        ? "Starting…"
        : `${fallback ? "Fallback" : isCall ? "Calling" : "Agent"}${took ? ` · ${took}` : ""}`;
      return (
        <ActionCard
          target={target}
          title={a.title}
          reason={a.reason}
          status={status}
          meta={meta}
          footer={
            <>
              {viewAgent}
              <Button variant="secondary" size="sm" onClick={stop} disabled={busy}>
                {busy ? "Stopping…" : isCall ? "Stop call" : "Stop agent"}
              </Button>
            </>
          }
        >
          {a.steps.length > 0 ? (
            <AgentSteps steps={a.steps} live />
          ) : (
            <div className="a4-note">
              {fallback
                ? `Executing directly through the ${target} API (fallback)`
                : isCall
                  ? "Senna is on the call"
                  : a.status === "approved"
                    ? "Opening an agent session…"
                    : "Waiting for the first agent step…"}
            </div>
          )}
        </ActionCard>
      );
    }

    // ------------------------------------------------- awaiting confirmation
    case "awaiting_confirmation":
      return (
        <ActionCard target={target} title={a.title} reason={a.reason} status={status} meta={took ? `Waiting · ${took}` : "Waiting"}>
          <AgentSteps steps={a.steps} live={false} />
          <div className="confirm-box a4-confirm">
            <div className="confirm-label">The agent filled in:</div>
            {confirmation ? (
              <FieldList fields={confirmation.fields} />
            ) : (
              <FieldList fields={fields} />
            )}
            {confirmation?.summary && <div className="a4-confirm-summary">{confirmation.summary}</div>}
            <div className="confirm-question">Confirm the final click?</div>
            <div className="action-buttons a4-confirm-buttons">
              <Button variant="primary" size="sm" onClick={() => confirmClick(true)} disabled={busy}>Yes</Button>
              <Button variant="secondary" size="sm" onClick={() => confirmClick(false)} disabled={busy}>No</Button>
              <span className="a4-spacer" />
              {viewAgent}
            </div>
          </div>
        </ActionCard>
      );

    // ------------------------------------------------------------------ failed
    case "failed":
      return (
        <ActionCard
          target={target}
          title={a.title}
          reason={a.reason}
          status={status}
          meta={took ? `Failed · ${took}` : "Failed"}
          footer={viewAgent ?? undefined}
        >
          <div className="a4-note a4-note-danger">
            {a.verified === false
              ? `The agent could not complete it: not found in ${TARGET_PLACE[a.target]}.`
              : "The agent could not complete it."}
          </div>
          <AgentSteps steps={a.steps} live={false} />
        </ActionCard>
      );

    default: {
      const exhaustive: never = a.status;
      return exhaustive;
    }
  }
}
