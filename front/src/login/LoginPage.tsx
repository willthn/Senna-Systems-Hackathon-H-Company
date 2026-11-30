import { useEffect, useState, type FormEvent } from "react";
import logoUrl from "../assets/senna-logo.svg";
import { backLogin, backSession } from "./session";
import { sha256Hex } from "./sha256";
import { TransitGrid } from "./TransitGrid";
import "./login.css";

// Demo gate for the presentation, NOT real security: the check runs in the browser.
// The accepted pair is not written anywhere in the code: only the SHA-256 of
// "<email>\n<password>" is kept, and the typed pair is hashed and compared to it.
// Ask the team for the demo credentials.
const DEMO_HASH = "ef4a7d4eadd7ead2843f80975b752ed0756afd6f1a1383bfe97fa4b9eb4d8dd3";
const STORAGE_KEY = "senna.signedIn";
const WRONG = "Wrong email or password";

export function isSignedIn(): boolean {
  try {
    return window.sessionStorage.getItem(STORAGE_KEY) === "1";
  } catch {
    return false;
  }
}

function rememberSignedIn(): void {
  try {
    window.sessionStorage.setItem(STORAGE_KEY, "1");
  } catch {
    // Storage blocked (private mode, sandbox): the user just signs in again after a reload.
  }
}

/** Clears the flag and reloads, so the bus and the store restart from the login page. */
export function signOut(): void {
  try {
    window.sessionStorage.removeItem(STORAGE_KEY);
  } catch {
    // Storage blocked: nothing was stored, the reload is enough.
  }
  window.location.reload();
}

export interface LoginPageProps {
  onSignedIn: () => void;
}

export function LoginPage({ onSignedIn }: LoginPageProps) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);

  // Hosted build: the back may already hold a valid session cookie (new tab, reload within 12 h).
  useEffect(() => {
    void backSession().then((session) => {
      if (session?.signedIn) {
        rememberSignedIn();
        onSignedIn();
      }
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once, on mount
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if ((await backSession()) !== null) {
      // The back protects its API: it decides, and sets the session cookie.
      const result = await backLogin(email, password);
      if (result === "ok") {
        rememberSignedIn();
        onSignedIn();
      } else {
        setError(
          result === "limited"
            ? "Too many attempts, try again in a minute"
            : result === "error"
              ? "Sign-in is unavailable, try again"
              : WRONG,
        );
      }
    } else if (sha256Hex(`${email.trim()}\n${password}`) === DEMO_HASH) {
      // No protection on the back (local development): the local check, as before.
      rememberSignedIn();
      onSignedIn();
    } else {
      setError(WRONG);
    }
  }

  return (
    <div className="login">
      <div className="login-side">
        <div className="login-column">
          <img className="login-logo" src={logoUrl} alt="Senna" width={220} />
          <form className="login-form" onSubmit={submit} noValidate aria-label="Sign in">
            {/* Floating labels: inside the field when empty, up on the border on focus or once filled. */}
            <div className={email ? "login-field is-filled" : "login-field"}>
              <label htmlFor="login-email">Email</label>
              <input
                id="login-email"
                type="email"
                autoComplete="username"
                value={email}
                onChange={(e) => {
                  setEmail(e.target.value);
                  setError(null);
                }}
              />
            </div>
            <div className={password ? "login-field is-filled" : "login-field"}>
              <label htmlFor="login-password">Password</label>
              <input
                id="login-password"
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={(e) => {
                  setPassword(e.target.value);
                  setError(null);
                }}
              />
            </div>
            {error && (
              <p className="login-error" role="alert">
                {error}
              </p>
            )}
            <button className="login-submit" type="submit">
              Sign in
            </button>
          </form>
        </div>
      </div>
      <div className="login-visual">
        <TransitGrid />
      </div>
    </div>
  );
}
