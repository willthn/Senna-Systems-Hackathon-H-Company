// Regenerates docs/assets/stop-alert.png: the red STOP card alone, with transparent rounded corners (no white margin,
// no pulse halo), taken from the simulated demo at the moment the dangerous order appears.
//
//   cd front && npm run dev            (BASE_URL=http://localhost:5171 by default)
//   node tools/readme-stop-shot.mjs
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const BASE_URL = process.env.BASE_URL ?? "http://localhost:5171";
const OUT = fileURLToPath(new URL("../../docs/assets/stop-alert.png", import.meta.url));
const STOP_SEEK = 106; // the first events of contrat/scenario_demo.jsonl up to block.alert

const browser = await chromium.launch({ channel: process.env.CHROME_CHANNEL ?? "chrome" });
try {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2, colorScheme: "light" });
  await ctx.addInitScript(() => {
    try {
      sessionStorage.setItem("senna.signedIn", "1");
    } catch {
      /* no storage */
    }
  });
  const page = await ctx.newPage();
  await page.goto(`${BASE_URL}/?seek=${STOP_SEEK}`);
  await page.waitForSelector(".stopal-red", { timeout: 15000 });
  await page.addStyleTag({
    content: `.stopal-red { animation: none !important; box-shadow: none !important; }
      .stopal-bar > span { transition: none !important; }`,
  });
  // Every ancestor of the card becomes transparent, so the rounded corners of the screenshot are transparent too.
  await page.evaluate(() => {
    document.documentElement.style.background = "transparent";
    for (let el = document.querySelector(".stopal-red"); el && el !== document.documentElement; el = el.parentElement) {
      el.style.background = el.classList.contains("stopal-red") ? "" : "transparent";
    }
  });
  await page.locator(".stopal-red").first().screenshot({ path: OUT, omitBackground: true });
  console.log(`wrote ${OUT}`);
} finally {
  await browser.close();
}
