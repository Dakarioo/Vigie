/**
 * The compiled application, with its real server, its real engine and its own database. Each test
 * starts « vigie app » in a temporary folder, next to a small source that it controls.
 */
import { execFileSync, spawn, type ChildProcess } from "node:child_process";
import { existsSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { createServer, type Server } from "node:http";
import type { AddressInfo } from "node:net";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

import { test as base, expect, type Page } from "@playwright/test";

const windows = process.platform === "win32";
const local = resolve(
  import.meta.dirname,
  "../..",
  windows ? ".venv/Scripts/vigie.exe" : ".venv/bin/vigie",
);
const COMMAND = process.env.VIGIE_COMMAND ?? (existsSync(local) ? local : "vigie");

/** Source of data whose answer changes when the test decides it. */
export class SimulatedSource {
  status = 200;
  hits = 0;
  /** Authentication received with the last request. */
  authorization: string | undefined;
  document: unknown = SimulatedSource.catalogue();
  private constructor(private readonly server: Server) {}

  static catalogue(count = 20, changes: Record<string, unknown> = {}) {
    const products = Array.from({ length: count }, (_, index) => ({
      id: index + 1,
      name: `Produit ${index + 1}`,
      price: 4.5 + index,
      ...changes,
    }));
    return { total: count, products };
  }

  static async start(): Promise<SimulatedSource> {
    const server = createServer((request, response) => {
      source.hits += 1;
      source.authorization = request.headers.authorization;
      response.writeHead(source.status, { "Content-Type": "application/json" });
      response.end(source.status === 200 ? JSON.stringify(source.document) : "");
    });
    const source = new SimulatedSource(server);
    await new Promise<void>((done) => server.listen(0, "127.0.0.1", done));
    return source;
  }

  get port() {
    return (this.server.address() as AddressInfo).port;
  }

  get url() {
    return `http://127.0.0.1:${this.port}/catalogue.json`;
  }

  async stop() {
    this.server.closeAllConnections();
    await new Promise((done) => this.server.close(done));
  }
}

async function freePort(): Promise<number> {
  const server = createServer();
  await new Promise<void>((done) => server.listen(0, "127.0.0.1", done));
  const { port } = server.address() as AddressInfo;
  await new Promise((done) => server.close(done));
  return port;
}

/** Given to the engine by the environment, like a real key. It must never come out. */
export const SECRET = "jeton-tres-secret-4f1c";

export class Vigie {
  readonly folder = mkdtempSync(join(tmpdir(), "vigie-e2e-"));
  port = 0;
  token = "";
  output = "";
  private process: ChildProcess | undefined;

  constructor(readonly source: SimulatedSource) {
    // The only local address that the engine accepts: the port of the simulated source.
    writeFileSync(
      join(this.folder, "vigie.yaml"),
      `version: 1\nsettings:\n  database: vigie.db\n  log_file: vigie.log\n  demo_server_port: ${source.port}\n`,
    );
  }

  get origin() {
    return `http://127.0.0.1:${this.port}`;
  }

  async start() {
    this.port = await freePort();
    this.output = "";
    const child = spawn(COMMAND, ["app", "--no-browser", "--port", String(this.port)], {
      cwd: this.folder,
      env: {
        ...process.env,
        PYTHONUNBUFFERED: "1",
        PYTHONUTF8: "1",
        VIGIE_DATABASE: "",
        VIGIE_E2E_KEY: SECRET,
      },
    });
    this.process = child;
    await new Promise<void>((done, fail) => {
      const read = (chunk: Buffer) => {
        this.output += chunk.toString();
        const token = /token=([\w-]+)/.exec(this.output)?.[1];
        if (token && this.output.includes("Ctrl+C")) {
          this.token = token;
          done();
        }
      };
      child.stdout.on("data", read);
      child.stderr.on("data", read);
      child.on("error", fail);
      child.on("exit", (code) => fail(new Error(`vigie app stopped (${code}): ${this.output}`)));
    });
  }

  async stop() {
    const child = this.process;
    this.process = undefined;
    if (!child?.pid || child.exitCode !== null) return;
    const closed = new Promise((done) => child.once("exit", done));
    // On Windows, the command is a launcher: its children must be stopped with it.
    if (windows) {
      try {
        execFileSync("taskkill", ["/pid", String(child.pid), "/T", "/F"], { stdio: "ignore" });
      } catch {
        // One of them may have ended by itself in the meantime. The end is awaited below anyway.
      }
    } else child.kill("SIGINT");
    await closed;
  }

  /** Same exchange as the address displayed in the terminal. */
  async open(page: Page, path = "/observatoire") {
    await page.goto(`${this.origin}/session?token=${this.token}`);
    await page.goto(this.origin + path);
  }

  async dispose() {
    await this.stop();
    rmSync(this.folder, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 });
  }
}

interface Fixtures {
  source: SimulatedSource;
  vigie: Vigie;
  problems: string[];
}

export const test = base.extend<Fixtures>({
  // eslint-disable-next-line no-empty-pattern
  source: async ({}, provide) => {
    const source = await SimulatedSource.start();
    await provide(source);
    await source.stop();
  },
  vigie: async ({ source }, provide) => {
    const vigie = new Vigie(source);
    await vigie.start();
    await provide(vigie);
    await vigie.dispose();
  },
  /** Errors of the page. A journey that expects one removes it from the list. */
  problems: [
    // Depends on the server so that the page is judged before its server is stopped.
    async ({ page, vigie }, provide) => {
      const problems: string[] = [];
      page.on("console", (message) => {
        if (message.type() === "error") problems.push(message.text());
      });
      page.on("pageerror", (error) => problems.push(error.message));
      await provide(problems);
      expect(problems, `errors in the page, server output: ${vigie.output}`).toEqual([]);
    },
    { auto: true },
  ],
});

export { expect };

/** Register the simulated source through the interface, like a person would. */
export async function addSource(page: Page, vigie: Vigie, name = "Catalogue") {
  await vigie.open(page, "/sources/nouvelle");
  await page.getByLabel("Nom", { exact: true }).fill(name);
  await page.getByLabel("Adresse").fill(vigie.source.url);
  await page.getByLabel("Fréquence de vérification").fill("10s");
  await page.getByRole("button", { name: "Enregistrer la source" }).click();
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
}

export async function checkNow(page: Page) {
  await page.getByRole("button", { name: "Vérifier maintenant" }).click();
  await expect(page.getByText(/^Vérification terminée/).last()).toBeVisible();
}
