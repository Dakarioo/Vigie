import { inspect } from "./pages";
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

test("every page respects the automated rules of WCAG 2.2 AA and fits every screen", async ({
  page,
  vigie,
}) => {
  test.setTimeout(300_000);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await vigie.open(page, "/demo/observatoire");
  await expect(page.getByText("Horizon de surveillance")).toBeVisible({ timeout: 60_000 });
  expect(
    await inspect(
      page,
      PAGES.map((path) => vigie.origin + path),
    ),
  ).toEqual([]);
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
