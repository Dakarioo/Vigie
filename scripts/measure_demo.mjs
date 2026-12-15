// Measures the public demonstration in a new browser, without any cache.
//
//   npm run build:demo && node ../scripts/serve_demo.mjs      (in a first terminal)
//   cd frontend && node ../scripts/measure_demo.mjs [address]
import { createRequire } from "node:module";

const require = createRequire(`${process.cwd()}/package.json`);
const { chromium } = require("@playwright/test");

const address = process.argv[2] ?? "http://127.0.0.1:8780/Vigie/";
const channel = process.env.PLAYWRIGHT_CHANNEL;
const RUNS = 7;
const MODULES = {
  Sources: "tbody tr",
  Signaux: ".chart",
  Mutations: "tbody tr",
  Incidents: "h1",
  Protocoles: "h1",
  Observatoire: ".horizon",
};

const measures = {};
const note = (name, value) => (measures[name] ??= []).push(value);

for (let run = 0; run < RUNS; run += 1) {
  const browser = await chromium.launch(channel ? { channel } : {});
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("Network.enable");
  let received = 0;
  let requests = 0;
  cdp.on("Network.loadingFinished", (event) => {
    received += event.encodedDataLength;
    requests += 1;
  });
  const timed = async (name, act, ready) => {
    const started = performance.now();
    await act();
    await ready();
    note(name, performance.now() - started);
  };

  await timed(
    "accueil (ms)",
    () => page.goto(address, { waitUntil: "commit" }),
    () => page.getByRole("heading", { level: 1 }).waitFor(),
  );
  await page.waitForLoadState("networkidle");
  note("accueil, reçu (Ko)", received / 1024);
  note("accueil, requêtes", requests);

  await timed(
    "accueil vers Observatoire (ms)",
    () => page.getByRole("link", { name: /Découvrir la démonstration/ }).click(),
    () => page.locator(".horizon").waitFor(),
  );
  const menu = page.getByRole("navigation").first();
  for (const [name, ready] of Object.entries(MODULES)) {
    await timed(
      `${name} (ms)`,
      () => menu.getByRole("link", { name: new RegExp(`^${name}`) }).click(),
      async () => {
        await page.getByRole("heading", { level: 1, name }).waitFor();
        await page.locator(ready).first().waitFor();
      },
    );
  }
  const scenario = page.getByLabel("Scénario affiché");
  await timed(
    "changement de scénario (ms)",
    () => scenario.selectOption("mutation"),
    () => menu.getByRole("link", { name: /Incidents.*1/ }).waitFor(),
  );
  await page.waitForLoadState("networkidle");
  note("visite complète, reçu (Ko)", received / 1024);
  note("visite complète, requêtes", requests);
  await cdp.send("HeapProfiler.collectGarbage");
  const { usedSize } = await cdp.send("Runtime.getHeapUsage");
  note("mémoire JavaScript (Mo)", usedSize / 1024 / 1024);
  await browser.close();
}

console.table(
  Object.fromEntries(
    Object.entries(measures).map(([name, values]) => {
      const sorted = values.sort((a, b) => a - b);
      return [name, { médiane: Math.round(sorted[RUNS >> 1]), maximum: Math.round(sorted.at(-1)) }];
    }),
  ),
);
