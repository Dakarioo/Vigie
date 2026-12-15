import { readFileSync } from "node:fs";
import { request as rawRequest } from "node:http";
import { join } from "node:path";

import { addSource, checkNow, expect, SECRET, SimulatedSource, test } from "./vigie";

test("1. watches a source, continuously then not any more", async ({ page, vigie, source }) => {
  await addSource(page, vigie);
  // Adding a source contacts nothing: the person decides when the monitoring starts.
  expect(source.hits).toBe(0);
  await page.getByRole("link", { name: "Observatoire" }).click();
  await expect(page.getByText("Surveillance arrêtée").first()).toBeVisible();
  expect(source.hits).toBe(0);

  await page.getByRole("button", { name: "Démarrer la surveillance" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Démarrer" }).click();
  await expect(page.getByText("Surveillance en cours").first()).toBeVisible();
  // Two checks of the scheduler, displayed without any action in the page.
  await expect.poll(() => source.hits, { timeout: 40_000 }).toBeGreaterThanOrEqual(2);
  await expect(page.getByRole("link", { name: /Catalogue.*Disponible/ }).first()).toBeVisible();

  await page.getByRole("button", { name: "Arrêter la surveillance" }).click();
  await expect(page.getByRole("button", { name: "Démarrer la surveillance" })).toBeVisible();
  const hits = source.hits;
  await page.waitForTimeout(12_000);
  expect(source.hits).toBe(hits);
});

test("2. detects a mutation, compares it and approves the new structure", async ({
  page,
  vigie,
  source,
}) => {
  await addSource(page, vigie);
  await checkNow(page);
  source.document = SimulatedSource.catalogue(20, { price: "12,50 EUR", currency: "EUR" });
  await checkNow(page);

  await page.getByRole("link", { name: "Mutations" }).click();
  const table = page.getByRole("table", { name: /Comparaison des champs/ });
  await expect(table.getByRole("button", { name: /Type modifié/ })).toBeVisible();
  await expect(table.getByRole("button", { name: /Champ ajouté/ })).toBeVisible();
  await expect(page.getByText(/passe de .* à texte/).first()).toBeVisible();

  await page.getByRole("button", { name: "Approuver la nouvelle structure" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("2 changements acceptés");
  await dialog.getByLabel("Note (facultative)").fill("Contrat v2");
  await dialog.getByRole("button", { name: "Approuver cette structure" }).click();
  await expect(page.getByText(/Nouvelle référence enregistrée/)).toBeVisible();
  await expect(page.getByText("champs, aucun écart")).toBeVisible();

  // The approved structure is the one used by the next check.
  await page.goto(`${vigie.origin}/sources/catalogue`);
  await checkNow(page);
  await page.goto(`${vigie.origin}/incidents?etat=tous`);
  await expect(page.getByRole("row", { name: /Type modifié/ })).toContainText("Résolu");
});

test("3. follows an incident from its opening to its resolution", async ({
  page,
  vigie,
  source,
}) => {
  await addSource(page, vigie);
  await checkNow(page);
  source.status = 503;
  await checkNow(page);
  await page.goto(`${vigie.origin}/incidents`);
  // One failure is not yet an incident: the rule asks for two in a row.
  await expect(page.getByText("Horizon dégagé. Aucun incident actif.")).toBeVisible();
  await page.goto(`${vigie.origin}/sources/catalogue`);
  await checkNow(page);

  await page.getByRole("link", { name: /^Incidents/ }).click();
  const row = page.getByRole("row", { name: /Source indisponible/ });
  await expect(row).toContainText("Ouvert");
  await page.getByRole("button", { name: "Acquitter" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Note (facultative)").fill("Fournisseur prévenu");
  await dialog.getByRole("button", { name: "Acquitter" }).click();
  await expect(row).toContainText("Acquitté");
  await expect(page.getByText("Fournisseur prévenu")).toBeVisible();

  source.status = 200;
  await page.goto(`${vigie.origin}/sources/catalogue`);
  await checkNow(page);
  await page.goto(`${vigie.origin}/incidents?etat=resolus`);
  await expect(page.getByRole("row", { name: /Source indisponible/ })).toContainText("Résolu");
  const history = page.getByRole("list", { name: "Transitions de l'incident" });
  await expect(history.getByRole("listitem")).toHaveCount(3);
});

test("4. applies the threshold of a personal protocol", async ({ page, vigie, source }) => {
  await vigie.open(page, "/protocoles/nouveau?modele=complet");
  await page.getByLabel("Nom", { exact: true }).fill("Volume strict");
  await page.getByText("Volumétrie", { exact: true }).click();
  await page.getByLabel("Baisse tolérée").fill("10");
  await page.getByRole("button", { name: "Créer le protocole" }).click();
  await expect(page.getByRole("heading", { level: 2, name: "Volume strict" })).toBeVisible();

  await page.goto(`${vigie.origin}/sources/nouvelle`);
  await page.getByLabel("Nom", { exact: true }).fill("Catalogue");
  await page.getByLabel("Adresse").fill(source.url);
  await page.getByLabel("Protocole").selectOption({ label: "Volume strict" });
  await page.getByRole("button", { name: "Enregistrer la source" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Catalogue" })).toBeVisible();
  for (let index = 0; index < 5; index += 1) await checkNow(page);

  // 20 % less: accepted by « Complet » (50 %), refused by this protocol (10 %).
  source.document = SimulatedSource.catalogue(16);
  await checkNow(page);
  await page.goto(`${vigie.origin}/incidents`);
  await expect(page.getByRole("button", { name: "Baisse anormale du volume" })).toBeVisible();

  await page.goto(`${vigie.origin}/protocoles/volume-strict/modifier`);
  await expect(page.getByText(/1 source suit ce protocole/)).toBeVisible();
  await page.getByLabel("Baisse tolérée").fill("30");
  await page.getByRole("button", { name: "Enregistrer les modifications" }).click();
  await expect(page.getByRole("heading", { level: 2, name: "Volume strict" })).toBeVisible();
  await page.goto(`${vigie.origin}/sources/catalogue`);
  await checkNow(page);
  await page.goto(`${vigie.origin}/incidents`);
  await expect(page.getByText("Horizon dégagé. Aucun incident actif.")).toBeVisible();
});

test("5. explores the demonstration without touching the sources of the user", async ({
  page,
  vigie,
  source,
}) => {
  await addSource(page, vigie, "Ma source");
  await page.goto(vigie.origin);
  await page.getByRole("link", { name: "Découvrir la démonstration" }).click();
  await expect(page.getByText(/Six sources simulées/)).toBeVisible({ timeout: 60_000 });

  const modules = ["Observatoire", "Sources", "Signaux", "Mutations", "Incidents", "Protocoles"];
  for (const name of modules) {
    await page
      .getByRole("link", { name: new RegExp(`^${name}`) })
      .first()
      .click();
    await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
    await expect(page.locator("main .panel").first()).toBeVisible();
    await expect(page.getByText("Ma source")).toHaveCount(0);
  }

  await page.getByRole("link", { name: /^Incidents/ }).click();
  const outage = page.getByRole("row", { name: /Source indisponible/ });
  await expect(outage).toBeVisible();
  await page.getByRole("button", { name: "Provoquer un événement" }).click();
  await page.getByRole("button", { name: "Rétablir le service" }).click();
  await expect(page.getByRole("button", { name: "Couper le service" })).toBeVisible();
  await page.getByRole("button", { name: "Fermer", exact: true }).click();
  await expect(outage).toHaveCount(0);

  await page.getByRole("button", { name: "Quitter", exact: true }).click();
  await expect(page).toHaveURL(`${vigie.origin}/observatoire`);
  await page.getByRole("link", { name: "Sources" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Sources" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Ma source", exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "Marées" })).toHaveCount(0);
  expect(source.hits).toBe(0);
});

test("6. finds everything again after a restart", async ({ page, vigie, problems }) => {
  await addSource(page, vigie);
  await checkNow(page);
  await vigie.stop();
  await expect(page.getByText(/Le serveur local ne répond plus/)).toBeVisible();

  await vigie.start();
  await vigie.open(page, "/sources/catalogue");
  await expect(page.getByRole("heading", { level: 1, name: "Catalogue" })).toBeVisible();
  const history = page.getByRole("table", { name: /vérifications/i });
  await expect(history.getByRole("row")).toHaveCount(2);
  await page.getByRole("link", { name: "Observatoire" }).click();
  // The monitoring never starts again by itself.
  await expect(page.getByRole("button", { name: "Démarrer la surveillance" })).toBeVisible();
  problems.length = 0; // the interruption was the subject of this journey
});

test("7. exports the history and the configuration without any secret", async ({
  page,
  vigie,
  source,
}) => {
  await vigie.open(page, "/configuration");
  await page
    .getByLabel("Contenu")
    .fill(
      [
        "version: 1",
        "sources:",
        "  - name: Catalogue",
        "    type: rest_api",
        "    format: json",
        `    url: ${source.url}`,
        "    headers:",
        "      Authorization: Bearer ${VIGIE_E2E_KEY}",
      ].join("\n"),
    );
  await page.getByRole("button", { name: "Vérifier le fichier" }).click();
  await expect(page.getByText(/Rien n'est encore modifié/)).toBeVisible();
  await page.getByRole("button", { name: "Appliquer 1 changement" }).click();
  await expect(page.getByText(/Rien n'est encore modifié/)).toHaveCount(0);

  const saved = async (name: string) => {
    const waiting = page.waitForEvent("download");
    await page.getByRole("button", { name, exact: true }).click();
    const file = await waiting;
    return { name: file.suggestedFilename(), text: readFileSync(await file.path(), "utf8") };
  };
  const yaml = await saved("Configuration (YAML)");
  expect(yaml.name).toMatch(/\.ya?ml$/);
  expect(yaml.text).toContain("${VIGIE_E2E_KEY}");

  // The source receives the key, and nothing else shows it.
  await page.goto(`${vigie.origin}/sources/catalogue`);
  await checkNow(page);
  expect(source.authorization).toBe(`Bearer ${SECRET}`);
  expect(await page.content()).not.toContain(SECRET);

  await page.goto(`${vigie.origin}/configuration`);
  const csv = await saved("Vérifications (CSV)");
  expect(csv.text.split("\n")[0]).toContain("source_id");
  const json = await saved("Vérifications (JSON)");
  expect(() => JSON.parse(json.text) as unknown).not.toThrow();
  const log = readFileSync(join(vigie.folder, "vigie.log"), "utf8");
  const database = readFileSync(join(vigie.folder, "vigie.db"), "latin1");
  for (const text of [yaml.text, csv.text, json.text, log, database]) {
    expect(text).not.toContain(SECRET);
    expect(text).not.toContain(vigie.token);
  }
});

test("8. protects the local server and refuses forbidden addresses", async ({
  page,
  vigie,
  context,
  problems,
}) => {
  // Without the key of the session, nothing is readable.
  await page.goto(`${vigie.origin}/observatoire`);
  await expect(page.getByText("Session à ouvrir")).toBeVisible();
  problems.length = 0; // the refusals are the subject of this journey

  await vigie.open(page, "/sources/nouvelle");
  for (const url of [
    "http://169.254.169.254/latest/meta-data/",
    "http://127.0.0.1:22/",
    "http://192.168.1.1/",
    "file:///etc/passwd",
  ]) {
    await page.getByLabel("Nom", { exact: true }).fill("Interdite");
    await page.getByLabel("Adresse").fill(url);
    await page.getByRole("button", { name: "Tester sans enregistrer" }).click();
    await expect(page.getByText(/interdit|refus|autoris|http ou https/i).first()).toBeVisible();
    await expect(page.getByText("200", { exact: true })).toHaveCount(0);
    await page.reload();
  }
  problems.length = 0;

  // Another site, even with the cookie of the session, cannot act.
  const [cookie] = await context.cookies(vigie.origin);
  expect(cookie).toMatchObject({ httpOnly: true, sameSite: "Strict" });
  const status = (headers: Record<string, string>, path = "/api/v1/monitoring/start") =>
    new Promise<number>((done, fail) => {
      const sent = rawRequest(
        vigie.origin + path,
        { method: "POST", headers: { Cookie: `${cookie?.name}=${cookie?.value}`, ...headers } },
        (response) => {
          response.resume();
          done(response.statusCode ?? 0);
        },
      );
      sent.on("error", fail);
      sent.end();
    });
  expect(await status({ Origin: "https://exemple.org" })).toBe(403);
  expect(await status({ Origin: vigie.origin, Host: "exemple.org" })).toBeGreaterThanOrEqual(400);
  expect(await status({ Origin: vigie.origin, "Sec-Fetch-Site": "cross-site" })).toBe(403);

  // An unknown address gives a structured answer, without any detail of the server.
  const answer = await page.request.get(`${vigie.origin}/api/v1/sources/absente`);
  expect(answer.status()).toBe(404);
  const body = (await answer.json()) as { error: { code: string; message: string } };
  expect(body.error.code).toBeTruthy();
  expect(JSON.stringify(body)).not.toMatch(/Traceback|\.py|site-packages/);
});
