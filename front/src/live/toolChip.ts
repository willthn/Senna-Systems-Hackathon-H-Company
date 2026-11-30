// The short label of a tool in the thread's rows, the validation bar and the flying chip: SAEIV, SIV, MC, Call.
// The full name stays in the tooltip / aria-label.
import type { ActionTarget } from "@contrat/types";
import { TARGET_LABEL } from "../actions/labels";

const SHORT: Partial<Record<ActionTarget, string>> = { main_courante: "MC" };

export const chipLabel = (t: ActionTarget): string => SHORT[t] ?? TARGET_LABEL[t];
export const chipTitle = (t: ActionTarget): string => TARGET_LABEL[t];
