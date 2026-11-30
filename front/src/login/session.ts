// Back-side login of the hosted build. The back protects its API only when DEMO_LOGIN_EMAIL and
// DEMO_LOGIN_PASSWORD are set: then GET /api/me answers {signedIn} and POST /api/login sets the session
// cookie. Without those variables (local development) /api/me does not exist and the login page keeps
// checking its local hash.
import { BACK_URL } from "../bus/config";

export type BackLogin = "ok" | "wrong" | "limited" | "error";

/** null: the back does not protect its API (route absent or back unreachable). */
export async function backSession(): Promise<{ signedIn: boolean } | null> {
  try {
    const res = await fetch(`${BACK_URL}/api/me`, { credentials: "include", cache: "no-store" });
    if (!res.ok) return null;
    const body = (await res.json()) as { signedIn?: unknown };
    return typeof body.signedIn === "boolean" ? { signedIn: body.signedIn } : null;
  } catch {
    return null;
  }
}

export async function backLogin(email: string, password: string): Promise<BackLogin> {
  try {
    const res = await fetch(`${BACK_URL}/api/login`, {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email: email.trim(), password }),
    });
    if (res.ok) return "ok";
    if (res.status === 429) return "limited";
    return res.status === 401 ? "wrong" : "error";
  } catch {
    return "error";
  }
}

/** A 401 from the back (cookie expired) or a WebSocket closed with 4401 sends the cockpit back to the login page. */
export function installUnauthorizedGuard(expired: () => void): void {
  window.addEventListener("senna:unauthorized", expired);
  const nativeFetch = window.fetch.bind(window);
  window.fetch = async (input, init) => {
    const res = await nativeFetch(input, init);
    if (res.status === 401) {
      const url = new URL(typeof input === "string" ? input : input instanceof URL ? input.href : input.url, window.location.href);
      if (url.origin === new URL(BACK_URL).origin && url.pathname.startsWith("/api/") && url.pathname !== "/api/login") expired();
    }
    return res;
  };
}
