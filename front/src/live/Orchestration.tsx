// The small orchestration schematic of one agent: a vertical flow of round nodes on a line, with the
// moments that need the regulator branching off to the side ("Confirmed by you"). Fed by Action.steps and
// the action's status. `OrchestrationMini` is the one-line version for a collapsed block.
import type { CSSProperties } from "react";
import type { Action } from "@contrat/types";
import { Spinner } from "../ui";
import { flowOf, type FlowNode } from "./plainSteps";

function Node({ node, index }: { node: FlowNode; index: number }) {
  return (
    <li className={`or-node or-${node.kind} or-${node.state}`} style={{ "--i": index } as CSSProperties}>
      <span className="or-dot" aria-hidden="true">
        {node.state === "now" && node.kind === "step" && <Spinner size={9} />}
      </span>
      <span className="or-label">{node.label}</span>
      {node.meta && <span className="or-meta">{node.meta}</span>}
    </li>
  );
}

export function Orchestration({ action }: { action: Action }) {
  const nodes = flowOf(action);
  return (
    <ol className="or-flow" aria-label="How the agent's steps link together">
      {nodes.map((n, i) => (
        <Node key={n.key} node={n} index={i} />
      ))}
    </ol>
  );
}

/** Dots on a line and the current step: "● ● ● ○  Fill in the form". */
export function OrchestrationMini({ action }: { action: Action }) {
  const nodes = flowOf(action);
  const now = [...nodes].reverse().find((n) => n.state === "now") ?? nodes.filter((n) => n.state === "done").pop() ?? nodes[0];
  return (
    <div className="or-mini" aria-label={`Now: ${now.label}`}>
      <span className="or-mini-dots" aria-hidden="true">
        {nodes.map((n) => (
          <span key={n.key} className={`or-mini-dot or-${n.kind} or-${n.state}`} />
        ))}
      </span>
      <span className="or-mini-label">{now.label}</span>
    </div>
  );
}
