import { defineConfig } from "@playwright/test";

import local from "./playwright.config";

/**
 * Journeys on the compiled public demonstration, served like GitHub Pages does. The same journeys
 * check the published site: DEMO_URL=https://dakarioo.github.io/Vigie/ npm run e2e:demo
 */
const published = process.env.DEMO_URL;
const address = published ?? "http://127.0.0.1:8781/Vigie/";

export default defineConfig({
  ...local,
  testDir: "e2e/public",
  testIgnore: [],
  use: { ...local.use, baseURL: address },
  ...(!published && {
    webServer: {
      command: "node ../scripts/serve_demo.mjs 8781",
      url: address,
      reuseExistingServer: false,
    },
  }),
});
