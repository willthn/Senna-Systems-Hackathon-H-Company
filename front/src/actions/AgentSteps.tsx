import { useState } from "react";
import { Icon, StepList, type StepItem } from "../ui";

const VISIBLE_WHEN_LIVE = 3;

export interface AgentStepsProps {
  steps: string[];
  /** Agent still working: last step spins and the latest few stay visible. */
  live: boolean;
}

/** Agent steps, Claude-Code style: latest few while live, a collapsed "N steps" otherwise. */
export function AgentSteps({ steps, live }: AgentStepsProps) {
  const [expanded, setExpanded] = useState(false);
  if (steps.length === 0) return null;

  const items: StepItem[] = steps.map((label, i) => ({
    label,
    state: live && i === steps.length - 1 ? "current" : "done",
  }));

  if (!live) {
    return (
      <div className="a4-steps">
        <button type="button" className="steps-collapsed a4-steps-toggle" onClick={() => setExpanded((x) => !x)}>
          <Icon name={expanded ? "chevronDown" : "chevronRight"} size={13} /> {steps.length}{" "}
          {steps.length === 1 ? "step" : "steps"}
        </button>
        {expanded && <StepList items={items} />}
      </div>
    );
  }

  const hidden = expanded ? 0 : Math.max(0, items.length - VISIBLE_WHEN_LIVE);
  return (
    <div className="a4-steps">
      {items.length > VISIBLE_WHEN_LIVE && (
        <button type="button" className="steps-earlier a4-steps-toggle" onClick={() => setExpanded((x) => !x)}>
          {expanded ? "Hide earlier steps" : `+${hidden} earlier ${hidden === 1 ? "step" : "steps"}`}
        </button>
      )}
      <StepList items={items.slice(hidden)} />
    </div>
  );
}
