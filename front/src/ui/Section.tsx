import type { ReactNode } from "react";

export interface SectionProps {
  title: string;
  meta?: ReactNode;
  children?: ReactNode;
  className?: string;
}

export function Section({ title, meta, children, className }: SectionProps) {
  return (
    <section className={["section", className].filter(Boolean).join(" ")}>
      <header className="section-head">
        <span className="section-title">{title}</span>
        <span className="section-right">
          {meta !== undefined && <span className="section-meta">{meta}</span>}
        </span>
      </header>
      {children !== undefined && <div className="section-body">{children}</div>}
    </section>
  );
}
