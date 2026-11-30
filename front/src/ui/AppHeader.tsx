import type { ReactNode } from "react";
import { SennaLogo } from "./SennaLogo";

export interface AppHeaderProps {
  subtitle?: string;
  left?: ReactNode;
  right?: ReactNode;
  className?: string;
}

export function AppHeader({ subtitle, left, right, className }: AppHeaderProps) {
  return (
    <header className={["appheader", className].filter(Boolean).join(" ")}>
      <div className="appheader-brand">
        <span className="appheader-mark">
          <SennaLogo size={26} />
        </span>
        <span className="appheader-name">Senna</span>
        {subtitle !== undefined && (
          <>
            <span className="appheader-sep" />
            <span className="appheader-subtitle">{subtitle}</span>
          </>
        )}
        {left}
      </div>
      {right !== undefined && <div className="appheader-right">{right}</div>}
    </header>
  );
}
