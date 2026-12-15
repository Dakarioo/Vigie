import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { open } from "../test/render";
import { answer, serve } from "../test/server";

const comparisonPath = "/sources/catalogue/schema/comparison";

describe("Signaux", () => {
  it("opens on a source with every measure, and changes source and period", async () => {
    const server = serve();
    const { user, address } = open("/signaux");
    expect(await screen.findByRole("link", { name: "Catalogue" })).toBeInTheDocument();
    for (const name of [
      "Disponibilité observée",
      "Latence",
      "Volumétrie",
      "Fraîcheur",
      "Contenu",
    ]) {
      expect(screen.getByRole("heading", { level: 2, name })).toBeInTheDocument();
    }
    await user.selectOptions(screen.getByLabelText("Source"), "Escales");
    await user.selectOptions(screen.getByLabelText("Période"), "7 derniers jours");
    expect(address()).toBe("/signaux?source=escales&periode=7d");
    await waitFor(() =>
      expect(server.last("GET", "/sources/escales/signals")?.query.get("period")).toBe("7d"),
    );
    expect((await screen.findAllByText(/Baisse|−/))[0]).toBeInTheDocument();
  });

  it("says why the freshness of a plain HTTP source is unknown", async () => {
    serve();
    open("/signaux?source=bulletins");
    expect(await screen.findByText("Fraîcheur non évaluable")).toBeInTheDocument();
    expect(screen.getByText(/jamais la date de collecte/)).toBeInTheDocument();
  });
});

describe("Mutations", () => {
  it("compares the fields, selects a change and filters the identical ones", async () => {
    serve();
    const { user } = open("/mutations?source=catalogue");
    const table = await screen.findByRole("table", { name: /Comparaison des champs/ });
    expect(within(table).getAllByRole("rowheader")).toHaveLength(12);
    await user.click(screen.getByLabelText("Seulement les écarts"));
    expect(within(table).getAllByRole("rowheader")).toHaveLength(5);
    const added = within(table).getByRole("button", { name: /Champ ajouté/ });
    await user.click(added);
    expect(added).toHaveAttribute("aria-pressed", "true");
    const detail = screen.getByRole("heading", { name: "Détail du changement" }).closest("section");
    expect(detail).toHaveTextContent("$.products[].currency");
  });

  it("changes the reference only after showing what it replaces", async () => {
    const version = answer(
      "/sources/catalogue/schema/comparison?against=baseline",
    ).after_version_id;
    const server = serve({
      "POST /sources/catalogue/schema/approve": { incident_changes: [{ action: "resolved" }] },
    });
    const { user } = open("/mutations?source=catalogue");
    await user.click(
      await screen.findByRole("button", { name: "Approuver la nouvelle structure" }),
    );
    const dialog = await screen.findByRole("dialog", {
      name: /Approuver la structure de Catalogue/,
    });
    expect(dialog).toHaveTextContent("2 changements acceptés");
    expect(server.count("POST", "/sources/catalogue/schema/approve")).toBe(0);
    await user.type(within(dialog).getByRole("textbox"), "Contrat v2");
    await user.click(within(dialog).getByRole("button", { name: "Approuver cette structure" }));
    expect(await screen.findByText(/1 incident résolu/)).toBeInTheDocument();
    expect(server.last("POST", "/sources/catalogue/schema/approve")?.body).toEqual({
      version_id: version,
      note: "Contrat v2",
    });
  });

  it("compares with the previous structure on request", async () => {
    const server = serve();
    const { user } = open("/mutations?source=catalogue");
    await screen.findByRole("table", { name: /Comparaison des champs/ });
    await user.click(screen.getByRole("button", { name: "À la structure précédente" }));
    await waitFor(() =>
      expect(server.last("GET", comparisonPath)?.query.get("against")).toBe("previous"),
    );
  });
});

describe("Incidents", () => {
  it("lists the active incidents and opens the one of the address", async () => {
    serve();
    const { user, address } = open("/incidents");
    const table = await screen.findByRole("table", { name: "Incidents de la sélection" });
    await user.click(within(table).getByRole("button", { name: /Type modifié/ }));
    expect(address()).toMatch(/^\/incidents\/\d+/);
    expect(await screen.findByRole("heading", { name: /Type modifié/ })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Comparer la structure/ })).toHaveAttribute(
      "href",
      "/mutations?source=catalogue",
    );
  });

  it("acknowledges with a note, without presenting the incident as resolved", async () => {
    const open_ = answer("/incidents").items.find((item) => item.state === "open");
    if (!open_) throw new Error("the recording has no open incident");
    const path = `/incidents/${open_.id}`;
    const server = serve({ [`POST ${path}/acknowledge`]: { ...open_, state: "acknowledged" } });
    const { user } = open(path);
    await user.click(await screen.findByRole("button", { name: "Acquitter" }));
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent("n'est pas résolu");
    await user.type(within(dialog).getByRole("textbox"), "Fournisseur prévenu");
    await user.click(within(dialog).getByRole("button", { name: "Acquitter" }));
    await waitFor(() =>
      expect(server.last("POST", `${path}/acknowledge`)?.body).toEqual({
        note: "Fournisseur prévenu",
      }),
    );
  });

  it.each([
    ["2026-12-15T10:00:00Z", "Horizon dégagé. Aucun incident actif."],
    [null, "Aucun incident enregistré."],
  ])("needs a verification to call the horizon clear (%s)", async (last, title) => {
    serve({
      "GET /incidents": { items: [], total: 0, page: 1, page_size: 12 },
      "GET /monitoring": { ...answer("/monitoring"), last_check_at: last },
    });
    open("/incidents");
    expect(await screen.findByText(title)).toBeInTheDocument();
  });

  it("sends the filters to the list and to the summary", async () => {
    const server = serve();
    const { user } = open("/incidents");
    await user.selectOptions(await screen.findByLabelText("Gravité"), "Élevée");
    await waitFor(() => {
      expect(server.last("GET", "/incidents")?.query.get("severity")).toBe("high");
      expect(server.last("GET", "/incidents/summary")?.query.get("severity")).toBe("high");
    });
  });
});

describe("Protocoles", () => {
  it("shows the rules of a protocol and the sources that follow it", async () => {
    serve();
    open("/protocoles?protocole=complet");
    expect(await screen.findByText("Sources utilisatrices")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Catalogue" })).toBeInTheDocument();
  });

  it("creates a protocol that stores only its own values", async () => {
    const server = serve({
      "POST /protocols": answer("/protocols")[0],
    });
    const { user } = open("/protocoles/nouveau?modele=complet");
    await user.type(await screen.findByLabelText("Nom"), "Escale rapide");
    expect(screen.getByLabelText("Identifiant")).toHaveValue("escale-rapide");
    await user.type(screen.getByLabelText(/Fréquence/), "1min");
    await user.click(screen.getByRole("button", { name: "Créer le protocole" }));
    await waitFor(() =>
      expect(server.last("POST", "/protocols")?.body).toEqual({
        id: "escale-rapide",
        name: "Escale rapide",
        description: "",
        extends: "complet",
        interval_seconds: "1min",
      }),
    );
  });

  it("refuses an unreadable duration before sending", async () => {
    const server = serve();
    const { user } = open("/protocoles/nouveau");
    await user.type(await screen.findByLabelText("Nom"), "Test");
    await user.type(screen.getByLabelText(/Fréquence/), "souvent");
    await user.click(screen.getByRole("button", { name: "Créer le protocole" }));
    expect(await screen.findByText(/une durée est attendue/)).toBeInTheDocument();
    expect(server.count("POST", "/protocols")).toBe(0);
  });
});

describe("Configuration", () => {
  it("previews a file before importing it", async () => {
    const preview = {
      valid: true,
      message: "",
      problems: [],
      added: ["Phare"],
      updated: [],
      unchanged: [],
      protocols: [],
      settings_ignored: false,
    };
    const server = serve({
      "POST /config/preview": preview,
      "POST /config/validate": preview,
      "POST /config/import": preview,
    });
    const { user } = open("/configuration");
    await user.type(await screen.findByLabelText("Contenu"), "sources:");
    await user.click(screen.getByRole("button", { name: "Vérifier le fichier" }));
    expect(await screen.findByText(/Rien n'est encore modifié/)).toBeInTheDocument();
    expect(screen.getByText(/Phare/)).toBeInTheDocument();
    expect(server.count("POST", "/config/import")).toBe(0);
  });
});
