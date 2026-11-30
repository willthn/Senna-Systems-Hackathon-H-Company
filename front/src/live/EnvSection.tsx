// A titled block of the Environment column. `slot` marks its body for the centre, which animates things
// from the thread into it (data-env-slot): the body always exists, empty or not.
import type { ReactNode } from "react";

export interface EnvSectionProps {
  title: string;
  meta?: ReactNode;
  slot?: "procedure" | "context";
  children?: ReactNode;
}

export function EnvSection({ title, meta, slot, children }: EnvSectionProps) {
  return (
    <section className="env-section" aria-label={title}>
      <header className="env-section-head">
        <span>{title}</span>
        {meta !== undefined && <span className="env-section-meta">{meta}</span>}
      </header>
      <div className="env-section-body" {...(slot ? { "data-env-slot": slot } : {})}>
        {children}
      </div>
    </section>
  );
}

/** The discreet line shown in a section until there is something to put in it. */
export function EnvEmpty({ children }: { children: ReactNode }) {
  return <p className="env-empty">{children}</p>;
}
