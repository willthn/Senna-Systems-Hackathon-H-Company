import { create } from "zustand";
import type {
  CommandType,
  Event as SennaEvent,
  Ts,
} from "@contrat/types";
import { MODE } from "./config";
import { initialCockpit, reduce } from "./reducer";
import type { CockpitState } from "./reducer";

export type { CockpitState } from "./reducer";
export { initialCockpit };

export const useCockpit = create<
  CockpitState & { dispatch(e: SennaEvent): void; reset(): void }
>()((set) => ({
  ...initialCockpit,
  dispatch: (e) => set((s) => reduce(s, e)),
  reset: () => set(initialCockpit),
}));

export type BackStatus =
  | "simulated"
  | "connecting"
  | "connected"
  | "reconnecting"
  | "offline";

export type LegacyStatus = "unknown" | "up" | "down" | "simulated";

export type SimStatus = "idle" | "playing" | "paused" | "ended";

export interface SimState {
  status: SimStatus;
  index: number;
  total: number;
  speed: 1 | 2 | 4;
  nextTs: Ts | null;
}

export interface CommandLogEntry {
  id: number;
  at: string;
  type: CommandType;
  data: unknown;
  result: "simulated" | "pending" | "ok" | "error";
  error?: string;
}

export interface BusStatusState {
  mode: "real" | "simulated";
  back: BackStatus;
  legacy: { saeiv: LegacyStatus; siv: LegacyStatus; main_courante: LegacyStatus };
  sim: SimState;
  commands: CommandLogEntry[];
}

const simulated = MODE === "simulated";
const legacyValue: LegacyStatus = simulated ? "simulated" : "unknown";

export const useBusStatus = create<BusStatusState>()(() => ({
  mode: MODE,
  back: simulated ? "simulated" : "connecting",
  legacy: {
    saeiv: legacyValue,
    siv: legacyValue,
    main_courante: legacyValue,
  },
  sim: { status: "idle", index: 0, total: 0, speed: 1, nextTs: null },
  commands: [],
}));
