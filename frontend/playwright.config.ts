import { defineConfig } from "@playwright/test";

// Locally, an installed Chrome avoids a download: PLAYWRIGHT_CHANNEL=chrome npm run e2e
const channel = process.env.PLAYWRIGHT_CHANNEL;

export default defineConfig({
  testDir: "e2e",
  // The public demonstration has its own configuration and no server.
  testIgnore: "public/**",
  timeout: 90_000,
  expect: { timeout: 15_000 },
  fullyParallel: true,
  workers: process.env.CI ? 2 : 4,
  forbidOnly: !!process.env.CI,
  // A journey that only passes the second time is a defect to look at, not a success.
  retries: 0,
  reporter: process.env.CI ? [["list"], ["github"], ["html", { open: "never" }]] : "list",
  use: {
    ...(channel && { channel }),
    locale: "fr-FR",
    viewport: { width: 1440, height: 900 },
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
});
