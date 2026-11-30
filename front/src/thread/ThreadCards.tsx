import { useState } from "react";
import type { Block, Incident, LinkupContext, Procedure } from "@contrat/types";
import { sendCommand } from "../bus";
import { Badge, Button, Card, CheckItem, Field, KeyValue, StepList, type StepItem } from "../ui";

// ------------------------------------------------------------------- incident

export function IncidentCard({ incident }: { incident: Incident }) {
  return (
    <Card>
      <div className="th-incident">
        <div className="th-card-title">{incident.title}</div>
        <div className="th-incident-fields">
          <Field label="Vehicle" value={incident.vehicle} />
          <Field label="Location" value={incident.location} />
          <Field label="Time" value={incident.time} />
        </div>
        <p className="th-muted">{incident.summary}</p>
      </div>
    </Card>
  );
}

// ------------------------------------------------------------------ procedure

export interface QuestionView {
  label: string;
  checked: boolean;
  hint?: string;
}

export interface ProcedureCardProps {
  procedure: Procedure;
  questions: QuestionView[];
  onToggleQuestion: (index: number) => void;
  steps: StepItem[];
}

export function ProcedureCard({ procedure, questions, onToggleQuestion, steps }: ProcedureCardProps) {
  const [sent, setSent] = useState<"confirm" | "change" | null>(null);
  const confirmed = procedure.status === "confirmed";
  const asked = questions.filter((q) => q.checked).length;
  const done = steps.filter((s) => s.state === "done").length;

  const send = (kind: "confirm" | "change") => {
    setSent(kind);
    void sendCommand(kind === "confirm" ? "procedure.confirm" : "procedure.change", {
      procedure_id: procedure.procedure_id,
    });
  };

  return (
    <Card className="th-proc">
      <div className="th-proc-head">
        <span className="th-card-title">{procedure.title}</span>
        {confirmed ? <Badge tone="ok">Confirmed</Badge> : <Badge tone="warn">To confirm</Badge>}
      </div>
      <p className="th-muted">{procedure.summary}</p>

      <div className="th-subhead">
        <span>Questions to ask</span>
        <span className="th-subhead-meta">
          {asked} of {questions.length}
        </span>
      </div>
      <div className="th-questions">
        {questions.map((q, i) => (
          <CheckItem
            key={i}
            checked={q.checked}
            label={q.label}
            hint={q.hint}
            onToggle={() => onToggleQuestion(i)}
          />
        ))}
      </div>

      <div className="th-subhead">
        <span>Steps</span>
        <span className="th-subhead-meta">
          {done} of {steps.length} done
        </span>
      </div>
      <StepList items={steps} />

      {!confirmed && (
        <div className="th-proc-footer">
          <Button variant="primary" size="md" disabled={sent !== null} onClick={() => send("confirm")}>
            Confirm procedure
          </Button>
          <Button variant="secondary" size="md" disabled={sent !== null} onClick={() => send("change")}>
            Change procedure
          </Button>
          {sent !== null && (
            <span className="th-faint">
              {sent === "confirm" ? "Confirmation sent…" : "Asking for another procedure…"}
            </span>
          )}
        </div>
      )}
    </Card>
  );
}

// --------------------------------------------------------------------- linkup
// Linkup was dropped in contract v1.1 (context.linkup is no longer emitted); this card only
// renders if such an event ever arrives.

export function LinkupCard({ linkup }: { linkup: LinkupContext }) {
  return (
    <Card padding={false}>
      <div className="th-linkup-title">{linkup.title}</div>
      <div className="th-routes">
        {linkup.routes.map((r, i) => (
          <div key={i} className="th-route">
            <Badge tone="neutral" className="th-route-line">
              {r.line}
            </Badge>
            <span className="th-route-stops">
              {r.from_stop} <span className="th-faint">→</span> {r.to_stop}
            </span>
            <span className="th-route-advice">{r.advice}</span>
          </div>
        ))}
      </div>
      {linkup.sources.length > 0 && (
        <div className="th-sources">
          {linkup.sources.map((s) => (
            <a key={s.url} className="th-source" href={s.url} target="_blank" rel="noreferrer">
              {s.title}
            </a>
          ))}
        </div>
      )}
    </Card>
  );
}

// ---------------------------------------------------------------------- block

export function BlockCard({ block }: { block: Block }) {
  const active = block.status === "active";
  return (
    <Card className={active ? "th-block th-block-active" : "th-block"}>
      <div className="th-proc-head">
        <span className="th-card-title">{block.title}</span>
        {active ? <Badge tone="danger">Active</Badge> : <Badge tone="neutral">Resolved</Badge>}
      </div>
      <p className="th-muted">{block.explanation}</p>
      <KeyValue
        className="th-block-kv"
        fields={{
          Vehicle: block.vehicle,
          "Occupied section": block.section,
          [`Order (${block.source === "radio" ? "radio" : "SAEIV"})`]: block.order,
        }}
      />
    </Card>
  );
}
