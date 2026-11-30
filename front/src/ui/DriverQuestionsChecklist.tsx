export interface DriverQuestion {
  question: string;
  answered: boolean;
  /** The answer picked out of the call, shown next to the question ("80 passengers"). */
  answer?: string;
}

export interface DriverQuestionsChecklistProps {
  questions: DriverQuestion[];
  className?: string;
}

/** Questions to ask the driver. They tick themselves as the answers come in. */
export function DriverQuestionsChecklist({ questions, className }: DriverQuestionsChecklistProps) {
  const done = questions.filter((q) => q.answered).length;
  const next = questions.findIndex((q) => !q.answered);
  return (
    <section className={["dq", className].filter(Boolean).join(" ")}>
      <div className="dq-head">
        <span>Questions to ask</span>
        <span className="dq-count num">{done} of {questions.length}</span>
      </div>
      <ul className="dq-list">
        {questions.map((q, i) => (
          <li key={i} className={["dq-item", q.answered ? "dq-done" : "dq-open", i === next ? "dq-next" : ""].filter(Boolean).join(" ")}>
            <span className="dq-box" aria-hidden="true"></span>
            <span className="dq-question">{q.question}</span>
            {q.answered && q.answer !== undefined && <span className="dq-answer">{q.answer}</span>}
          </li>
        ))}
      </ul>
    </section>
  );
}
