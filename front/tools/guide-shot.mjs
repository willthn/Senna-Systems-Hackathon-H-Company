// Regenerates the annotated screenshots of the demo guide (front/src/guide/assets/).
//
//   cd front && npm run dev            (the DEV server: the capture feeds the Agent tabs with made-up screens)
//   npm run guide-shot                 (BASE_URL=http://localhost:5181 npm run guide-shot for another port)
//
// It replays the simulated demo (?seek=N = the first N events of contrat/scenario_demo.jsonl) in headless Chrome at
// 1440x900 and writes, next to the images, guide-shot.json: where each numbered marker goes, in percent of the image,
// found from the live DOM, so a re-run after a UI change keeps the markers on the right spot.
//
//   guide-cockpit.png   seek=85  call ended, 4 actions, agents working, one "Yes / No" bar waiting     -> markers 1 to 5
//   guide-stop.png      seek=106 tram 1015 cleared into an occupied section: the red STOP card, 2x crop  -> marker 6
import { mkdir, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const BASE_URL = process.env.BASE_URL ?? "http://localhost:5171";
const OUT = fileURLToPath(new URL("../src/guide/assets/", import.meta.url));
const VIEWPORT = { width: 1440, height: 900 };
const COCKPIT_SEEK = 85;
const STOP_SEEK = 106;
/** Actions of the scenario that get made-up agent screens (the dev-only `sennaTestFrames` hook). */
const FRAME_ACTIONS = ["act_hold_1003", "act_partial_terminus_t2", "act_passenger_message", "act_main_courante_event"];

const pct = (v, total) => Math.round((v / total) * 1000) / 10;

async function newPage(browser, scale) {
  const ctx = await browser.newContext({ viewport: VIEWPORT, deviceScaleFactor: scale, colorScheme: "light" });
  // Past the login gate (the same flag the login page sets).
  await ctx.addInitScript(() => {
    try {
      sessionStorage.setItem("senna.signedIn", "1");
    } catch {
      /* no storage: the login page would show, and the capture would fail loudly below */
    }
  });
  return ctx.newPage();
}

/** Page chrome that is not part of the product: the replay bar, the debug drawer button, the sound banner. */
const CLEAN_CSS = `.demobar, .debug-toggle, .debug-drawer, .soundlock { display: none !important; }`;

async function open(page, seek, ready) {
  await page.goto(`${BASE_URL}/?seek=${seek}`);
  await page.waitForSelector(ready, { timeout: 15000 });
  await page.addStyleTag({ content: CLEAN_CSS });
  await page.mouse.click(720, 450); // any click unlocks the sound, which removes the "Sound is off" banner
}

async function main() {
  try {
    const res = await fetch(BASE_URL, { signal: AbortSignal.timeout(5000) });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
  } catch (err) {
    console.error(`Cannot reach the dev server at ${BASE_URL} (${err.message}).\nStart it first:  cd front && npm run dev`);
    process.exit(1);
  }
  await mkdir(OUT, { recursive: true });
  const browser = await chromium.launch({ channel: process.env.CHROME_CHANNEL ?? "chrome" });
  try {
    // ---- 1. The cockpit, markers 1 to 5.
    const page = await newPage(browser, 1);
    await open(page, COCKPIT_SEEK, ".sp-card");
    await page.waitForFunction(() => typeof window.sennaTestFrames === "function", null, { timeout: 10000 });
    await page.evaluate((ids) => ids.forEach((id, i) => window.sennaTestFrames(id, 4, i * 2)), FRAME_ACTIONS);
    await page.waitForSelector(".apn-card", { timeout: 10000 });
    await page.waitForTimeout(2500); // typewriter, flights and fades settle
    // The Environment column may have scrolled itself to the agent cards: back to the top, checklist first.
    await page.evaluate(() => document.querySelectorAll(".env-scroll, .apn-list").forEach((e) => e.scrollTo(0, 0)));
    await page.waitForTimeout(400);
    const anchors = await page.evaluate(() => {
      const box = (el) => {
        const r = el.getBoundingClientRect();
        return { l: r.left, t: r.top, r: r.right, b: r.bottom };
      };
      const byText = (txt, root = document.body) => {
        const w = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT);
        for (let n = w.nextNode(); n; n = w.nextNode()) {
          if (n.children.length === 0 && n.textContent.trim() === txt) return n;
        }
        return null;
      };
      /** The wide ancestor of an element (a table-like row), found by walking up. */
      const wide = (el, min) => {
        let n = el;
        while (n.parentElement && n.getBoundingClientRect().width < min) n = n.parentElement;
        return n;
      };
      const need = (el, what) => {
        if (!el) throw new Error(`guide-shot: cannot find ${what}`);
        return el;
      };
      const call = box(need(document.querySelector(".live-call"), ".live-call"));
      const transcript = box(need(byText("Transcript"), "the 'Transcript' title"));
      const bar = box(need(document.querySelector(".sp-card"), ".sp-card (the Yes / No bar)"));
      const row = box(wide(need(byText("Hold tram 1003 at Godrans Les Halles"), "the first action row"), 700));
      const env = box(need(document.querySelector('aside[aria-label="Environment"]'), "the Environment column"));
      const proc = box(need(byText("Procedure", document.querySelector('aside[aria-label="Environment"]')), "the 'Procedure' title"));
      const card = box(need(document.querySelector(".apn-card"), ".apn-card (an Agent tab)"));
      const mid = (b) => (b.t + b.b) / 2;
      return [
        { n: 1, x: call.r, y: mid(transcript) }, // the call column: straddles its right edge
        { n: 2, x: bar.l, y: mid(bar) }, // the black bar: its left edge
        { n: 3, x: row.l, y: mid(row) }, // the action rows: their left edge
        { n: 4, x: env.l, y: mid(proc) }, // the Environment column: its left edge at the checklist
        { n: 5, x: env.l, y: card.t + 14 }, // the Agent tabs: the left edge at the first card
      ];
    });
    await page.screenshot({ path: `${OUT}guide-cockpit.png` });
    await page.context().close();

    // ---- 2. The red STOP card, a close crop (2x so the text stays sharp).
    const alert = await newPage(browser, 2);
    await open(alert, STOP_SEEK, ".stopal-red");
    await alert.waitForTimeout(1500);
    const el = alert.locator(".stopal-red").first();
    const b = await el.boundingBox();
    if (!b) throw new Error("guide-shot: the red STOP card has no box");
    const pad = 14; // the glow around the card; the chat box starts right under it, so little room below
    const clip = { x: Math.max(0, b.x - pad), y: Math.max(0, b.y - pad), width: b.width + pad * 2, height: b.height + pad + 6 };
    await alert.screenshot({ path: `${OUT}guide-stop.png`, clip });
    await alert.context().close();

    const meta = {
      generated_by: "front/tools/guide-shot.mjs",
      cockpit: {
        file: "guide-cockpit.png",
        width: VIEWPORT.width,
        height: VIEWPORT.height,
        markers: anchors.map((a) => ({ n: a.n, x: pct(a.x, VIEWPORT.width), y: pct(a.y, VIEWPORT.height) })),
      },
      stop: {
        file: "guide-stop.png",
        width: Math.round(clip.width),
        height: Math.round(clip.height),
        markers: [{ n: 6, x: pct(b.x - clip.x, clip.width), y: pct(b.y - clip.y + b.height / 2, clip.height) }],
      },
    };
    await writeFile(`${OUT}guide-shot.json`, `${JSON.stringify(meta, null, 2)}\n`);
    console.log("wrote", OUT, JSON.stringify(meta.cockpit.markers));
  } finally {
    await browser.close();
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
