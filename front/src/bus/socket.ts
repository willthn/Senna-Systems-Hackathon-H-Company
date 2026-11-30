import type { Event as SennaEvent } from "@contrat/types";
import { WS_URL } from "./config";
import { useBusStatus, useCockpit, type BackStatus, type LegacyStatus } from "./store";

const BASE_DELAY_MS = 1000;
const MAX_DELAY_MS = 5000;
const OFFLINE_AFTER_FAILURES = 3;

export function startSocket(): () => void {
  let ws: WebSocket | null = null;
  let stopped = false;
  let failures = 0;
  let everConnected = false;
  let timer: ReturnType<typeof setTimeout> | null = null;

  const setBack = (back: BackStatus) => useBusStatus.setState({ back });

  function scheduleReconnect() {
    const delay = Math.min(MAX_DELAY_MS, BASE_DELAY_MS * 2 ** failures);
    failures += 1;
    setBack(
      everConnected
        ? "reconnecting"
        : failures >= OFFLINE_AFTER_FAILURES
          ? "offline"
          : "connecting",
    );
    timer = setTimeout(connect, delay);
  }

  function connect() {
    if (stopped) return;
    ws = new WebSocket(WS_URL);

    ws.onopen = () => {
      failures = 0;
      everConnected = true;
      setBack("connected");
    };

    ws.onmessage = (msg) => {
      if (typeof msg.data !== "string") {
        console.warn("[bus] non-text WebSocket message skipped");
        return;
      }
      let parsed: unknown;
      try {
        parsed = JSON.parse(msg.data);
      } catch {
        console.warn("[bus] unparseable WebSocket message skipped:", msg.data);
        return;
      }
      if (
        typeof parsed !== "object" ||
        parsed === null ||
        typeof (parsed as { type?: unknown }).type !== "string"
      ) {
        console.warn("[bus] WebSocket message without type skipped:", msg.data);
        return;
      }
      const event = parsed as SennaEvent;
      useCockpit.getState().dispatch(event);
      if (event.type === "decors.status") {
        const up = (h: { ok: boolean }): LegacyStatus => (h.ok ? "up" : "down");
        useBusStatus.setState({
          legacy: {
            saeiv: up(event.data.saeiv),
            siv: up(event.data.siv),
            main_courante: up(event.data.main_courante),
          },
        });
      }
    };

    ws.onclose = (event) => {
      ws = null;
      // 4401: the hosted back refused the session cookie (expired): back to the login page.
      if (event.code === 4401) window.dispatchEvent(new Event("senna:unauthorized"));
      if (!stopped) scheduleReconnect();
    };

    ws.onerror = () => {
      ws?.close();
    };
  }

  connect();

  return () => {
    stopped = true;
    if (timer !== null) clearTimeout(timer);
    ws?.close();
  };
}
