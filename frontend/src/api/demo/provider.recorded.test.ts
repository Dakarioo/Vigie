import { beforeAll, beforeEach, describe, expect, it } from "vitest";

import { network, samples } from "../../test/recorded";
import { sendToRecords } from "./provider";
import { openManifest, recorded, showState } from "./recorded";

const ask = (path: string, init?: RequestInit) =>
  sendToRecords(new Request(`http://localhost/api/v1${path}`, init));

beforeEach(async () => {
  await openManifest();
});

/** What the demonstration adds to a file, so that nobody takes it for a real export. */
const withoutProvenance = (path: string, body: unknown) => {
  if (path.startsWith("/exports/") && path.includes("format=csv")) {
    const lines = (body as string).split("\n");
    expect(lines.shift()).toMatch(/,provenance$/);
    expect(lines.pop()).toBe("");
    for (const line of lines) expect(line).toMatch(/,demonstration$/);
    return (body as string).replace(/,(provenance|demonstration)$/gm, "");
  }
  if (path.startsWith("/exports/")) {
    const { provenance, ...rest } = body as Record<string, unknown>;
    expect(provenance).toMatchObject({ kind: "demonstration" });
    return rest;
  }
  if (path.includes("/report")) return (body as string).replace(/\n\n## Provenance\n[^]*$/, "\n");
  return body;
};

describe("the records answer like the real API", () => {
  it.each(samples.map((sample) => [sample.state, sample.path, sample] as const))(
    "%s %s",
    async (state, path, sample) => {
      await showState(state);
      const response = await ask(path);
      expect(response.status).toBe(sample.status);
      const isJson = response.headers.get("Content-Type")?.startsWith("application/json");
      const body: unknown = isJson ? await response.json() : await response.text();
      if (sample.status !== 200) {
        expect(body).toMatchObject({ error: { code: "not_found" } });
        return;
      }
      const expected = path.includes("/report")
        ? `${(sample.body as string).trimEnd()}\n`
        : sample.body;
      expect(withoutProvenance(path, body)).toEqual(expected);
    },
  );
});

describe("the manifest", () => {
  it("describes seven scenarios and where each one leads", () => {
    const { scenarios, states } = recorded();
    expect(scenarios.map((item) => item.label)).toEqual([
      "Horizon stable",
      "Mutation de schéma",
      "Source indisponible",
      "Baisse de volumétrie",
      "Ralentissement",
      "Retour à la normale",
      "Période non observée",
    ]);
    for (const state of Object.values(states)) {
      for (const step of state.steps) expect(states).toHaveProperty(step.to);
    }
  });

  it("is refused when its format is unknown", async () => {
    const { default: first, ...manifest } = recorded();
    const real = globalThis.fetch;
    globalThis.fetch = () =>
      Promise.resolve(Response.json({ ...manifest, default: first, format: 99 }));
    await expect(openManifest()).rejects.toThrow("Le manifeste de la démonstration est inconnu.");
    globalThis.fetch = real;
  });
});

describe("the address", () => {
  it("keeps the scenario, and ignores an unknown one", async () => {
    await showState("interruption");
    expect(window.location.search).toBe("?scenario=interruption");
    await showState("stable");
    expect(window.location.search).toBe("");
    window.history.replaceState(null, "", "/?scenario=volume#/incidents");
    await openManifest();
    expect(await (await ask("/incidents?state=open")).json()).toMatchObject({ total: 1 });
    window.history.replaceState(null, "", "/?scenario=constructor");
    await openManifest();
    expect(window.location.search).toBe("");
    await expect(showState("inconnu")).rejects.toThrow("Ce scénario n'existe pas.");
  });
});

describe("what needs the local version", () => {
  beforeAll(() => {
    network.calls = [];
  });

  it.each(["/monitoring/start", "/sources", "/incidents/1/acknowledge", "/config/import"])(
    "is refused: POST %s",
    async (path) => {
      const before = network.calls.length;
      const response = await ask(path, { method: "POST", body: "{}" });
      expect(response.status).toBe(403);
      expect(await response.json()).toMatchObject({ error: { code: "local_only" } });
      expect(network.calls).toHaveLength(before);
    },
  );
});

it("only reads the files of the site, each of them once", async () => {
  await showState("mutation");
  await ask("/sources/catalogue/checks");
  await ask("/sources/stations/checks");
  await ask("/exports/checks?format=json");
  expect(network.calls.every((address) => /^\/demo\/[\w-]+\.json$/.test(address))).toBe(true);
  expect(new Set(network.calls).size).toBe(network.calls.length);
});
