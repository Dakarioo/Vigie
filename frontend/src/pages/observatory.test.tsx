import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { open } from "../test/render";
import { answer, Refusal, serve } from "../test/server";

const stopped = () => ({
  ...answer("/monitoring"),
  state: "stopped",
  started_at: null,
  next_checks: [],
});

describe("Observatoire", () => {
  it("shows one beacon per source, with its state written and its link", async () => {
    serve();
    open("/observatoire");
    const horizon = (await screen.findByText("Horizon de surveillance")).closest("section");
    if (!horizon) throw new Error("the horizon is not in a panel");
    const beacons = within(horizon).getAllByRole("link");
    expect(beacons).toHaveLength(6);
    const tides = beacons.find((link) => link.getAttribute("href") === "/sources/marees");
    expect(tides).toHaveAccessibleName(/Marées.*Indisponible/i);
  });

  it("starts the monitoring only after an explicit confirmation", async () => {
    const server = serve({
      "GET /monitoring": stopped(),
      "POST /monitoring/start": answer("/monitoring"),
    });
    const { user } = open("/observatoire");
    await user.click(await screen.findByRole("button", { name: "Démarrer la surveillance" }));
    const dialog = screen.getByRole("dialog", { name: "Démarrer la surveillance" });
    expect(dialog).toHaveTextContent("6 sources actives");
    expect(server.count("POST", "/monitoring/start")).toBe(0);
    await user.click(within(dialog).getByRole("button", { name: "Démarrer" }));
    await waitFor(() => expect(server.count("POST", "/monitoring/start")).toBe(1));
    expect(await screen.findByText("Surveillance démarrée.")).toBeInTheDocument();
  });

  it("explains a refused start and stays usable", async () => {
    serve({
      "GET /monitoring": stopped(),
      "POST /monitoring/start": new Refusal(409, {
        code: "monitor_busy",
        message: "Une autre surveillance utilise cette base.",
        details: [],
      }),
    });
    const { user } = open("/observatoire");
    await user.click(await screen.findByRole("button", { name: "Démarrer la surveillance" }));
    await user.click(screen.getByRole("button", { name: "Démarrer" }));
    expect(
      await screen.findByText("Une autre surveillance utilise cette base."),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Annuler" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("stops the monitoring and checks everything on demand", async () => {
    const server = serve({
      "POST /monitoring/stop": stopped(),
      "POST /monitoring/check-all": { sources: 6 },
    });
    const { user } = open("/observatoire");
    await user.click(await screen.findByRole("button", { name: "Tout vérifier" }));
    expect(await screen.findByText("Vérification lancée sur 6 sources.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Arrêter la surveillance" }));
    await waitFor(() => expect(server.count("POST", "/monitoring/stop")).toBe(1));
  });

  it("does not offer to start when another process already watches", async () => {
    serve({
      "GET /monitoring": {
        ...stopped(),
        external: { kind: "cli", pid: 12, started_at: "2026-12-15T10:00:00Z" },
      },
    });
    open("/observatoire");
    expect(await screen.findByRole("button", { name: "Démarrer la surveillance" })).toBeDisabled();
    expect(screen.getByText(/vigie watch/)).toBeInTheDocument();
  });

  it("invites to add a first source when there is none", async () => {
    const overview = answer("/overview?period=2h");
    serve({
      "GET /overview": {
        ...overview,
        sources: [],
        overview: { ...overview.overview, configured: 0, enabled: 0 },
      },
    });
    open("/observatoire");
    expect(await screen.findByText("Ajoutez votre première source.")).toBeInTheDocument();
    expect(screen.queryByText("Horizon de surveillance")).not.toBeInTheDocument();
  });

  it("shows the error of the server instead of invented values", async () => {
    serve({
      "GET /overview": new Refusal(500, {
        code: "internal",
        message: "Erreur interne.",
        details: [],
      }),
    });
    open("/observatoire");
    expect(await screen.findByText("Erreur interne.")).toBeInTheDocument();
    expect(screen.queryByText("Sources disponibles")).not.toBeInTheDocument();
  });

  it("gives the values of the latency chart as a table", async () => {
    serve();
    const { user } = open("/observatoire");
    await user.click(await screen.findByText("Voir les valeurs en tableau"));
    const table = screen.getByRole("table", { name: /latence/i });
    expect(within(table).getAllByRole("row").length).toBeGreaterThan(10);
  });
});
