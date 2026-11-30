export const theme = {
  colors: {
    bg: "#FFFFFF",
    canvas: "#F7F7F5",
    surface: "#FFFFFF",
    surfaceMuted: "#FAFAF9",
    surfaceSunken: "#F2F2F0",
    border: "#E8E8E5",
    borderStrong: "#D9D9D5",
    text: "#171717",
    textMuted: "#6B6B68",
    textFaint: "#A3A3A0",
    ink: "#3A3835",
    inkRaised: "#4A4946",
    inkSoft: "#5A5956",
    inkText: "#FFFFFF",
    inkMuted: "#B5B3AE",
    accent: "#2C8BA6",
    accentSoft: "#E3F1F5",
    rail: "#111111",
    railRaised: "#262626",
    railText: "#A3A3A0",
    composer: "#F3F3F1",
    controllerBubble: "#E6E6E3",
    sennaBubble: "#EEF1F8",
    sennaLabel: "#4B5BB5",
    driverBubble: "#F9F9F8",
    ok: "#1E8E4E",
    okSoft: "#E8F5EC",
    call: "#1A9C4B",
    warn: "#C98A1B",
    warnSoft: "#FBF3E2",
    danger: "#D7372B",
    dangerSoft: "#FDECEA",
    hangup: "#D8341F",
    coral: "#F28B70",
    lineT1: "#E8A53A",
    lineT2: "#5BAE3C",
  },
  // Tight spacing: more content per screen.
  space: { 0: 0, 1: 3, 2: 6, 3: 9, 4: 12, 5: 15, 6: 18, 8: 24, 10: 30 },
  // Tight corners: small controls 4px, cards and bubbles 6-8px. Circles (call buttons, dots) stay round.
  radius: { sm: 2, md: 4, lg: 6, xl: 8, pill: 6 },
  // Three sizes only: 11 (secondary, meta), 12 (body, controls), 14 (titles).
  // The extra keys are aliases so existing components keep working.
  fontSize: { xs: 11, sm: 11, md: 12, base: 12, lg: 14, xl: 14, xxl: 14 },
  // Two weights only: semibold is capped at medium so nothing reads as bold.
  fontWeight: { regular: 400, medium: 500, semibold: 500 },
  shadow: {
    pop: "0 8px 28px rgba(23, 23, 23, 0.10)",
  },
} as const;

const kebab = (key: string) => key.replace(/[A-Z]/g, (m) => `-${m.toLowerCase()}`);

const px = (value: string | number) => `${value}px`;

function tokenVars(
  prefix: string,
  map: Record<string, string | number>,
  format: (value: string | number) => string = String,
): [string, string][] {
  return Object.entries(map).map(([key, value]) => [
    `--${prefix}-${kebab(key)}`,
    format(value),
  ]);
}

export function applyTheme(): void {
  const root = document.documentElement;
  const vars: [string, string][] = [
    ...tokenVars("color", theme.colors),
    ...tokenVars("space", theme.space, px),
    ...tokenVars("radius", theme.radius, px),
    ...tokenVars("fs", theme.fontSize, px),
    ...tokenVars("fw", theme.fontWeight),
    ...tokenVars("shadow", theme.shadow),
  ];
  for (const [name, value] of vars) {
    root.style.setProperty(name, value);
  }
}
