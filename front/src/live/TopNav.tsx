// Top menu: the Senna logo on the left, the demo controls and settings on the right. Nothing else.
import type { ReactNode } from "react";
import sennaLogo from "./senna-logo.svg";

export interface TopNavProps {
  settingsActive: boolean;
  onSettings: () => void;
  /** Extra controls on the right, before Settings (sound, restart). */
  extra?: ReactNode;
}

/** Settings icon: three sliders (shape from Lucide "sliders-horizontal", ISC licence). */
function SettingsIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" aria-hidden="true">
      <line x1="21" x2="14" y1="4" y2="4" />
      <line x1="10" x2="3" y1="4" y2="4" />
      <line x1="21" x2="12" y1="12" y2="12" />
      <line x1="8" x2="3" y1="12" y2="12" />
      <line x1="21" x2="16" y1="20" y2="20" />
      <line x1="12" x2="3" y1="20" y2="20" />
      <line x1="14" x2="14" y1="2" y2="6" />
      <line x1="8" x2="8" y1="10" y2="14" />
      <line x1="16" x2="16" y1="18" y2="22" />
    </svg>
  );
}

export function TopNav({ settingsActive, onSettings, extra }: TopNavProps) {
  return (
    <header className="topnav">
      <img className="topnav-brand" src={sennaLogo} alt="Senna" />
      <div className="topnav-right">
        {extra}
        <button
          type="button"
          className={`topnav-btn${settingsActive ? " topnav-btn-on" : ""}`}
          title="Settings"
          aria-label="Settings"
          aria-current={settingsActive ? "page" : undefined}
          onClick={onSettings}
        >
          <SettingsIcon />
        </button>
      </div>
    </header>
  );
}
