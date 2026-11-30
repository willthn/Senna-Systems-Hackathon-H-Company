import { useState } from "react";
import type { Action } from "@contrat/types";
import { ActionCard } from "./ActionCard";
import { Button } from "./Button";
import { KeyValue } from "./KeyValue";
import { TARGET_LABEL } from "./labels";

export interface ActionProposalCardProps {
  action: Action;
  /** A command was sent and the answer is awaited. */
  busy?: boolean;
  /** Start with the fields open for editing. */
  defaultEditing?: boolean;
  /** Fields shown before "+N more" (they all show while editing). */
  maxFields?: number;
  onApprove?: () => void;
  onReject?: () => void;
  /** Only the fields that changed, keyed by their legacy label. */
  onEdit?: (fields: Record<string, string>) => void;
  className?: string;
}

/** An action Senna proposes: what the agent will do, why, and the fields it will fill in. */
export function ActionProposalCard({ action, busy = false, defaultEditing = false, maxFields = 3, onApprove, onReject, onEdit, className }: ActionProposalCardProps) {
  const [editing, setEditing] = useState(defaultEditing);
  const [draft, setDraft] = useState<Record<string, string>>(action.fields);
  const [edited, setEdited] = useState<Record<string, string>>({});
  const fields = { ...action.fields, ...edited };

  const startEdit = () => {
    setDraft(fields);
    setEditing(true);
  };
  const save = () => {
    const changed = Object.fromEntries(Object.entries(draft).filter(([k, v]) => fields[k] !== v));
    if (Object.keys(changed).length > 0) {
      onEdit?.(changed);
      setEdited((e) => ({ ...e, ...changed }));
    }
    setEditing(false);
  };

  return (
    <ActionCard
      className={className}
      target={TARGET_LABEL[action.target]}
      title={action.title}
      reason={action.reason}
      status="pending"
      meta={Object.keys(edited).length > 0 ? "Edited" : undefined}
      footer={
        editing ? (
          <>
            <Button variant="primary" size="sm" onClick={save}>Save fields</Button>
            <Button variant="ghost" size="sm" onClick={() => setEditing(false)}>Cancel</Button>
          </>
        ) : (
          <>
            <Button variant="primary" size="sm" onClick={onApprove} disabled={busy}>
              {busy ? "Approving…" : "Approve"}
            </Button>
            <Button variant="secondary" size="sm" onClick={startEdit} disabled={busy}>Inspect &amp; edit</Button>
            <Button variant="ghost" size="sm" onClick={onReject} disabled={busy}>Reject</Button>
          </>
        )
      }
    >
      {editing ? (
        <div className="apc-edit">
          {Object.entries(draft).map(([k, v]) => (
            <label key={k} className="apc-edit-row">
              <span className="kv-key">{k}</span>
              <input className="apc-input" value={v} onChange={(e) => setDraft((d) => ({ ...d, [k]: e.target.value }))} />
            </label>
          ))}
          <details className="apc-instruction">
            <summary>Agent instruction</summary>
            <p>{action.instruction}</p>
          </details>
        </div>
      ) : (
        Object.keys(fields).length > 0 && (
          <>
            <KeyValue fields={Object.fromEntries(Object.entries(fields).slice(0, maxFields))} />
            {Object.keys(fields).length > maxFields && (
              <button type="button" className="apc-more" onClick={startEdit}>
                +{Object.keys(fields).length - maxFields} more fields
              </button>
            )}
          </>
        )
      )}
    </ActionCard>
  );
}

export interface ActionProposalListProps {
  actions: Action[];
  busy?: boolean;
  onApproveAll?: () => void;
  onApprove?: (actionId: string) => void;
  onReject?: (actionId: string) => void;
  onEdit?: (actionId: string, fields: Record<string, string>) => void;
  className?: string;
}

/** The proposed actions with "Approve all" above the list. */
export function ActionProposalList({ actions, busy, onApproveAll, onApprove, onReject, onEdit, className }: ActionProposalListProps) {
  return (
    <div className={["apl", className].filter(Boolean).join(" ")}>
      <div className="apl-head">
        <span className="apl-title">Proposed actions <span className="apl-count num">{actions.length}</span></span>
        <Button variant="primary" size="sm" onClick={onApproveAll} disabled={busy || actions.length === 0}>
          Approve all
        </Button>
      </div>
      {actions.map((a) => (
        <ActionProposalCard
          key={a.id}
          action={a}
          busy={busy}
          onApprove={() => onApprove?.(a.id)}
          onReject={() => onReject?.(a.id)}
          onEdit={(f) => onEdit?.(a.id, f)}
        />
      ))}
    </div>
  );
}
