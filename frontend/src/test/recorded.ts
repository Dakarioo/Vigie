/** Public demonstration: the files written by scripts/generate_demo_data.py, read like on the site. */
import { beforeEach, vi } from "vitest";

export interface Sample {
  state: string;
  path: string;
  status: number;
  body: unknown;
}

const parity = import.meta.glob<Sample[]>("../../demo-data/parity.json", {
  eager: true,
  import: "default",
});
const files = import.meta.glob<string>("../../demo-data/site/*.json", {
  query: "?raw",
  import: "default",
});

const [recordedSamples] = Object.values(parity);
if (!recordedSamples) {
  throw new Error(
    "Données de démonstration absentes : lancez « python scripts/generate_demo_data.py » à la racine du dépôt.",
  );
}

/** Requests answered by the real API during the recording. */
export const samples = recordedSamples;

/** Addresses read by the page, and those that must fail. */
export const network = { calls: [] as string[], broken: new Set<string>() };

beforeEach(() => {
  network.calls = [];
  network.broken.clear();
  vi.stubGlobal(
    "fetch",
    vi.fn(async (address: string, init?: RequestInit) => {
      network.calls.push(address);
      const name = address.replace(/^\/demo\//, "");
      if (init?.method || name === address || name.includes("/")) {
        throw new Error(`Requête interdite dans la démonstration : ${address}`);
      }
      if (network.broken.has(name)) throw new TypeError("Failed to fetch");
      const read = files[`../../demo-data/site/${name}`];
      return read ? new Response(await read()) : new Response("", { status: 404 });
    }),
  );
  window.history.replaceState(null, "", "/");
});
