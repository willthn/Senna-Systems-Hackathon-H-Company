// Static stand-ins for an agent's screenshots, so the dock and the player can be reviewed in the
// gallery without a back: a made-up régulation screen as SVG data URIs (1280x800, like a real capture),
// six steps of one flow, with the action the agent takes on each.
import type { AgentFrame, AgentNextAction } from "./agentFrames";

function screen(step: number): string {
  const picked = step >= 2 ? (step + 1) % 6 : -1;
  const rows = [0, 1, 2, 3, 4, 5].map((i) => {
    const on = i === picked;
    return `<rect x="300" y="${250 + i * 70}" width="920" height="54" rx="6" fill="${on ? "#dbeafe" : "#f3f4f6"}" stroke="${on ? "#2563eb" : "#e5e7eb"}" stroke-width="2"/>` +
      `<rect x="324" y="${268 + i * 70}" width="160" height="18" rx="4" fill="#9ca3af"/>` +
      `<rect x="520" y="${268 + i * 70}" width="${300 + (i % 3) * 90}" height="18" rx="4" fill="#d1d5db"/>`;
  });
  const dialog =
    step >= 5
      ? `<rect x="380" y="200" width="520" height="400" rx="12" fill="#fff" stroke="#9ca3af" stroke-width="3"/>` +
        `<rect x="420" y="240" width="300" height="24" rx="4" fill="#374151"/>` +
        `<rect x="420" y="300" width="440" height="44" rx="6" fill="#f3f4f6" stroke="#d1d5db" stroke-width="2"/>` +
        `<rect x="420" y="370" width="440" height="44" rx="6" fill="#f3f4f6" stroke="#d1d5db" stroke-width="2"/>` +
        `<rect x="700" y="520" width="160" height="48" rx="8" fill="${step === 5 ? "#16a34a" : "#9ca3af"}"/>`
      : "";
  const svg =
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 800">` +
    `<rect width="1280" height="800" fill="#fff"/>` +
    `<rect width="1280" height="64" fill="#1f2937"/><rect x="24" y="22" width="180" height="20" rx="4" fill="#9ca3af"/>` +
    `<rect x="260" y="22" width="110" height="20" rx="4" fill="#4b5563"/><rect x="390" y="22" width="110" height="20" rx="4" fill="${step === 1 ? "#4b5563" : "#e5e7eb"}"/>` +
    `<rect y="64" width="260" height="736" fill="#f9fafb"/>` +
    [0, 1, 2, 3, 4].map((i) => `<rect x="24" y="${100 + i * 56}" width="${150 + (i % 2) * 50}" height="20" rx="4" fill="${i === 1 ? "#6b7280" : "#d1d5db"}"/>`).join("") +
    `<rect x="300" y="100" width="420" height="32" rx="6" fill="#111827"/><rect x="300" y="160" width="920" height="48" rx="8" fill="${step === 3 ? "#e0f2fe" : "#f3f4f6"}"/>` +
    rows.join("") +
    dialog +
    `</svg>`;
  return `data:image/svg+xml;utf8,${encodeURIComponent(svg)}`;
}

export const SAMPLE_SCREENS: string[] = [1, 2, 3, 4, 5, 6].map(screen);

// What the agent does on each screen (normalised positions on that screen); the last has none yet.
const SAMPLE_ACTIONS: (AgentNextAction | null)[] = [
  { kind: "click", label: "Click 'Régulation' menu", x: 0.35, y: 0.04 },
  { kind: "click", label: "Click 'Retenue à quai…'", x: 0.45, y: 0.52 },
  { kind: "type", label: "Type '10' in 'Durée (mn)'", x: 0.4, y: 0.23 },
  { kind: "scroll", label: "Scroll down", x: 0.62, y: 0.6 },
  { kind: "click", label: "Click 'Valider'", x: 0.61, y: 0.68 },
  null,
];

/** The first `n` frames of the sample run (the last one has no next_action until the next arrives). */
export function sampleFrames(n: number, offset = 0): AgentFrame[] {
  const count = Math.max(0, Math.min(6, n));
  return Array.from({ length: count }, (_, i) => ({
    index: i,
    url: SAMPLE_SCREENS[i],
    ts: `18:43:${String(offset + i * 3).padStart(2, "0")}`,
    next_action: i === count - 1 && count < 6 ? null : SAMPLE_ACTIONS[i],
  }));
}
