import type { ActionStatus } from "@contrat/types";

export type TaskStatus =
  | "idle"
  | "pending"
  | "running"
  | "awaiting"
  | "done"
  | "failed"
  | "stopped";

export function actionStatusToTask(status: ActionStatus): TaskStatus {
  switch (status) {
    case "proposed":
      return "pending";
    case "approved":
    case "running":
      return "running";
    case "awaiting_confirmation":
      return "awaiting";
    case "done":
      return "done";
    case "failed":
      return "failed";
    case "rejected":
    case "stopped":
      return "stopped";
    default: {
      const exhaustive: never = status;
      return exhaustive;
    }
  }
}
