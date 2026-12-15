import { act, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { FakeEventSource } from "../test/events";
import { open } from "../test/render";
import { answer, Refusal, serve } from "../test/server";

describe("navigation", () => {
  it("goes from the home page to the six modules", async () => {
    serve();
    const { user, address } = open("/");
    await user.click(await screen.findByRole("link", { name: /Ouvrir l'Observatoire/ }));
    expect(await screen.findByRole("heading", { level: 1, name: "Observatoire" })).toBeVisible();
    for (const name of ["Sources", "Signaux", "Mutations", "Incidents", "Protocoles"]) {
      const navigation = screen.getByRole("navigation", { name: "Modules de surveillance" });
      await user.click(within(navigation).getByRole("link", { name: new RegExp(`^${name}`) }));
      expect(await screen.findByRole("heading", { level: 1, name })).toBeInTheDocument();
      expect(within(navigation).getByRole("link", { current: "page" })).toHaveTextContent(name);
    }
    expect(address()).toBe("/protocoles");
    expect(document.title).toBe("Protocoles · Vigie");
  });

  it("shows the state of the service, the active incidents and the version", async () => {
    serve();
    open("/a-propos");
    expect((await screen.findAllByText("Surveillance en cours"))[0]).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /^Incidents/ })).toHaveTextContent("4");
    expect((await screen.findAllByText(/0\.2\.0/))[0]).toBeInTheDocument();
  });

  it("explains an unknown address", async () => {
    serve();
    open("/nulle-part");
    expect(await screen.findByText("Cette page n'existe pas")).toBeInTheDocument();
  });

  it("asks for the session instead of showing empty pages", async () => {
    serve({
      "GET /demo": new Refusal(401, { code: "session", message: "Session requise.", details: [] }),
    });
    open("/observatoire");
    expect(await screen.findByText("Session à ouvrir")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { level: 1 })).not.toBeInTheDocument();
  });
});

describe("refresh", () => {
  it("reads the page again when the server reports a change, and never starts a check", async () => {
    const server = serve();
    open("/observatoire");
    await screen.findByText("Horizon de surveillance");
    const before = server.count("GET", "/overview");
    act(() => FakeEventSource.last.send("data"));
    await waitFor(() => expect(server.count("GET", "/overview")).toBeGreaterThan(before));
    expect(server.calls.filter((call) => call.method !== "GET")).toEqual([]);
  });

  it("says that the link is lost, then reads everything again", async () => {
    const server = serve();
    open("/observatoire");
    await screen.findByText("Horizon de surveillance");
    act(() => FakeEventSource.last.send("status", answer("/monitoring")));
    act(() => FakeEventSource.last.onerror?.());
    expect(await screen.findByText(/Le serveur local ne répond plus/)).toBeInTheDocument();
    const before = server.count("GET", "/overview");
    const lost = FakeEventSource.last;
    await waitFor(() => expect(FakeEventSource.last).not.toBe(lost), { timeout: 6000 });
    act(() => FakeEventSource.last.send("status", answer("/monitoring")));
    await waitFor(() => expect(server.count("GET", "/overview")).toBeGreaterThan(before));
    expect(screen.queryByText(/Le serveur local ne répond plus/)).not.toBeInTheDocument();
  }, 10_000);
});

it("keeps reading the local server when the connection to the Internet is lost", async () => {
  serve();
  const { user } = open("/sources");
  await screen.findByRole("row", { name: /Catalogue/ });
  act(() => void window.dispatchEvent(new Event("offline")));
  await user.click(screen.getByRole("link", { name: /^Incidents/ }));
  expect(await screen.findByRole("table", { name: "Incidents de la sélection" })).toBeVisible();
  act(() => void window.dispatchEvent(new Event("online")));
});
