// Renders the Writeup images from figures.html and amonra/evidence.json.
//   node docs/ple_submission_v7/render.mjs      (needs web/node_modules; PW_CHANNEL=chrome uses the installed Chrome)
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url)), root = resolve(here, "..", "..");
const { chromium } = createRequire(join(root, "web", "package.json"))("@playwright/test");
const evidence = readFileSync(join(root, "amonra", "evidence.json"), "utf8");
const html = readFileSync(join(here, "figures.html"), "utf8").replace("/*DATA*/null", () => evidence);
const browser = await chromium.launch({ channel: process.env.PW_CHANNEL });
const page = await browser.newPage({ viewport: { width: 1200, height: 800 }, deviceScaleFactor: 1.5 });
await page.setContent(html, { waitUntil: "networkidle" });
await page.evaluate(() => document.fonts.ready);
for (const [id, name] of [["cover", "cover"], ["arch", "figure-1-architecture"], ["internal", "figure-internal-benchmarks"]])
  await page.locator(`#${id}`).screenshot({ path: join(here, `${name}.png`) });
await browser.close();
