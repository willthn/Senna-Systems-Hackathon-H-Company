import { Button } from "./Button";

export interface StartDemoCardProps {
  state: "idle" | "starting" | "error";
  /** Short reason, shown with the Retry button. */
  error?: string | null;
  onStart?: () => void;
}

/** The empty state's call to action: one prominent button to start the demo. */
export function StartDemoCard({ state, error, onStart }: StartDemoCardProps) {
  return (
    <div className="startdemo">
      <Button variant="primary" size="md" className="startdemo-btn" disabled={state === "starting"} onClick={onStart}>
        {state === "starting" ? "Starting…" : state === "error" ? "Retry" : "Start the demo"}
      </Button>
      {state === "error" && (
        <div className="startdemo-error" role="alert">
          {error || "The demo could not start."}
        </div>
      )}
    </div>
  );
}
