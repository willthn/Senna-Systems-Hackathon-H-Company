import type { CommandMap, CommandType } from "@contrat/types";
import { BACK_URL, MODE } from "./config";
import { reset as resetSimulation } from "./simulator";
import { useBusStatus, type CommandLogEntry } from "./store";

let nextCommandId = 1;

function wallTime(): string {
  return new Date().toTimeString().slice(0, 8);
}

export async function sendCommand<K extends CommandType>(
  type: K,
  data: CommandMap[K],
): Promise<void> {
  const id = nextCommandId;
  nextCommandId += 1;

  const entry: CommandLogEntry = { id, at: wallTime(), type, data, result: "pending" };
  useBusStatus.setState((s) => ({ commands: [...s.commands, entry] }));

  const update = (patch: Partial<CommandLogEntry>) => {
    useBusStatus.setState((s) => ({
      commands: s.commands.map((c) => (c.id === id ? { ...c, ...patch } : c)),
    }));
  };

  if (MODE === "simulated") {
    console.info("[command]", type, data);
    if (type === "demo.reset") resetSimulation();
    update({ result: "simulated" });
    return;
  }

  try {
    const res = await fetch(`${BACK_URL}/api/command`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ type, data }),
    });
    if (!res.ok) {
      throw new Error(`HTTP ${res.status}${res.statusText ? ` ${res.statusText}` : ""}`);
    }
    update({ result: "ok" });
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err);
    console.error(`[command] ${type} failed:`, message);
    update({ result: "error", error: message });
  }
}
