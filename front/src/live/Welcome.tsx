// Welcome screen: shown in the middle of the workspace while there is no incident and nothing started.
// "Start the demo" behaves as the old small button did (POST /api/demo/start, "Starting…", Retry on error).
import { Button, SennaLogo } from "../ui";
import { markGuideOpened, useGuideOpened } from "../guide/guideRead";
import { startDemo, useDemo } from "./demo";
import "./welcome.css";

export function Welcome() {
  const status = useDemo((s) => s.status);
  const error = useDemo((s) => s.error);
  const busy = status === "starting" || status === "started";
  const guideSeen = useGuideOpened();
  return (
    <section className="welcome" aria-labelledby="welcome-title">
      <div className="welcome-inner">
        <SennaLogo size={56} className="welcome-logo" />
        <h1 id="welcome-title" className="welcome-title">Welcome to Senna Systems</h1>
        <p className="welcome-text">
          Senna is an AI copilot for public-transport control centres. When a driver calls, Senna suggests what to do and AI agents operate your control-centre tools, while you keep every decision.
        </p>
        <a
          className="welcome-link"
          href="/guide"
          target="_blank"
          rel="noopener"
          onClick={() => markGuideOpened()}
        >
          Read the demo guide (opens in a new tab) {guideSeen ? "✓" : "↗"}
        </a>
        <p id="welcome-hint" className={`welcome-hint${guideSeen ? " welcome-hint-ok" : ""}`}>
          {guideSeen
            ? "Guide opened. You can start the demo."
            : "Please read the guide first: it explains each step. The demo starts once you have opened it."}
        </p>
        <Button variant="primary" size="md" className="welcome-btn" disabled={busy || !guideSeen} aria-describedby="welcome-hint" onClick={() => void startDemo()}>
          {busy ? "Starting…" : status === "error" ? "Retry" : "Start the demo"}
        </Button>
        {status === "error" && (
          <div className="welcome-error" role="alert">
            {error || "The demo could not start."}
          </div>
        )}
      </div>
    </section>
  );
}
