// Screenshots of the documentation, taken on the demonstration: every source is simulated.
//
//   uv run vigie app --demo --no-browser        (in a first terminal)
//   cd frontend && node ../scripts/capture_screens.mjs "<address displayed by Vigie>"
import { mkdir } from "node:fs/promises";
import { createRequire } from "node:module";
import { join, resolve } from "node:path";

const require = createRequire(`${process.cwd()}/package.json`);
const { chromium } = require("@playwright/test");

const address = process.argv[2];
const origin = new URL(address).origin;
const folder = resolve(import.meta.dirname, "../docs/screenshots");
const PAGES = {
  home: "/",
  observatory: "/demo/observatoire",
  sources: "/demo/sources",
  "source-detail": "/demo/sources/catalogue",
  signals: "/demo/signaux?source=escales",
  mutations: "/demo/mutations?source=catalogue",
  incidents: "/demo/incidents",
  protocols: "/demo/protocoles",
};

await mkdir(folder, { recursive: true });
const channel = process.env.PLAYWRIGHT_CHANNEL;
const browser = await chromium.launch(channel ? { channel } : {});
const page = await browser.newPage({
  viewport: { width: 1440, height: 900 },
  locale: "fr-FR",
  reducedMotion: "reduce",
});
await page.goto(address);
const capture = async (name, path) => {
  await page.goto(origin + path);
  await page.waitForFunction(
    () => document.querySelector("h1") && !document.querySelector(".loading"),
  );
  await page.waitForTimeout(1200);
  await page.screenshot({ path: join(folder, `${name}.png`) });
};
for (const [name, path] of Object.entries(PAGES)) await capture(name, path);
// The demonstration is recognised by its events.
await page.goto(`${origin}/demo/observatoire`);
await page.getByRole("button", { name: "Provoquer un événement" }).click();
await page.waitForTimeout(500);
await page.screenshot({ path: join(folder, "demo.png") });
await browser.close();
