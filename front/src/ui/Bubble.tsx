import type { ReactNode } from "react";

export type BubbleSpeaker = "driver" | "supervisor" | "controller" | "senna";

export interface BubbleProps {
  speaker: BubbleSpeaker;
  label?: string;
  showLabel?: boolean;
  live?: boolean;
  children?: ReactNode;
}

const LABELS: Record<BubbleSpeaker, string> = {
  driver: "Driver",
  supervisor: "Supervisor",
  controller: "Control",
  senna: "Senna",
};

export function Bubble({ speaker, label, showLabel = false, live = false, children }: BubbleProps) {
  const isController = speaker === "controller";
  const labelText = label ?? LABELS[speaker];
  return (
    <div className={`bubble-row ${isController ? "bubble-row-right" : "bubble-row-left"}`}>
      <div className="bubble-col">
        {showLabel && <div className={`bubble-label bubble-label-${speaker}`}>{labelText}</div>}
        <div className={`bubble bubble-${speaker} ${live ? "bubble-live" : ""}`}>
          {children}
          {live && <span className="bubble-caret" aria-hidden="true" />}
        </div>
        {live && <div className="bubble-live-tag">Live</div>}
      </div>
    </div>
  );
}
