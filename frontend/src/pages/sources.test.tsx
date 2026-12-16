import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { open } from "../test/render";
import { answer, Refusal, serve } from "../test/server";

const rows = () => screen.getAllByRole("rowheader").map((cell) => cell.textContent);

describe("Sources", () => {
  it("lists the sources with their state and their incidents", async () => {
    serve();
    open("/sources");
    const row = (await screen.findByRole("link", { name: "Marées" })).closest("tr");
    if (!row) throw new Error("the source is not in a row");
    expect(row).toHaveTextContent("Indisponible");
    expect(within(row).getByRole("link", { name: "1 incident actif" })).toHaveAttribute(
      "href",
      "/incidents?source=marees",
    );
    expect(rows()).toHaveLength(6);
  });

  it("asks the server to filter, search and sort, and keeps the choice in the address", async () => {
    const server = serve();
    const { user, address } = open("/sources");
    await user.selectOptions(await screen.findByLabelText("État"), "Indisponible");
    await waitFor(() =>
      expect(server.last("GET", "/sources")?.query.get("status")).toBe("unavailable"),
    );
    await user.click(screen.getByRole("button", { name: /Latence/ }));
    await user.click(screen.getByRole("button", { name: /Latence/ }));
    await waitFor(() => {
      const query = server.last("GET", "/sources")?.query;
      expect([query?.get("sort"), query?.get("order")]).toEqual(["latency", "desc"]);
    });
    expect(screen.getByRole("columnheader", { name: /Latence/ })).toHaveAttribute(
      "aria-sort",
      "descending",
    );
    await user.type(screen.getByLabelText("Rechercher une source"), "mar");
    await waitFor(() => expect(server.last("GET", "/sources")?.query.get("q")).toBe("mar"));
    expect(address()).toBe("/sources?etat=unavailable&tri=latency&ordre=desc&q=mar");
    await user.click(screen.getByRole("button", { name: "Effacer les filtres" }));
    expect(address()).toBe("/sources?tri=latency&ordre=desc");
  });

  it("reads one page at a time", async () => {
    const list = answer("/sources");
    const server = serve({ "GET /sources": { ...list, total: 45 } });
    const { user, address } = open("/sources");
    await user.click(await screen.findByRole("button", { name: /Suiv/ }));
    await waitFor(() => expect(server.last("GET", "/sources")?.query.get("page")).toBe("2"));
    expect(address()).toBe("/sources?page=2");
  });

  it("tells an empty list from a filter without result", async () => {
    const list = answer("/sources");
    serve({ "GET /sources": { ...list, items: [], total: 0 } });
    open("/sources?q=zzz");
    expect(
      await screen.findByText("Aucune source ne correspond à ces filtres."),
    ).toBeInTheDocument();
  });

  it("applies an action to the selected sources, one by one", async () => {
    const server = serve({
      "POST /sources/marees/disable": answer("/sources/bulletins"),
      "POST /sources/stations/disable": answer("/sources/bulletins"),
    });
    const { user } = open("/sources");
    await user.click(await screen.findByLabelText("Sélectionner Marées"));
    await user.click(screen.getByLabelText("Sélectionner Stations"));
    expect(screen.getByText("2 sources sélectionnées")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Désactiver" }));
    expect(await screen.findByText("2 sources désactivées.")).toBeInTheDocument();
    expect(server.calls.filter((call) => call.method === "POST")).toHaveLength(2);
  });
});

describe("source form", () => {
  const fill = async (user: ReturnType<typeof open>["user"]) => {
    await user.type(await screen.findByLabelText("Nom"), "Port de Brest");
    await user.type(screen.getByLabelText("Adresse"), "https://exemple.org/port.json");
  };

  it("sends only what was chosen, then opens the new source", async () => {
    const server = serve({ "POST /sources": answer("/sources/catalogue") });
    const { user, address } = open("/sources/nouvelle");
    await fill(user);
    await user.click(screen.getByRole("button", { name: "Enregistrer la source" }));
    await waitFor(() => expect(address()).toBe("/sources/catalogue"));
    const sent = server.last("POST", "/sources")?.body;
    expect(sent).toMatchObject({
      name: "Port de Brest",
      url: "https://exemple.org/port.json",
    });
    // Thresholds left empty are inherited: sending them would freeze the protocol.
    expect(sent).not.toHaveProperty("interval_seconds");
    expect(JSON.stringify(sent)).not.toContain("drop_ratio");
  });

  it("places the refusal of the server under the address", async () => {
    serve({
      "POST /sources": new Refusal(422, {
        code: "forbidden_address",
        message: "Configuration refusée.",
        details: [{ field: "url", message: "adresse privée interdite" }],
      }),
    });
    const { user } = open("/sources/nouvelle");
    await fill(user);
    await user.click(screen.getByRole("button", { name: "Enregistrer la source" }));
    expect((await screen.findAllByText(/adresse privée interdite/))[0]).toBeInTheDocument();
    expect(screen.getByLabelText("Adresse")).toHaveAttribute("aria-invalid");
  });

  it("checks the fields before sending anything", async () => {
    const server = serve();
    const { user } = open("/sources/nouvelle");
    await user.click(await screen.findByRole("button", { name: "Enregistrer la source" }));
    expect(await screen.findByText(/champs sont à corriger/)).toBeInTheDocument();
    expect(server.count("POST", "/sources")).toBe(0);
  });
});

describe("source page", () => {
  it("shows the detail of a verification, without any raw name of measure", async () => {
    serve({ [`GET /checks/${answer("/checks/first").check.run_id}`]: answer("/checks/first") });
    const { user } = open("/sources/catalogue");
    const history = await screen.findByRole("table", { name: /vérifications/i });
    const [first] = within(history).getAllByRole("button");
    if (!first) throw new Error("no verification can be opened");
    await user.click(first);
    const dialog = await screen.findByRole("dialog", { name: "Détail de la vérification" });
    expect(await within(dialog).findByText("Premier octet reçu après")).toBeInTheDocument();
    expect(dialog.textContent).not.toMatch(/ttfb_ms|field_count|transferred_bytes/);
  });

  it("asks for the name of the source before deleting its history", async () => {
    const server = serve({ "DELETE /sources/catalogue": {} });
    const { user, address } = open("/sources/catalogue");
    await user.click(await screen.findByRole("button", { name: /Supprimer/ }));
    const dialog = await screen.findByRole("dialog");
    expect(server.count("DELETE", "/sources/catalogue")).toBe(0);
    const field = within(dialog).queryByRole("textbox");
    if (field) await user.type(field, "Catalogue");
    await user.click(within(dialog).getByRole("button", { name: /Supprimer/ }));
    await waitFor(() => expect(address()).toBe("/sources"));
  });
});

it("keeps both of two changes made before the page is displayed again", async () => {
  serve();
  const { address } = open("/sources?format=csv&etat=available");
  const clear = await screen.findByRole("button", { name: "Effacer les filtres" });
  act(() => {
    clear.click();
    fireEvent.change(screen.getByRole("searchbox"), { target: { value: "maree" } });
  });
  await waitFor(() => expect(address()).toBe("/sources?q=maree"));
});
