import AxeBuilder from "@axe-core/playwright";

import { expect, test } from "./vigie";

const PAGES = [
  "/",
  "/demo/observatoire",
  "/demo/sources",
  "/demo/sources/catalogue",
  "/demo/sources/nouvelle",
  "/demo/signaux",
  "/demo/mutations?source=catalogue",
  "/demo/incidents",
  "/demo/protocoles",
  "/demo/protocoles/nouveau",
  "/demo/configuration",
  "/demo/methodologie",
  "/demo/a-propos",
];
const SIZES = [
  { width: 1440, height: 900 },
  { width: 1920, height: 1080 },
  { width: 1280, height: 720 },
  { width: 768, height: 1024 },
  { width: 390, height: 844 },
];

test("every page respects the automated rules of WCAG 2.2 AA and fits every screen", async ({
  page,
  vigie,
}) => {
  test.setTimeout(300_000);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await vigie.open(page, "/demo/observatoire");
  await expect(page.getByText("Horizon de surveillance")).toBeVisible({ timeout: 60_000 });
  const defects: string[] = [];
  for (const path of PAGES) {
    for (const size of SIZES) {
      await page.setViewportSize(size);
      await page.goto(vigie.origin + path);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await expect(page.locator(".loading")).toHaveCount(0);
      const place = `${path} ${size.width}px`;
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );
      if (overflow > 0) defects.push(`${place}: overflows by ${overflow}px`);
      if (size.width !== 1440 && size.width !== 390) continue;
      const { violations } = await new AxeBuilder({ page })
        .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
        .analyze();
      for (const { id, nodes } of violations) {
        for (const node of nodes) defects.push(`${place}: ${id} ${node.target.join(" ")}`);
      }
    }
  }
  expect(defects).toEqual([]);
});

test("the main actions work with the keyboard alone", async ({ page, vigie }) => {
  await vigie.open(page, "/demo/observatoire");
  const event = page.getByRole("button", { name: "Provoquer un événement" });
  await expect(event).toBeVisible({ timeout: 60_000 });

  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: /contenu/i })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator("main")).toBeFocused();

  await event.focus();
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await expect(event).toBeFocused();

  // The measures of the chart are read with the arrows.
  const chart = page.getByRole("group", { name: /Latence.*mesures/ });
  await chart.focus();
  await page.keyboard.press("ArrowLeft");
  await expect(chart.locator(".chart-tooltip > div").first()).toBeVisible();
});

test("nothing moves when the person asks for less motion", async ({ page, vigie }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await vigie.open(page, "/");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  const running = () => page.evaluate(() => document.getAnimations().length);
  expect(await running()).toBe(0);
  await page.goto(`${vigie.origin}/demo/observatoire`);
  await expect(page.getByText("Horizon de surveillance")).toBeVisible({ timeout: 60_000 });
  expect(await running()).toBe(0);
});
