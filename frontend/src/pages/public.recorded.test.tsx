import { screen, waitFor, within } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { network } from "../test/recorded";
import { open } from "../test/render";

const heading = (name: string) => screen.findByRole("heading", { level: 1, name });
const bar = () => screen.getByRole("region", { name: "Mode démonstration" });

it("presents the demonstration and the local installation", async () => {
  const { user, address } = open("/");
  expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent(/Gardez un œil/);
  expect(screen.getByRole("link", { name: "Code source sur GitHub" })).toHaveAttribute(
    "href",
    "https://github.com/Dakarioo/Vigie",
  );
  await user.click(screen.getByRole("link", { name: "Installer Vigie en local" }));
  expect(await heading("Installer Vigie en local")).toBeVisible();
  expect(screen.getByText("vigie app --demo")).toBeVisible();
  expect(address()).toBe("/installer");
});

it("always says that the results are recorded", async () => {
  open("/observatoire");
  expect(await heading("Observatoire")).toBeVisible();
  expect(bar()).toHaveTextContent(
    "Vous consultez une démonstration de Vigie basée sur des sources simulées et des résultats précalculés par son moteur Python. Installez la version locale pour surveiller vos propres sources de données.",
  );
  expect(screen.getAllByText("Résultats enregistrés")).toHaveLength(2);
  expect(screen.queryByText(/Surveillance en cours|temps réel|prochain/i)).toBeNull();
});

it("shows the same scenario in every module, then goes back to the beginning", async () => {
  const { user } = open("/observatoire");
  await heading("Observatoire");
  const panel = await screen.findByRole("region", { name: "Scénario de démonstration" });
  await user.selectOptions(within(panel).getByLabelText("Scénario affiché"), "interruption");
  await waitFor(() =>
    expect(within(bar()).getByRole("button", { name: /Scénario/ })).toHaveTextContent(
      "Source indisponible",
    ),
  );
  const horizon = await screen.findByRole("group", { name: "Sources surveillées" });
  expect(within(horizon).getByRole("link", { name: /Marées, Indisponible/ })).toBeVisible();

  await user.click(screen.getByRole("link", { name: "Sources" }));
  const row = await screen.findByRole("row", { name: /Marées/ });
  expect(row).toHaveTextContent("Indisponible");

  await user.click(screen.getByRole("link", { name: /^Incidents/ }));
  expect(await screen.findByRole("row", { name: /Source indisponible/ })).toHaveTextContent(
    "Ouvert",
  );

  await user.click(screen.getByRole("button", { name: "Réinitialiser" }));
  expect(await screen.findByText("Horizon dégagé. Aucun incident actif.")).toBeVisible();
  expect(window.location.search).toBe("");
});

it("follows an incident through its recorded steps", async () => {
  window.history.replaceState(null, "", "/?scenario=mutation");
  const { user, address } = open("/incidents/2");
  await heading("Incidents");
  await user.click(await screen.findByRole("button", { name: "Acquitter l'incident" }));
  expect(await screen.findByText("Signalé à l'équipe qui publie le Catalogue.")).toBeVisible();
  // A step keeps the incident on the screen.
  expect(address()).toBe("/incidents/2");
  await user.click(screen.getByRole("button", { name: "Approuver la nouvelle structure" }));
  expect(await screen.findByText(/L'incident est terminé/)).toBeVisible();
  expect(screen.queryByRole("button", { name: "Approuver la nouvelle structure" })).toBeNull();

  // Another scenario does not have this incident.
  await user.click(within(bar()).getByRole("button", { name: /Scénario/ }));
  await user.click(
    within(screen.getByRole("dialog")).getByRole("button", {
      name: "Afficher le scénario Horizon stable",
    }),
  );
  await waitFor(() => expect(address()).toBe("/incidents"));
  expect(screen.queryByRole("dialog")).toBeNull();
});

it("never shows an unobserved period as a success or a failure", async () => {
  window.history.replaceState(null, "", "/?scenario=non-observee");
  open("/signaux?source=catalogue");
  await heading("Signaux");
  const missed = (await screen.findByText("Vérifications manquées")).parentElement;
  expect(missed).toHaveTextContent("5");
  const failures = screen.getByText("Échecs", { selector: "dt" }).parentElement;
  expect(failures).toHaveTextContent("0");
});

it.each([
  ["/sources", /Ajouter une source|Importer|^Vérifier|Sélectionner/],
  ["/sources/catalogue", /Modifier|Vérifier|Désactiver|Supprimer/],
  ["/protocoles", /Créer un protocole|Supprimer|Créer à partir/],
  ["/mutations?source=catalogue", /Approuver cette/],
  ["/observatoire", /Démarrer|Arrêter|Tout vérifier/],
])("does not offer on %s what it cannot do", async (path, actions) => {
  open(path);
  await screen.findByRole("heading", { level: 1 });
  await waitFor(() => expect(document.querySelector(".loading")).toBeNull());
  expect(screen.queryByRole("button", { name: actions })).toBeNull();
  expect(screen.queryByRole("link", { name: actions })).toBeNull();
  expect(screen.queryByRole("checkbox", { name: actions })).toBeNull();
});

it.each(["/sources/nouvelle", "/sources/catalogue/modifier", "/configuration"])(
  "explains the installation instead of %s",
  async (path) => {
    open(path);
    expect(await heading("Installer Vigie en local")).toBeVisible();
  },
);

it("filters, sorts and searches the recorded sources", async () => {
  const { user, address } = open("/sources");
  await screen.findByRole("row", { name: /Catalogue/ });
  const names = () =>
    screen.getAllByRole("rowheader").map((cell) => within(cell).getByRole("link").textContent);
  expect(names()).toEqual(["Bulletins", "Catalogue", "Équipages", "Escales", "Marées", "Stations"]);
  await user.click(screen.getByRole("button", { name: /^Source/ }));
  await waitFor(() => expect(names()[0]).toBe("Stations"));
  await user.type(screen.getByRole("searchbox"), "equip");
  await waitFor(() => expect(names()).toEqual(["Équipages"]));
  expect(address()).toContain("q=equip");
  await user.click(screen.getByRole("button", { name: "Effacer les filtres" }));
  await user.selectOptions(screen.getByLabelText("Format"), "csv");
  await waitFor(() => expect(names()).toEqual(["Stations", "Équipages"]));
});

it("explains a failure of the network, and can try again", async () => {
  network.broken.add("manifest.json");
  const { user } = open("/observatoire");
  expect(
    await screen.findByText("Démonstration indisponible", {}, { timeout: 5000 }),
  ).toBeVisible();
  network.broken.clear();
  await user.click(screen.getByRole("button", { name: "Réessayer" }));
  expect(await heading("Observatoire")).toBeVisible();
});

it("names the exported file after the demonstration", async () => {
  const names: string[] = [];
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function click(
    this: HTMLAnchorElement,
  ) {
    names.push(this.download);
  });
  URL.createObjectURL = () => "blob:test";
  URL.revokeObjectURL = () => undefined;
  const { user } = open("/incidents");
  await heading("Incidents");
  await user.click(screen.getByRole("button", { name: "Exporter en CSV" }));
  await waitFor(() => expect(names).toEqual(["vigie-demonstration-incidents-20261215-1358.csv"]));
  vi.restoreAllMocks();
});

it("names the publisher, the host and the origin of the images", async () => {
  open("/a-propos");
  await heading("À propos");
  expect(screen.getByText(/^GitHub, Inc\., 88 Colin P\. Kelly Jr\. St\./)).toBeVisible();
  expect(screen.getByText(/images générées par IA/)).toBeVisible();
});

it("looks the same long after the recording", async () => {
  vi.setSystemTime(new Date("2027-03-01T09:00:00Z"));
  open("/observatoire");
  await heading("Observatoire");
  expect(await screen.findByText("13:57")).toBeVisible();
  // The day is only written in full, where the moment of the recording is given.
  expect(screen.queryByText(/15 déc\.(?!.2026)/)).toBeNull();
});
