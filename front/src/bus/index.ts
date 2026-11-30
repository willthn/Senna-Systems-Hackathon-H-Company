import { MODE } from "./config";
import { startSocket } from "./socket";
import { startSimulator } from "./simulator";

export { BACK_URL, MODE, WS_URL } from "./config";
export type { Mode } from "./config";
export {
  initialCockpit,
  useBusStatus,
  useCockpit,
} from "./store";
export type {
  BackStatus,
  BusStatusState,
  CockpitState,
  CommandLogEntry,
  LegacyStatus,
  SimState,
  SimStatus,
} from "./store";
export { sendCommand } from "./commands";
export { PANEL_EVENTS } from "./routing";
export { next, pause, play, reset, setSpeed } from "./simulator";
export { startSocket } from "./socket";
export { startSimulator } from "./simulator";

export function startBus(): void {
  if (MODE === "real") {
    startSocket();
  } else {
    startSimulator();
  }
}
