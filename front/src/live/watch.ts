import type { Action } from "@contrat/types";

/** "Watch agent": the agent's page on the H platform, in its own window. Undefined without a URL. */
export const watchAgent = (a: Action) =>
  a.live_url !== null
    ? () => window.open(a.live_url ?? undefined, `agent_${a.id}`, "noopener,width=1280,height=820")
    : undefined;
