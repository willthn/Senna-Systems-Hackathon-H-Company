// Settings of the live cockpit: one "Account" section with the sign-out button.
import { signOut } from "../login/LoginPage";
import { Button } from "../ui";

export function SettingsPage() {
  return (
    <div className="lsettings">
      <div className="lsettings-inner">
        <h1 className="lsettings-title">Settings</h1>

        <h2 className="lsettings-section">Account</h2>
        <div className="lsettings-card">
          <span className="lsettings-avatar" aria-hidden="true">D</span>
          <div className="lsettings-who">
            <div className="lsettings-name">Demo account</div>
            <div className="lsettings-sub">Signed in to Senna</div>
          </div>
          <Button variant="secondary" onClick={signOut}>
            Sign out
          </Button>
        </div>
      </div>
    </div>
  );
}
