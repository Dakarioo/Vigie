/** What happens when the files of the demonstration do not come. */
import { expect, test } from "@playwright/test";

test("explains that the records are missing, then tries again", async ({ page }) => {
  await page.route("**/demo/manifest.json", (route) => route.abort());
  await page.goto("./#/observatoire");
  await expect(page.getByText("Démonstration indisponible")).toBeVisible();
  await page.unroute("**/demo/manifest.json");
  await page.getByRole("button", { name: "Réessayer" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Observatoire" })).toBeVisible();
});

test("keeps the current scenario when another one cannot be read", async ({ page }) => {
  await page.goto("./#/observatoire");
  await expect(page.getByRole("heading", { level: 1, name: "Observatoire" })).toBeVisible();
  await page.route("**/demo/etat-*.json", (route) => route.abort());
  await page.getByLabel("Scénario affiché").selectOption("volume");
  await expect(page.getByText(/n'ont pas pu être chargés/)).toBeVisible();
  await expect(page.getByRole("region", { name: "Mode démonstration" })).toContainText(
    "Scénario : Horizon stable",
  );
});

test("only serves files that exist, under their exact name", async ({ request }) => {
  expect((await request.get("demo/manifest.json")).status()).toBe(200);
  expect((await request.get("demo/Manifest.json")).status()).toBe(404);
  expect((await request.get("observatoire")).status()).toBe(404);
  expect((await request.get("licences/cinzel-OFL.txt")).status()).toBe(200);
});
