// The wording of a validation card, written by us, not by the H agent. One pre-written template per kind of
// action (SAEIV hold / partial terminus / cancel an order, SIV passenger message, main courante log), filled with
// the STRUCTURED fields the agent sends with `request_confirmation` (keyed by the tool's French label: "Rame",
// "Arrêt", "Durée (mn)", "Ligne"...). Missing field -> the sentence loses that part, it never shows a hole; an
// unknown kind -> the generic template (the action's own title). The agent's free sentence never reaches the
// question: it only survives, trimmed, as "Agent's note" in the details.
import type { Action } from "@contrat/types";

export type ConfirmKind = "hold" | "terminus" | "cancel" | "message" | "log" | "broadcast" | "generic";

export interface ConfirmRow {
  label: string;
  value: string;
}

export interface ConfirmView {
  kind: ConfirmKind;
  /** One short sentence, ends with "?". */
  question: string;
  /** One line under it. */
  sub: string;
  /** The detail table (label / value). */
  rows: ConfirmRow[];
  /** The agent's own sentence, trimmed, for the details only. */
  note?: string;
}

type Fields = Record<string, string>;
type Subject = Pick<Action, "id" | "target" | "title">;

const clip = (t: string, max: number) => (t.length <= max ? t : `${t.slice(0, max - 1).trimEnd()}…`);
const norm = (s: string) => s.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

/** Value of the first field whose label starts with / contains one of `keys` (accent and case blind). */
function pick(f: Fields, ...keys: string[]): string {
  const entries = Object.entries(f);
  for (const k of keys) {
    const hit = entries.find(([label]) => norm(label) === norm(k)) ?? entries.find(([label]) => norm(label).startsWith(norm(k)));
    if (hit && hit[1].trim() !== "") return hit[1].trim();
  }
  return "";
}

/** "GOD - Godrans Les Halles" -> "Godrans Les Halles"; "1003 - T204" -> "1003". */
const stopName = (v: string) => v.replace(/^[A-Z]{2,5} - (?=\p{Lu})/u, "").trim();
const tramNumber = (v: string) => v.replace(/\s*-\s*[A-Z]\d+$/, "").trim();
const tramCode = (v: string) => /\b([A-Z]\d+)$/.exec(v)?.[1] ?? "";

function minutes(v: string): string {
  const n = Number.parseInt(v, 10);
  if (!Number.isFinite(n)) return v;
  return `${n} ${n === 1 ? "minute" : "minutes"}`;
}

const SUPPORTS: Record<string, string> = {
  "BIV TRAM": "the stop screens",
  "BIV TFT": "the stop screens",
  "BIV LCD": "the stop screens",
  "BIV WEB": "the web",
  "VEH TFT": "the on-board displays",
  "VEH TTS": "the on-board displays",
  "Sono. Station": "the station speakers",
  Externes: "the outside displays",
};

function mediaPhrase(supports: string): string {
  const names = supports
    .split(",")
    .map((s) => SUPPORTS[s.trim()])
    .filter((s): s is string => Boolean(s));
  const uniq = [...new Set(names)];
  if (uniq.length === 0) return "";
  if (uniq.length === 1) return uniq[0];
  return `${uniq.slice(0, -1).join(", ")} and ${uniq[uniq.length - 1]}`;
}

/** Which template: by the fields first (so it works without the action), then by the action's id / target. */
export function kindOf(a: Partial<Subject> | undefined, f: Fields, summary = ""): ConfirmKind {
  const labels = Object.keys(f).map(norm);
  const has = (re: RegExp) => labels.some((l) => re.test(l));
  if (has(/^rame$/) && has(/^arret/)) return "hold";
  if (has(/terminus partiel/)) return "terminus";
  if (has(/^ordre$/)) return "cancel";
  if (has(/^supports?$|^message$/)) return "message";
  // An event number means the event is already saved: what is left to click is the group broadcast.
  if (has(/^categorie principale$|^intitule$/)) return eventNumber(f, summary) ? "broadcast" : "log";
  const id = a?.id ?? "";
  const title = a?.title ?? "";
  if (id.startsWith("act_hold_") || (a?.target === "saeiv" && /\bhold\b/i.test(title))) return "hold";
  if (id.startsWith("act_partial_terminus") || /partial termin/i.test(title)) return "terminus";
  if (id.startsWith("act_cancel") || (a?.target === "saeiv" && /\bcancel/i.test(title))) return "cancel";
  if (a?.target === "siv") return "message";
  if (a?.target === "main_courante") {
    // After the save the card is about the group broadcast (the event number is known).
    return eventNumber(f, summary) || has(/diffusion|broadcast/) ? "broadcast" : "log";
  }
  return "generic";
}

/** The main courante event number, from a field ("Évènement": "505800") or, as a last resort, the agent's sentence. */
function eventNumber(f: Fields, summary: string): string {
  const fromField = pick(f, "Évènement", "Evenement", "N° évènement", "Numéro", "n°");
  const m = /(\d{4,})/.exec(fromField) ?? /n°\s*(\d{4,})/i.exec(summary);
  return m ? m[1] : "";
}

const SENNA_FILLED = (place: string) => `Senna filled the ${place}. One click sends it.`;

function holdView(f: Fields): Omit<ConfirmView, "kind" | "note"> {
  const rame = pick(f, "Rame");
  const stop = stopName(pick(f, "Arrêt"));
  const duration = pick(f, "Durée (mn)", "Durée", "Duree");
  const tram = tramNumber(rame);
  const q = [`Hold ${tram ? `tram ${tram}` : "the tram"}`, stop && `at ${stop}`, duration && `for ${minutes(duration)}`].filter(Boolean).join(" ");
  const code = tramCode(rame);
  return {
    question: `${q}?`,
    sub: SENNA_FILLED("SAEIV order form"),
    rows: [
      rame && { label: "Tram", value: code ? `${tram} (${code})` : tram },
      stop && { label: "Stop", value: pick(f, "Arrêt").includes(" - ") ? `${stop} (${pick(f, "Arrêt").split(" - ")[0]})` : stop },
      duration && { label: "Duration", value: minutes(duration) },
    ].filter(Boolean) as ConfirmRow[],
  };
}

function terminusView(f: Fields): Omit<ConfirmView, "kind" | "note"> {
  const line = pick(f, "Ligne");
  const stops = Object.entries(f)
    .filter(([k]) => /terminus partiel/i.test(norm(k)))
    .map(([k, v]) => {
      const dir = /\((?:[A-Z] - )?(Aller|Retour)\)/i.exec(k)?.[1];
      return { dir: dir ? dir.charAt(0).toUpperCase() + dir.slice(1).toLowerCase() : "", name: stopName(v), raw: v };
    })
    .filter((s) => s.name !== "");
  const names = stops.map((s) => s.name);
  const where = names.length === 0 ? "" : names.length === 1 ? names[0] : `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
  const q = [`Set the partial terminus`, where && `at ${where}`, line && `on line ${line}`].filter(Boolean).join(" ");
  const only = stops.length === 1 && stops[0].dir ? stops[0].dir : "";
  return {
    question: `${q}?`,
    sub: only ? `${only} direction. ${SENNA_FILLED("SAEIV order form")}` : SENNA_FILLED("SAEIV order form"),
    rows: [
      line && { label: "Line", value: line },
      ...stops.map((s) => ({ label: s.dir ? `Terminus, ${s.dir.toLowerCase()}` : "Terminus", value: s.raw.includes(" - ") ? `${s.name} (${s.raw.split(" - ")[0]})` : s.name })),
    ].filter(Boolean) as ConfirmRow[],
  };
}

function cancelView(f: Fields): Omit<ConfirmView, "kind" | "note"> {
  const order = pick(f, "Ordre");
  const time = /^(\d{1,2}:\d{2})\b/.exec(order)?.[1] ?? "";
  const tram = /\b(\d{3,4})\b/.exec(order.replace(/^\d{1,2}:\d{2}/, ""))?.[1] ?? "";
  return {
    question: `Cancel the pass order given to ${tram ? `tram ${tram}` : "the tram"}?`,
    sub: time ? `The ${time} order is removed from the SAEIV. One click does it.` : "The order is removed from the SAEIV. One click does it.",
    rows: [
      tram && { label: "Tram", value: tram },
      time && { label: "Order time", value: time },
      order && { label: "Order", value: order },
    ].filter(Boolean) as ConfirmRow[],
  };
}

function messageView(f: Fields): Omit<ConfirmView, "kind" | "note"> {
  const line = pick(f, "Ligne");
  const supports = pick(f, "Supports", "Support");
  const media = mediaPhrase(supports);
  const stations = pick(f, "Bornes");
  const whole = stations.replace(/^Toute la ligne\s*/i, "Whole line ");
  return {
    question: line ? `Send this message to passengers on line ${line}?` : "Send this message to passengers?",
    sub: media ? `Shown on ${media}.` : "Shown to passengers as soon as it is sent.",
    rows: [
      line && { label: "Line", value: line },
      supports && { label: "Shown on", value: media ? `${media[0].toUpperCase()}${media.slice(1)} (${supports})` : supports },
      stations && { label: "Stations", value: whole },
      pick(f, "Message") && { label: "Message", value: pick(f, "Message") },
    ].filter(Boolean) as ConfirmRow[],
  };
}

function logView(f: Fields): Omit<ConfirmView, "kind" | "note"> {
  const dash = (a: string, b: string) => [a, b].filter(Boolean).join(" › ");
  const loss = [pick(f, "Mesure"), pick(f, "Type de mesure")].filter(Boolean).join(" ");
  const diffusion = pick(f, "DIFFUSION GROUPE", "Diffusion groupe");
  return {
    question: "Log this incident in the main courante?",
    sub: "Senna filled the event form. One click saves it.",
    rows: [
      pick(f, "Catégorie principale") && { label: "Category", value: dash(pick(f, "Catégorie principale"), pick(f, "Catégorie détaillée")) },
      pick(f, "Intitulé") && { label: "Title", value: pick(f, "Intitulé") },
      pick(f, "Parc") && { label: "Tram", value: pick(f, "Parc") },
      pick(f, "Type de non-réalisation") && { label: "Not run", value: dash(pick(f, "Type de non-réalisation"), pick(f, "Sous-type de non-réalisation")) },
      loss && { label: "Loss", value: loss },
      diffusion && { label: "Group broadcast", value: /^(oui|on|true|1)$/i.test(diffusion) ? "On" : diffusion },
    ].filter(Boolean) as ConfirmRow[],
  };
}

function broadcastView(f: Fields, summary: string): Omit<ConfirmView, "kind" | "note"> {
  const n = eventNumber(f, summary);
  return {
    question: n ? `Send the group broadcast for event n° ${n}?` : "Send the group broadcast for this event?",
    sub: n ? `Event n° ${n} is saved. One click notifies the groups.` : "The event is saved. One click notifies the groups.",
    rows: [
      n && { label: "Event n°", value: n },
      pick(f, "DIFFUSION GROUPE", "Diffusion groupe") && {
        label: "Group broadcast",
        value: /^(oui|on|true|1)$/i.test(pick(f, "DIFFUSION GROUPE", "Diffusion groupe")) ? "On" : pick(f, "DIFFUSION GROUPE", "Diffusion groupe"),
      },
    ].filter(Boolean) as ConfirmRow[],
  };
}

/** Label -> row for the fields a template did not use, so nothing the agent filled is hidden. */
const USED: Record<ConfirmKind, RegExp> = {
  hold: /^(rame|arret|duree)/,
  terminus: /^(ligne|arret de terminus partiel)/,
  cancel: /^ordre$/,
  message: /^(ligne|supports?|bornes|message)$/,
  log: /^(categorie principale|categorie detaillee|intitule|parc|type de non-realisation|sous-type de non-realisation|mesure|type de mesure|diffusion groupe)$/,
  broadcast: /^(evenement|evenement n°|n°|numero|diffusion groupe)/,
  generic: /^$/,
};

/** Question, sub-text and detail table of a validation, from the structured fields. */
export function confirmView(action: Partial<Subject> | undefined, fields: Fields, summary = ""): ConfirmView {
  const f = fields ?? {};
  const kind = kindOf(action, f, summary);
  let base: Omit<ConfirmView, "kind" | "note">;
  switch (kind) {
    case "hold":
      base = holdView(f);
      break;
    case "terminus":
      base = terminusView(f);
      break;
    case "cancel":
      base = cancelView(f);
      break;
    case "message":
      base = messageView(f);
      break;
    case "log":
      base = logView(f);
      break;
    case "broadcast":
      base = broadcastView(f, summary);
      break;
    default: {
      const title = (action?.title ?? "").trim();
      base = {
        question: title ? `${clip(title, 80)}?` : "Go ahead with this action?",
        sub: "Senna filled in the form. One click sends it.",
        rows: [],
      };
    }
  }
  const extra = Object.entries(f)
    .filter(([k, v]) => v.trim() !== "" && !USED[kind].test(norm(k)))
    .map(([label, value]) => ({ label, value }));
  const rows = base.rows.length === 0 && kind !== "generic" ? Object.entries(f).map(([label, value]) => ({ label, value })) : [...base.rows, ...extra];
  const note = summary.trim() === "" ? undefined : clip(summary.replace(/\s+/g, " ").trim(), 160);
  return { kind, ...base, rows, note };
}
