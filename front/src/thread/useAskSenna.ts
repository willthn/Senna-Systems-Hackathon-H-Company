// Questions typed in the composer. Real mode: POST {BACK_URL}/api/question {question} ->
// {answer}. Simulated mode: a fixed answer built from the current procedure, no network.
// The answers are not part of the back's State, so the exchanges are kept in sessionStorage,
// keyed by incident id, to survive a reload; they are cleared when the demo is reset.
import { useCallback, useEffect, useRef, useState } from "react";
import type { Procedure, Ts } from "@contrat/types";
import { BACK_URL, MODE, useCockpit, type CockpitState } from "../bus";

export interface Exchange {
  id: number;
  question: string;
  askedAt: Ts;
  answer: string | null; // null while waiting
  reference?: string | null; // where in the procedure the answer comes from
  answeredAt: Ts | null;
  error: boolean;
}

const SIMULATED_DELAY_MS = 700;
const TIMEOUT_MS = 15000;

function simulatedAnswer(procedure: Procedure | null): string {
  if (!procedure) {
    return "No procedure is active yet. I will propose one as soon as the incident call ends.";
  }
  const rule = procedure.steps.find((s) => /^never\b/i.test(s));
  return rule
    ? `Per the procedure “${procedure.title}”: ${rule.charAt(0).toLowerCase()}${rule.slice(1)}.`
    : `Per the procedure “${procedure.title}”: ${procedure.summary}`;
}

async function askBack(question: string): Promise<{ answer: string; reference: string | null }> {
  const res = await fetch(`${BACK_URL}/api/question`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
    signal: AbortSignal.timeout(TIMEOUT_MS),
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  const body: unknown = await res.json();
  const answer = (body as { answer?: unknown }).answer;
  if (typeof answer !== "string" || answer.length === 0) throw new Error("empty answer");
  const reference = (body as { reference?: unknown }).reference;
  return { answer, reference: typeof reference === "string" ? reference : null };
}

const STORAGE_PREFIX = "senna.ask.";
const NO_INCIDENT_KEY = `${STORAGE_PREFIX}no-incident`;
const RELOADED_TEXT = "No answer: the page was reloaded before Senna replied. Ask again.";

function storageKey(incidentId: string | null): string {
  return incidentId === null ? NO_INCIDENT_KEY : `${STORAGE_PREFIX}${incidentId}`;
}

function load(key: string): Exchange[] {
  try {
    const raw = sessionStorage.getItem(key);
    const list: unknown = raw ? JSON.parse(raw) : [];
    if (!Array.isArray(list)) return [];
    // A question still waiting when the page was reloaded will never get its answer.
    return (list as Exchange[]).map((x) =>
      x.answer === null ? { ...x, answer: RELOADED_TEXT, answeredAt: x.askedAt, error: true } : x,
    );
  } catch {
    return [];
  }
}

function save(key: string, list: Exchange[]): void {
  try {
    if (list.length === 0) sessionStorage.removeItem(key);
    else sessionStorage.setItem(key, JSON.stringify(list));
  } catch {
    // storage full or blocked: the exchanges just won't survive a reload
  }
}

function clearAll(): void {
  try {
    for (let i = sessionStorage.length - 1; i >= 0; i -= 1) {
      const key = sessionStorage.key(i);
      if (key?.startsWith(STORAGE_PREFIX)) sessionStorage.removeItem(key);
    }
  } catch {
    // nothing to clear
  }
}

/** demo.reset: the back broadcasts a state.full with no incident (real mode), or the simulator
 *  empties the store (simulated mode). The first state.full after a page load is not a reset. */
function wasReset(s: CockpitState, prev: CockpitState): boolean {
  if (s.events === prev.events || prev.events.length === 0 || s.state.incident !== null) return false;
  return s.events.length === 0 || (s.events.length === 1 && s.events[0].type === "state.full");
}

function maxId(list: Exchange[]): number {
  return list.reduce((m, x) => Math.max(m, x.id), 0);
}

export function useAskSenna(clock: () => Ts, procedure: Procedure | null) {
  const incidentId = useCockpit((s) => s.state.incident?.incident_id ?? null);
  // The list and the key it is saved under change together, so a list is never saved under
  // another incident's key.
  const [stored, setStored] = useState(() => {
    const key = storageKey(incidentId);
    return { key, list: load(key) };
  });
  const exchanges = stored.list;
  const nextId = useRef(maxId(stored.list) + 1);
  const setExchanges = useCallback(
    (update: (xs: Exchange[]) => Exchange[]) => setStored((s) => ({ ...s, list: update(s.list) })),
    [],
  );

  useEffect(() => save(stored.key, stored.list), [stored]);

  // The incident appeared (or changed): switch to its key. Questions asked before the incident
  // was detected move under it.
  useEffect(() => {
    const key = storageKey(incidentId);
    setStored((s) => {
      if (s.key === key) return s;
      let list = load(key);
      if (s.key === NO_INCIDENT_KEY && incidentId !== null) {
        list = [...s.list, ...list];
        save(NO_INCIDENT_KEY, []);
      }
      nextId.current = Math.max(nextId.current, maxId(list) + 1);
      return { key, list };
    });
  }, [incidentId]);

  useEffect(
    () =>
      useCockpit.subscribe((s, prev) => {
        if (!wasReset(s, prev)) return;
        clearAll();
        setStored({ key: NO_INCIDENT_KEY, list: [] });
      }),
    [],
  );

  const ask = useCallback(
    (raw: string) => {
      const question = raw.trim();
      if (!question) return;
      const id = nextId.current++;
      setExchanges((xs) => [
        ...xs,
        { id, question, askedAt: clock(), answer: null, answeredAt: null, error: false },
      ]);
      const settle = (answer: string, error: boolean, reference: string | null = null) =>
        setExchanges((xs) =>
          xs.map((x) => (x.id === id ? { ...x, answer, reference, answeredAt: clock(), error } : x)),
        );

      if (MODE === "simulated") {
        const answer = simulatedAnswer(procedure);
        setTimeout(() => settle(answer, false), SIMULATED_DELAY_MS);
        return;
      }
      askBack(question)
        .then((r) => settle(r.answer, false, r.reference))
        .catch((err: unknown) => {
          const message = err instanceof Error ? err.message : String(err);
          console.warn("[thread] /api/question failed:", message);
          settle(`I could not reach the procedures right now (${message}). Try again in a moment.`, true);
        });
    },
    [clock, procedure, setExchanges],
  );

  return { exchanges, ask };
}
