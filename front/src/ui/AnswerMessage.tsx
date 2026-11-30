import { Button } from "./Button";

export type AnswerMessageState = "thinking" | "answered" | "error";

export interface AnswerMessageProps {
  state: AnswerMessageState;
  answer?: string;
  /** Where the answer comes from in the procedure ("Tram broken down on the line, step 7"). */
  reference?: string;
  time?: string;
  errorText?: string;
  onRetry?: () => void;
  className?: string;
}

/** Senna's answer to a question typed in the thread, with the procedure section it relies on. */
export function AnswerMessage({ state, answer, reference, time, errorText, onRetry, className }: AnswerMessageProps) {
  return (
    <div className={["answer", `answer-${state}`, className].filter(Boolean).join(" ")}>
      <div className="message-meta">
        <span className="message-author">Senna</span>
        {time !== undefined && <span className="message-time">{time}</span>}
      </div>
      {state === "thinking" && (
        <div className="answer-wait">
          <span>Looking in the procedures…</span>
        </div>
      )}
      {state === "answered" && (
        <>
          <div className="message-text">{answer}</div>
          {reference !== undefined && (
            <div className="answer-ref">
              <span className="answer-ref-label">Procedure</span>
              <span>{reference}</span>
            </div>
          )}
        </>
      )}
      {state === "error" && (
        <div className="answer-fail">
          <span>{errorText ?? "I could not reach the procedures right now."}</span>
          {onRetry !== undefined && (
            <Button variant="ghost" size="sm" onClick={onRetry}>Try again</Button>
          )}
        </div>
      )}
    </div>
  );
}
