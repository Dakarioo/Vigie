// Time needed to read a page, in a new browser without any cache. Used by benchmark_web.py.
import { createRequire } from "node:module";

const require = createRequire(`${process.cwd()}/package.json`);
const { chromium } = require("@playwright/test");

const address = process.argv[2];
const origin = new URL(address).origin;
const channel = process.env.PLAYWRIGHT_CHANNEL;
const browser = await chromium.launch(channel ? { channel } : {});
const PAGES = {
  observatory: ["/observatoire", ".horizon"],
  signals_30d: ["/signaux?source=source-000&periode=30d", ".chart"],
};
const results = {};
for (const [name, [path, ready]] of Object.entries(PAGES)) {
  const times = [];
  let bytes = 0;
  for (let run = 0; run < 5; run += 1) {
    const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
    const page = await context.newPage();
    await page.goto(`${address}&next=/methodologie`);
    await page.goto("about:blank");
    const cdp = await context.newCDPSession(page);
    await cdp.send("Network.enable");
    await cdp.send("Network.clearBrowserCache");
    bytes = 0;
    cdp.on("Network.loadingFinished", (event) => (bytes += event.encodedDataLength));
    const started = performance.now();
    await page.goto(origin + path, { waitUntil: "commit" });
    await page.waitForSelector(ready);
    times.push(performance.now() - started);
    await page.waitForTimeout(300);
    await context.close();
  }
  times.sort((a, b) => a - b);
  results[name] = {
    median_ms: Math.round(times[2]),
    max_ms: Math.round(times[4]),
    received_kb: Math.round(bytes / 1024),
  };
}
await browser.close();
console.log(JSON.stringify(results));
