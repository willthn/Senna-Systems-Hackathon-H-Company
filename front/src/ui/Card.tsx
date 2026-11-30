import type { ReactNode } from "react";

export interface CardProps {
  title?: ReactNode;
  actions?: ReactNode;
  children?: ReactNode;
  padding?: boolean;
  className?: string;
}

export function Card({ title, actions, children, padding = true, className }: CardProps) {
  const hasHeader = title !== undefined || actions !== undefined;
  return (
    <section className={["card", className].filter(Boolean).join(" ")}>
      {hasHeader && (
        <header className="card-header">
          {title !== undefined && <div className="card-title">{title}</div>}
          {actions !== undefined && <div className="card-actions">{actions}</div>}
        </header>
      )}
      <div className={padding ? "card-body" : "card-body card-body-flush"}>{children}</div>
    </section>
  );
}
