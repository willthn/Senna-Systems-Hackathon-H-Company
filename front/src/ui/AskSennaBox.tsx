import { Composer } from "./Composer";
import { Icon } from "./icons";

export type AskSennaState = "empty" | "thinking" | "answered" | "error";

export interface AskSennaBoxProps {
  state?: AskSennaState;
  value?: string;
  onChange?: (value: string) => void;
  onSubmit?: (value: string) => void;
  placeholder?: string;
  className?: string;
}

/** Input at the bottom of the thread to ask Senna what the procedure says. */
export function AskSennaBox({ state = "empty", value, onChange, onSubmit, placeholder = "Ask Senna what the procedure says…", className }: AskSennaBoxProps) {
  return (
    <div className={["ask", `ask-${state}`, className].filter(Boolean).join(" ")}>
      <Composer
        placeholder={placeholder}
        value={value}
        onChange={onChange}
        onSubmit={onSubmit}
        left={<Icon name="plus" size={16} />}
        disabled={state === "thinking"}
      />
      <div className="ask-status" aria-live="polite">
        {state === "empty" && <span>Try “what if the tram is full?”</span>}
        {state === "thinking" && (
          <span>Senna is thinking…</span>
        )}
        {state === "answered" && <span>Answered. Ask another question any time.</span>}
        {state === "error" && <span className="ask-fail">Senna could not answer. Try again.</span>}
      </div>
    </div>
  );
}
