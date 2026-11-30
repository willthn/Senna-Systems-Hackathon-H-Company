// Screenshot helper for the Senna cockpit redesign.
// Targets the already-running dev server (default http://localhost:5171; use BASE_URL=http://localhost:5175 for this worktree,
// override with BASE_URL). Saves PNGs into front/design-shots/.
import { mkdir } from "node:fs/promises";
import { chromium } from "playwright";

const BASE_URL = process.env.BASE_URL ?? "http://localhost:5171";
const OUT_DIR = new URL("../design-shots/", import.meta.url).pathname;
const VIEWPORT = { width: 1920, height: 1080 };
const LAPTOP = { width: 1470, height: 800 };

const SHOTS = [
  { path: "/?mock=1", file: "mock.png", fullPage: false },
  { path: "/?mock=1&top=1", file: "mock-top.png", fullPage: false },
  // The thread is long: one shot per scroll position (1920x1080 viewport).
  { path: "/?mock=1&scroll=700", file: "mock-thread-2.png", fullPage: false },
  { path: "/?mock=1&scroll=1500", file: "mock-thread-3.png", fullPage: false },
  { path: "/?mock=1&scroll=2300", file: "mock-thread-4.png", fullPage: false },
  // Laptop-sized Chrome window (what the presenter actually sees): ~1470x800.
  { path: "/?mock=1", file: "mock-laptop.png", fullPage: false, viewport: LAPTOP },
  { path: "/?mock=1&top=1", file: "mock-laptop-top.png", fullPage: false, viewport: LAPTOP },
  // The real cockpit (simulator): call ringing, procedure running, incident closed.
  { path: "/?seek=12", file: "live-call.png", fullPage: false, viewport: LAPTOP },
  { path: "/?seek=45", file: "live-procedure.png", fullPage: false, viewport: LAPTOP },
  { path: "/?seek=125", file: "live-recap.png", fullPage: false, viewport: LAPTOP },
  { path: "/?mock=1&history=1", file: "mock-history.png", fullPage: false },
  { path: "/?mock=1&settings=1", file: "mock-settings.png", fullPage: false },
  { path: "/?gallery=1", file: "gallery.png", fullPage: false },
  // The gallery scrolls inside a 100vh container, so expand it for the
  // full-page capture or the shot would only contain the first viewport.
  { path: "/?gallery=1", file: "gallery-full.png", fullPage: true, expand: ".gallery" },
  { path: "/?seek=70", file: "cockpit.png", fullPage: false },
  // The cards section of the gallery, one screen at a time.
  { path: "/?gallery=1", file: "gallery-cards-1.png", fullPage: false, cards: 0 },
  { path: "/?gallery=1", file: "gallery-cards-2.png", fullPage: false, cards: 1 },
  { path: "/?gallery=1", file: "gallery-cards-3.png", fullPage: false, cards: 2 },
  { path: "/?gallery=1", file: "gallery-cards-4.png", fullPage: false, cards: 3 },
  { path: "/?gallery=1", file: "gallery-cards-5.png", fullPage: false, cards: 4 },
  { path: "/?gallery=1", file: "gallery-cards-6.png", fullPage: false, cards: 5 },
  { path: "/?gallery=1", file: "gallery-cards-7.png", fullPage: false, cards: 6 },
];

async function main() {
  // Fail fast with a clear message if the dev server isn't up.
  try {
    const res = await fetch(BASE_URL, { signal: AbortSignal.timeout(5000) });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
  } catch (err) {
    console.error(
      `Cannot reach dev server at ${BASE_URL} (${err.message}).\n` +
        "Start it first:  cd front && npm run dev",
    );
    process.exit(1);
  }

  await mkdir(OUT_DIR, { recursive: true });

  const browser = await chromium.launch();
  try {
    for (const shot of SHOTS) {
      const page = await browser.newPage({ viewport: shot.viewport ?? VIEWPORT });
      page.on("console", (msg) => {
        if (msg.type() === "error") console.warn(`[${shot.file}] console.error: ${msg.text()}`);
      });
      page.on("pageerror", (err) => console.warn(`[${shot.file}] pageerror: ${err.message}`));
      await page.goto(`${BASE_URL}${shot.path}`, { waitUntil: "networkidle" });
      await page.evaluate(() => document.fonts.ready);
      if (shot.expand) {
        await page.evaluate((sel) => {
          const el = document.querySelector(sel);
          if (el) {
            el.style.height = "auto";
            el.style.overflow = "visible";
          }
        }, shot.expand);
      }
      if (shot.cards !== undefined) {
        // Scroll the gallery to the cards section (cardsTop), then one screen further per step.
        await page.evaluate((n) => {
          const g = document.querySelector(".gallery");
          const sections = document.querySelectorAll(".gallery-section");
          const last = sections[sections.length - 1];
          if (g && last) g.scrollTop = last.offsetTop + n * 960 - 40;
        }, shot.cards);
      }
      // Give the simulated replay a beat to settle after seek/autoplay params.
      await page.waitForTimeout(400);
      await page.screenshot({
        path: `${OUT_DIR}${shot.file}`,
        fullPage: shot.fullPage,
      });
      console.log(`saved ${OUT_DIR}${shot.file}`);
      await page.close();
    }
  } finally {
    await browser.close();
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
