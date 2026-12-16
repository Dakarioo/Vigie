import { screen, waitFor, within } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";

import { FakeEventSource } from "../test/events";
import { answer, serve } from "../test/server";

/** The space is read once, from the address, when the page is loaded. */
beforeEach(() => {
  vi.resetModules();
  window.history.replaceState(null, "", "/demo/observatoire");
  return () => window.history.replaceState(null, "", "/");
});

it("prepares the demonstration, then shows its data as simulated", async () => {
  let started = false;
  const ready = answer("/demo");
  const server = serve({
    "GET /demo": () => (started ? ready : { ...ready, state: "off", progress: 0 }),
    "POST /demo/start": () => {
      started = true;
      return { ...ready, state: "preparing", progress: 0.4 };
    },
    "POST /demo/events/marees-coupure": ready,
  });
  const { open } = await import("../test/render");
  const { user } = open("/observatoire");
  expect(await screen.findByText("Préparation de la démonstration")).toBeInTheDocument();
  expect(await screen.findByRole("heading", { level: 1, name: "Observatoire" })).toBeVisible();
  expect(screen.getByText(/Six sources simulées sur cet ordinateur/)).toBeInTheDocument();
  expect(server.count("POST", "/demo/start")).toBe(1);

  await user.click(screen.getByRole("button", { name: "Provoquer un événement" }));
  const dialog = screen.getByRole("dialog");
  await user.click(within(dialog).getByRole("button", { name: "Rétablir le service" }));
  await waitFor(() =>
    expect(server.last("POST", "/demo/events/marees-coupure")?.body).toEqual({ active: false }),
  );
});

it("closes the pages before leaving, and does not prepare the demonstration again", async () => {
  const ready = answer("/demo");
  let stopped = false;
  const server = serve({
    "GET /demo": () => ({ ...ready, state: stopped ? "off" : "ready" }),
    "POST /demo/stop": () => {
      expect(FakeEventSource.last.closed).toBe(true);
      stopped = true;
      return { ...ready, state: "off" };
    },
  });
  const { open } = await import("../test/render");
  const { user } = open("/observatoire");
  expect(await screen.findByRole("heading", { level: 1, name: "Observatoire" })).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Quitter" }));
  expect(await screen.findByText("Fermeture de la démonstration")).toBeInTheDocument();
  await waitFor(() => expect(stopped).toBe(true));
  // jsdom cannot change page: this one stays, and nothing more may be asked for it.
  await new Promise((done) => setTimeout(done, 300));
  expect(server.calls.at(-1)).toMatchObject({ method: "POST", path: "/demo/stop" });
  expect(server.count("POST", "/demo/start")).toBe(0);
});

it("starts the demonstration again with new pages", async () => {
  const ready = answer("/demo");
  const server = serve({
    "GET /demo": ready,
    "POST /demo/reset": { ...ready, state: "preparing", progress: 0 },
  });
  const { open } = await import("../test/render");
  const { user } = open("/observatoire");
  await screen.findByRole("heading", { level: 1, name: "Observatoire" });
  await waitFor(() => expect(server.count("GET", "/overview")).toBe(1));
  await user.click(screen.getByRole("button", { name: "Réinitialiser" }));
  expect(await screen.findByText("Préparation de la démonstration")).toBeInTheDocument();
  expect(await screen.findByRole("heading", { level: 1, name: "Observatoire" })).toBeVisible();
  await waitFor(() => expect(server.count("GET", "/overview")).toBe(2));
});

it("reads the simulated data only, never the sources of the user", async () => {
  const addresses: string[] = [];
  serve();
  const recordedFetch = globalThis.fetch;
  vi.stubGlobal("fetch", (address: string, init: RequestInit) => {
    addresses.push(new URL(address).pathname);
    return recordedFetch(address, init);
  });
  const { open } = await import("../test/render");
  open("/sources");
  expect(await screen.findByRole("link", { name: "Marées" })).toBeInTheDocument();
  const others = addresses.filter((path) => !path.startsWith("/api/demo/v1/"));
  expect(new Set(others)).toEqual(new Set(["/api/v1/demo"]));
});
