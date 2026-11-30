const env = import.meta.env;

export type Mode = "real" | "simulated";

export const MODE: Mode = env.VITE_MODE === "real" ? "real" : "simulated";

// VITE_BACK_URL: the back's address. Empty or "same-origin" = the page's own origin (the hosted build,
// where the back serves the cockpit: https page -> https API and wss WebSocket). Unset = local back.
const configured: string | undefined = env.VITE_BACK_URL;
const sameOrigin = configured === "" || configured === "same-origin";

export const BACK_URL: string = sameOrigin ? window.location.origin : (configured ?? "http://localhost:8000");

export const WS_URL: string = (() => {
  const url = new URL(BACK_URL);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  url.pathname = "/ws";
  url.search = "";
  url.hash = "";
  return url.toString();
})();
