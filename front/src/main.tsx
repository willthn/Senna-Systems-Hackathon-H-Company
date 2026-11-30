import "@fontsource/dm-sans/400.css";
import "@fontsource/dm-sans/500.css";
import "@fontsource/dm-sans/600.css";
import "@fontsource/dm-sans/700.css";
import { StrictMode, useState } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { startBus } from "./bus";
import { MockCockpit } from "./mock/MockCockpit";
import { Gallery } from "./ui/Gallery";
import { LoginPage, isSignedIn, signOut } from "./login/LoginPage";
import { installUnauthorizedGuard } from "./login/session";
import { SoundLab } from "./call/SoundLab";
import { GuidePage } from "./guide/GuidePage";
import { usePath } from "./route";
import { applyTheme } from "./theme";
import "./ui/ui.css";
import "./ui/cards.css";
import "./ui/agentdock.css";
import "./ui/alerts.css";

applyTheme();
installUnauthorizedGuard(() => {
  if (isSignedIn()) signOut();
}); // hosted build: an expired session cookie sends the cockpit back to the login page

const params = new URLSearchParams(window.location.search);
const gallery = params.has("gallery");
const mock = params.has("mock");
// Dev page: listen to the ringtones and alarms and pick one (no login, no bus).
const sounds = params.has("sounds");

// The bus starts only once signed in, so the simulated replay (and ?seek=) begins with the cockpit.
let busStarted = false;
function startCockpit() {
  if (!busStarted && !gallery && !mock && !sounds) {
    busStarted = true;
    startBus();
  }
}

if (isSignedIn()) startCockpit();

// Demo login gate: shows LoginPage until signed in (flag kept in sessionStorage).
function Root() {
  const [signedIn, setSignedIn] = useState(isSignedIn);
  const path = usePath();
  if (sounds) return <SoundLab />;
  // The demo guide is public: it does not go through the login gate.
  if (path === "/guide") return <GuidePage />;
  if (!signedIn) {
    return (
      <LoginPage
        onSignedIn={() => {
          startCockpit();
          setSignedIn(true);
        }}
      />
    );
  }
  return gallery ? <Gallery /> : mock ? <MockCockpit /> : <App />;
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Root />
  </StrictMode>,
);
