import { readFileSync } from "node:fs";

import { expect, test as base, type Page } from "@playwright/test";

/** Nothing may leave the folder of the site, and nothing may be written by the page. */
const test = base.extend<{ traffic: string[] }>({
  traffic: [
    async ({ page, baseURL, context }, provide) => {
      const traffic: string[] = [];
      const problems: string[] = [];
      page.on("request", (request) => {
        traffic.push(request.url());
        const inside = request.url().startsWith(baseURL ?? "") || request.url().startsWith("blob:");
        if (!inside || request.method() !== "GET") {
          problems.push(`${request.method()} ${request.url()}`);
        }
      });
      page.on("response", (response) => {
        if (response.status() >= 400) problems.push(`${response.status()} ${response.url()}`);
      });
      page.on("console", (message) => {
        if (message.type() === "error") problems.push(message.text());
      });
      page.on("pageerror", (error) => problems.push(error.message));
      page.on("websocket", (socket) => problems.push(socket.url()));
      await provide(traffic);
      expect(problems).toEqual([]);
      expect(await context.cookies()).toEqual([]);
    },
    { auto: true },
  ],
});

const bar = (page: Page) => page.getByRole("region", { name: "Mode démonstration" });
const module = (page: Page, name: string) =>
  page.getByRole("navigation", { name: "Modules de surveillance" }).getByRole("link", { name });
const title = (page: Page, name: string) => page.getByRole("heading", { level: 1, name });
const figure = (page: Page, label: string) =>
  page.locator(".figures > div", { has: page.getByText(label, { exact: true }) });

async function choose(page: Page, scenario: string) {
  await bar(page)
    .getByRole("button", { name: /^Scénario/ })
    .click();
  await page.getByRole("button", { name: `Afficher le scénario ${scenario}` }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(bar(page)).toContainText(`Scénario : ${scenario}`);
}

test("goes from the home page to six recorded sources", async ({ page }) => {
  await page.goto("./");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Gardez un œil");
  await page.getByRole("link", { name: "Découvrir la démonstration" }).click();
  await expect(title(page, "Observatoire")).toBeVisible();
  await expect(bar(page)).toContainText("résultats précalculés par son moteur Python");
  await expect(
    page.getByRole("group", { name: "Sources surveillées" }).getByRole("link"),
  ).toHaveCount(6);
  await expect(page.getByText(/temps réel|Surveillance en cours/i)).toHaveCount(0);
  // Every image and every font is really there.
  expect(
    await page.evaluate(async () => {
      await document.fonts.ready;
      const images = [...document.images].filter((image) => image.loading !== "lazy");
      return [
        images.every((image) => image.naturalWidth > 0),
        document.fonts.check("16px 'Source Sans 3'"),
      ];
    }),
  ).toEqual([true, true]);
});

const SCENARIOS = [
  { name: "Horizon stable", id: "", available: "6", active: "0", source: null, state: "" },
  {
    name: "Mutation de schéma",
    id: "mutation",
    available: "5",
    active: "1",
    source: "Catalogue",
    state: "À vérifier",
  },
  {
    name: "Source indisponible",
    id: "interruption",
    available: "5",
    active: "1",
    source: "Marées",
    state: "Indisponible",
  },
  {
    name: "Baisse de volumétrie",
    id: "volume",
    available: "5",
    active: "1",
    source: "Escales",
    state: "À vérifier",
  },
  {
    name: "Ralentissement",
    id: "lenteur",
    available: "5",
    active: "1",
    source: "Équipages",
    state: "À vérifier",
  },
  {
    name: "Retour à la normale",
    id: "interruption-retablie",
    available: "6",
    active: "0",
    source: "Marées",
    state: "Disponible",
  },
  {
    name: "Période non observée",
    id: "non-observee",
    available: "6",
    active: "0",
    source: null,
    state: "",
  },
];

for (const scenario of SCENARIOS) {
  test(`shows « ${scenario.name} » in every module, after a new reading too`, async ({ page }) => {
    await page.goto("./#/observatoire");
    if (scenario.id) await choose(page, scenario.name);
    await expect(figure(page, "Sources disponibles")).toContainText(`${scenario.available} / 6`);
    await expect(figure(page, "Incidents actifs")).toContainText(scenario.active);

    await module(page, "Sources").click();
    await expect(page.getByRole("rowheader")).toHaveCount(6);
    if (scenario.source) {
      await expect(page.getByRole("row", { name: new RegExp(scenario.source) })).toContainText(
        scenario.state,
      );
    }
    await module(page, "Incidents").click();
    await expect(title(page, "Incidents")).toBeVisible();
    await expect(page.getByRole("button", { name: /^Actifs/ })).toContainText(scenario.active);

    // The address is enough to find the same situation again.
    const address = page.url();
    expect(new URL(address).search).toBe(scenario.id ? `?scenario=${scenario.id}` : "");
    await page.reload();
    await expect(bar(page)).toContainText(`Scénario : ${scenario.name}`);
    await expect(page.getByRole("button", { name: /^Actifs/ })).toContainText(scenario.active);
    expect(page.url()).toBe(address);

    await bar(page).getByRole("button", { name: "Réinitialiser" }).click({ force: true });
    await expect(bar(page)).toContainText("Scénario : Horizon stable");
  });
}

test("follows a mutation: acknowledgement, then approval", async ({ page }) => {
  await page.goto("./?scenario=mutation#/mutations?source=catalogue");
  const table = page.getByRole("table", { name: /Comparaison des champs/ });
  await expect(table.getByRole("button", { name: /Type modifié/ })).toBeVisible();
  await page.getByRole("button", { name: "Acquitter l'incident" }).click();
  await page.getByRole("button", { name: "Approuver la nouvelle structure" }).click();
  await expect(page.getByText("champs, aucun écart")).toBeVisible();
  await expect(page.getByText(/Nouveau format de prix confirmé/)).toBeVisible();
  await module(page, "Incidents").click();
  await page.getByRole("button", { name: /^Résolus/ }).click();
  await page.getByRole("button", { name: /Type modifié/ }).click();
  const history = page.getByRole("list", { name: "Transitions de l'incident" });
  await expect(history.getByRole("listitem")).toHaveCount(3);
});

test("never counts an unobserved period as a success or a failure", async ({ page }) => {
  await page.goto("./?scenario=non-observee#/signaux?source=catalogue");
  const fact = (name: string) =>
    page.locator("dl > div", { has: page.getByText(name, { exact: true }) });
  await expect(fact("Vérifications manquées")).toContainText("5");
  await expect(fact("Vérifications évaluables")).toContainText("19");
  await expect(fact("Échecs")).toContainText("0");
});

test("filters, sorts and opens the recorded history", async ({ page }) => {
  await page.goto("./?scenario=interruption#/sources");
  const rows = page.getByRole("rowheader");
  await expect(rows).toHaveCount(6);
  await page.getByRole("button", { name: /^Incidents/ }).click();
  await page.getByRole("button", { name: /^Incidents/ }).click();
  await expect(rows.first()).toContainText("Marées");
  await page.getByLabel("Format").selectOption("csv");
  await expect(rows).toHaveCount(2);
  await page.getByRole("button", { name: "Effacer les filtres" }).click();
  await page.getByRole("searchbox").fill("maree");
  await expect(rows).toHaveCount(1);
  await rows.getByRole("link").click();

  await expect(title(page, "Marées")).toBeVisible();
  await page.getByLabel("Résultat").selectOption("unavailable");
  const history = page.getByRole("table", { name: /Vérifications/ });
  await expect(history.getByRole("row")).toHaveCount(4);
  await history.getByRole("button").first().click();
  await expect(page.getByRole("dialog")).toContainText("503");
});

test("draws the charts and reads their measures", async ({ page }) => {
  await page.goto("./?scenario=volume#/signaux?source=escales");
  const chart = page.getByRole("group", { name: /Volume d.*mesures/ });
  await chart.focus();
  await page.keyboard.press("ArrowLeft");
  await expect(chart.locator(".chart-tooltip > div").first()).toBeVisible();
  await page.getByLabel("Période").selectOption("24h");
  await expect(page.getByText("24 créneaux de 1 h")).toBeVisible();
});

test("exports the selection, marked as simulated", async ({ page }) => {
  const save = async (name: string) => {
    const pending = page.waitForEvent("download");
    await page.getByRole("button", { name }).first().click();
    const file = await pending;
    return { name: file.suggestedFilename(), content: readFileSync(await file.path(), "utf-8") };
  };
  await page.goto("./?scenario=interruption#/incidents?source=marees");
  await expect(title(page, "Incidents")).toBeVisible();
  const csv = await save("Exporter en CSV");
  expect(csv.name).toMatch(/^vigie-demonstration-incidents-.*\.csv$/);
  const lines = csv.content.trim().split("\n");
  expect(lines).toHaveLength(2);
  expect(lines[0]).toMatch(/^id,source_id,.*,provenance$/);
  expect(lines[1]).toMatch(/marees.*,demonstration$/);

  const json = JSON.parse((await save("JSON")).content) as {
    provenance: { kind: string; scenario: string };
    incidents: { source_id: string }[];
  };
  expect(json.provenance).toMatchObject({ kind: "demonstration", scenario: "Source indisponible" });
  expect(json.incidents.map((item) => item.source_id)).toEqual(["marees"]);

  await page.goto("./?scenario=interruption#/sources/marees");
  const report = await save("Télécharger le rapport");
  expect(report.content).toContain("Scénario de démonstration : Source indisponible");
  expect(report.content).not.toMatch(/[A-Z]:\\|\/home\/|\/Users\//);
});

test("refuses nothing in silence: what writes leads to the installation", async ({ page }) => {
  await page.goto("./#/sources");
  await page.getByRole("link", { name: "Surveiller vos propres sources" }).click();
  await expect(title(page, "Installer Vigie en local")).toBeVisible();
  for (const path of ["sources/nouvelle", "sources/catalogue/modifier", "configuration"]) {
    await page.goto(`./#/${path}`);
    await expect(title(page, "Installer Vigie en local")).toBeVisible();
  }
  await page.goto("./#/nulle-part");
  await expect(title(page, "Page introuvable")).toBeVisible();
});

test("keeps the anchors of the method in the address", async ({ page }) => {
  await page.goto("./#/mutations?source=catalogue");
  await page.getByRole("link", { name: "Méthode" }).click();
  const heading = page.getByRole("heading", { name: "Détection des mutations" });
  await expect(heading).toBeFocused();
  await expect(heading).toBeInViewport();
  expect(page.url()).toContain("#/methodologie#detection-des-mutations");
});

test("stays inside the site, without storage", async ({ page, traffic, baseURL }) => {
  await page.goto("./");
  await page.goto("./?scenario=lenteur#/observatoire");
  await expect(title(page, "Observatoire")).toBeVisible();
  for (const name of ["Sources", "Signaux", "Mutations", "Protocoles"]) {
    await module(page, name).click();
    await expect(title(page, name)).toBeVisible();
  }
  expect(traffic.length).toBeGreaterThan(10);
  expect(traffic.filter((address) => !address.startsWith(baseURL ?? "-"))).toEqual([]);
  expect(traffic.filter((address) => address.includes("/api/"))).toEqual([]);
  expect(await page.evaluate(() => localStorage.length)).toBe(0);
});
