import { signOut } from "../login/LoginPage";
import { Button } from "./Button";
import type { DotTone } from "./StatusDot";
import { StatusDot } from "./StatusDot";

export interface ConnectionItem {
  name: string;
  description?: string;
  value: string;
  tone: DotTone;
}

export interface SettingsViewProps {
  title?: string;
  summary: { label: string; tone: DotTone };
  connections: ConnectionItem[];
  session?: Record<string, string>;
  className?: string;
}

/** Very simple settings page: one line per connection, one summary line on top. */
export function SettingsView({ title = "Settings", summary, connections, session, className }: SettingsViewProps) {
  return (
    <div className={["settings", className].filter(Boolean).join(" ")}>
      <div className="settings-inner">
        <h1 className="settings-title">{title}</h1>

        <div className="settings-summary">
          <StatusDot tone={summary.tone} />
          <span>{summary.label}</span>
        </div>

        <h2 className="settings-section">Connections</h2>
        <ul className="settings-list">
          {connections.map((c) => (
            <li key={c.name} className="settings-item">
              <StatusDot tone={c.tone} />
              <span className="settings-name">{c.name}</span>
              {c.description !== undefined && <span className="settings-desc">{c.description}</span>}
              <span className="settings-value">{c.value}</span>
            </li>
          ))}
        </ul>

        {session !== undefined && (
          <>
            <h2 className="settings-section">Session</h2>
            <ul className="settings-list">
              {Object.entries(session).map(([k, v]) => (
                <li key={k} className="settings-item">
                  <span className="settings-name">{k}</span>
                  <span className="settings-value">{v}</span>
                </li>
              ))}
            </ul>
          </>
        )}

        <h2 className="settings-section">Account</h2>
        <div className="settings-item">
          <span className="settings-name">Demo account</span>
          <Button className="settings-value" size="sm" onClick={signOut}>
            Sign out
          </Button>
        </div>
      </div>
    </div>
  );
}
