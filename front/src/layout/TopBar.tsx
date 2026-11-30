import { useBusStatus, useCockpit, type BackStatus, type LegacyStatus } from "../bus";
import { AppHeader, Badge, StatusPill, type DotTone } from "../ui";

const BACK_DOT: Record<BackStatus, DotTone> = {
  simulated: "info",
  connecting: "warn",
  connected: "ok",
  reconnecting: "warn",
  offline: "danger",
};

const LEGACY_DOT: Record<LegacyStatus, DotTone> = {
  unknown: "idle",
  up: "ok",
  down: "danger",
  simulated: "info",
};

const BACK_LABEL: Record<BackStatus, string> = {
  simulated: "Simulated",
  connecting: "Connecting",
  connected: "Connected",
  reconnecting: "Reconnecting",
  offline: "Offline",
};

const LEGACY_LABEL: Record<LegacyStatus, string> = {
  unknown: "Unknown",
  up: "Up",
  down: "Down",
  simulated: "Simulated",
};

export function TopBar() {
  const clock = useCockpit((s) => s.clock);
  const mode = useBusStatus((s) => s.mode);
  const back = useBusStatus((s) => s.back);
  const legacy = useBusStatus((s) => s.legacy);

  return (
    <AppHeader
      subtitle="Emirates - Tram"
      left={
        <Badge tone={mode === "simulated" ? "accent" : "ok"}>
          {mode === "simulated" ? "Simulated" : "Live"}
        </Badge>
      }
      right={
        <>
          <span className="clock">{clock ?? "--:--:--"}</span>
          <StatusPill name="Back" value={BACK_LABEL[back]} tone={BACK_DOT[back]} />
          <StatusPill name="SAEIV" value={LEGACY_LABEL[legacy.saeiv]} tone={LEGACY_DOT[legacy.saeiv]} />
          <StatusPill name="SIV" value={LEGACY_LABEL[legacy.siv]} tone={LEGACY_DOT[legacy.siv]} />
          <StatusPill
            name="Main courante"
            value={LEGACY_LABEL[legacy.main_courante]}
            tone={LEGACY_DOT[legacy.main_courante]}
          />
        </>
      }
    />
  );
}
