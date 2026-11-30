// Screenshots of the minimal center thread (1440x900), simulated mode.
// Start the dev server first:  VITE_MODE=simulated npx vite --port 5176 --strictPort
// Then:  BASE_URL=http://localhost:5176 node tools/center-shots.mjs
import { mkdir } from "node:fs/promises";
import { chromium } from "playwright";

const BASE_URL = process.env.BASE_URL ?? "http://localhost:5176";
const OUT_DIR = new URL("../design-shots/", import.meta.url).pathname;

const SHOTS = [
  { seek: 19, file: "center-procedure.png" },
  { seek: 19, file: "center-procedure-menu.png", click: ".pmenu-btn" },
  { seek: 25, file: "center-checklist-rows.png" },
  { seek: 66, file: "center-rows-running.png" },
  { seek: 113, file: "center-block.png" },
];

await mkdir(OUT_DIR, { recursive: true });
const browser = await chromium.launch();
try {
  for (const shot of SHOTS) {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    page.on("pageerror", (err) => console.warn(`[${shot.file}] pageerror: ${err.message}`));
    // Skip the demo login gate (front/src/login): same flag as a real sign-in.
    await page.addInitScript(() => sessionStorage.setItem("senna.signedIn", "1"));
    await page.goto(`${BASE_URL}/?seek=${shot.seek}`, { waitUntil: "networkidle" });
    await page.evaluate(() => document.fonts.ready);
    if (shot.click) await page.click(shot.click);
    await page.waitForTimeout(900); // let the entry animations settle
    await page.screenshot({ path: `${OUT_DIR}${shot.file}` });
    console.log("saved", shot.file);
    await page.close();
  }
} finally {
  await browser.close();
}
