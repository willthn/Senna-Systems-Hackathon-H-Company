import { useMemo } from "react";
import { sendCommand, useBusStatus, useCockpit, type LegacyStatus } from "../bus";
import { Button, Icon, Section, StatusDot, type DotTone } from "../ui";
import { RecapCard } from "../recap/RecapCard";
import { ActionItem } from "./ActionItem";
import { actionTimings, isActive, sortActions } from "./labels";
import "./actions.css";

const LEGACY_DOT: Record<LegacyStatus, DotTone> = {
  unknown: "idle",
  up: "ok",
  down: "danger",
  simulated: "info",
};
const LEGACY_LABEL: Record<LegacyStatus, string> = {
  unknown: "Unknown",
  up: "Connected",
  down: "Down",
  simulated: "Simulated",
};

export function ActionsPanel() {
  const actions = useCockpit((s) => s.state.actions);
  const recap = useCockpit((s) => s.state.recap);
  const confirmations = useCockpit((s) => s.confirmations);
  const events = useCockpit((s) => s.events);
  const clock = useCockpit((s) => s.clock);
  const legacy = useBusStatus((s) => s.legacy);

  const timings = useMemo(() => actionTimings(events), [events]);
  const sorted = useMemo(() => sortActions(actions), [actions]);
  const done = actions.filter((a) => a.status === "done").length;
  const active = actions.filter(isActive);
  const awaiting = active.filter((a) => a.status === "awaiting_confirmation").length;

  const takeBackControl = () => {
    for (const a of active) void sendCommand("action.stop", { action_id: a.id });
  };

  return (
    <div className="a4-col">
      {active.length > 0 && (
        <div className="a4-control">
          <span className="a4-control-text">
            <span className="a4-control-count">{active.length}</span>{" "}
            {active.length === 1 ? "agent" : "agents"} working
            {awaiting > 0 && <span className="a4-control-awaiting"> · {awaiting} waiting for you</span>}
          </span>
          <Button variant="secondary" size="sm" icon={<Icon name="stop" size={12} />} onClick={takeBackControl}>
            Take back control
          </Button>
        </div>
      )}

      {recap && (
        <Section title="Recap">
          <RecapCard recap={recap} />
        </Section>
      )}

      <Section title="Actions" meta={actions.length > 0 ? `${done} of ${actions.length} done` : undefined}>
        {actions.length === 0 ? (
          <div className="a4-empty">
            No actions yet. Senna proposes them once the procedure is confirmed.
          </div>
        ) : (
          sorted.map((a) => (
            <ActionItem
              key={a.id}
              action={a}
              confirmation={confirmations[a.id]}
              timing={timings[a.id]}
              clock={clock}
            />
          ))
        )}
      </Section>

      <Section title="Legacy systems">
        {(
          [
            ["SAEIV", legacy.saeiv],
            ["SIV", legacy.siv],
            ["Main courante", legacy.main_courante],
          ] as const
        ).map(([name, st]) => (
          <div key={name} className="legacy-row">
            <StatusDot tone={LEGACY_DOT[st]} />
            <span className="legacy-name">{name}</span>
            <span className="legacy-value">{LEGACY_LABEL[st]}</span>
          </div>
        ))}
      </Section>
    </div>
  );
}
