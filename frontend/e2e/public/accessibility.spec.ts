import { expect, test } from "@playwright/test";

import { inspect } from "../pages";

const PAGES = [
  "./",
  "./#/observatoire",
  "./?scenario=mutation#/observatoire",
  "./?scenario=interruption#/sources",
  "./?scenario=interruption#/sources/marees",
  "./?scenario=non-observee#/signaux?source=catalogue",
  "./?scenario=mutation-acquittee#/mutations?source=catalogue",
  "./?scenario=mutation#/incidents",
  "./#/protocoles",
  "./#/installer",
  "./#/methodologie",
  "./#/a-propos",
];

test("every page respects the automated rules of WCAG 2.2 AA and fits every screen", async ({
  page,
}) => {
  test.setTimeout(300_000);
  await page.emulateMedia({ reducedMotion: "reduce" });
  expect(await inspect(page, PAGES)).toEqual([]);
});

test("the scenario is chosen with the keyboard alone", async ({ page }) => {
  await page.goto("./#/observatoire");
  const button = page.getByRole("button", { name: /^Scénario/ });
  await expect(button).toBeVisible();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: /contenu/i })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator("main")).toBeFocused();
  expect(page.url()).toContain("#/observatoire");

  await button.focus();
  await page.keyboard.press("Enter");
  const choice = page.getByRole("button", { name: "Afficher le scénario Ralentissement" });
  await choice.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(button).toBeFocused();
  await expect(button).toHaveText("Scénario : Ralentissement");
});

test("nothing moves when the person asks for less motion", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("./");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  expect(await page.evaluate(() => document.getAnimations().length)).toBe(0);
});
