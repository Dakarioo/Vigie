import { existsSync, readdirSync, readFileSync } from "node:fs";

import react from "@vitejs/plugin-react";
import type { Plugin } from "vite";
import { defineConfig } from "vitest/config";

/** Server started by « vigie app » or scripts/start-dev. */
const server = process.env.VIGIE_SERVER ?? "http://127.0.0.1:8710";

/** Address of the public demonstration under https://dakarioo.github.io. */
const PAGES_BASE = "/Vigie/";

const DESCRIPTION =
  "Démonstration de Vigie, logiciel open source de surveillance des sources de données. Sources simulées, résultats calculés à l'avance par son moteur Python.";

/** GitHub Pages does not let a site choose its headers: the page carries its own policy. */
const POLICY = [
  "default-src 'none'",
  "script-src 'self'",
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data:",
  "font-src 'self'",
  "connect-src 'self'",
  "base-uri 'none'",
  "form-action 'none'",
].join("; ");

/** Files recorded by scripts/generate_demo_data.py, served under « demo/ ». */
function recordedData(): Plugin {
  const folder = new URL("demo-data/site/", import.meta.url);
  const names = () => {
    if (!existsSync(new URL("manifest.json", folder))) {
      throw new Error(
        "Données de démonstration absentes : lancez « python scripts/generate_demo_data.py » à la racine du dépôt.",
      );
    }
    return readdirSync(folder);
  };
  return {
    name: "vigie-recorded-data",
    configureServer({ middlewares, config }) {
      middlewares.use(`${config.base}demo`, (request, response, next) => {
        const name = (request.url ?? "").split("?")[0]?.slice(1) ?? "";
        if (!names().includes(name)) {
          next();
          return;
        }
        response.setHeader("Content-Type", "application/json");
        response.end(readFileSync(new URL(name, folder)));
      });
    },
    generateBundle() {
      for (const name of names()) {
        this.emitFile({
          type: "asset",
          fileName: `demo/${name}`,
          source: readFileSync(new URL(name, folder)),
        });
      }
    },
    transformIndexHtml: {
      order: "post",
      handler: (_html, { server: development }) => [
        ...(development
          ? []
          : [
              {
                tag: "meta",
                attrs: { "http-equiv": "Content-Security-Policy", content: POLICY },
                injectTo: "head-prepend" as const,
              },
            ]),
        { tag: "meta", attrs: { name: "referrer", content: "no-referrer" }, injectTo: "head" },
        {
          tag: "meta",
          attrs: { property: "og:title", content: "Vigie, démonstration" },
          injectTo: "head",
        },
        {
          tag: "meta",
          attrs: { property: "og:description", content: DESCRIPTION },
          injectTo: "head",
        },
      ],
    },
  };
}

const RECORDED_TESTS = "src/**/*.recorded.test.{ts,tsx}";

export default defineConfig(({ mode }) => {
  const demo = mode === "demo";
  return {
    base: demo ? PAGES_BASE : "/",
    // Two distributions, one code. This constant never contains a secret. The tests choose it for
    // each of their projects below.
    ...(!process.env.VITEST && {
      define: { "import.meta.env.VITE_APP_MODE": JSON.stringify(demo ? "demo" : "local") },
    }),
    plugins: [react(), ...(demo ? [recordedData()] : [])],
    build: {
      // The demonstration is never written into the Python package.
      outDir: demo ? "dist-demo" : "../src/vigie_server/static",
      emptyOutDir: true,
      // The content policy of the server only accepts files, never inlined modules.
      assetsInlineLimit: 0,
      modulePreload: { polyfill: false },
      target: "es2023",
      reportCompressedSize: true,
      // The licences of the bundled libraries are distributed with them.
      license: { fileName: "licences/bibliotheques.txt" },
    },
    server: {
      host: "127.0.0.1",
      port: 5174,
      strictPort: true,
      ...(!demo && {
        proxy: {
          "/api": { target: server, changeOrigin: true },
          "/session": { target: server, changeOrigin: true },
        },
      }),
    },
    test: {
      projects: [
        {
          extends: true,
          test: {
            name: "local",
            include: ["src/**/*.test.{ts,tsx}"],
            exclude: [RECORDED_TESTS],
            env: { VITE_APP_MODE: "local" },
            setupFiles: ["src/test/setup.ts"],
          },
        },
        {
          extends: true,
          test: {
            name: "demo",
            include: [RECORDED_TESTS],
            env: { VITE_APP_MODE: "demo" },
            setupFiles: ["src/test/setup.ts", "src/test/recorded.ts"],
          },
        },
      ],
      environment: "jsdom",
      globals: true,
      css: false,
      coverage: {
        provider: "v8",
        include: ["src/**/*.{ts,tsx}"],
        exclude: ["src/**/*.test.*", "src/test/**", "src/api/schema.d.ts", "src/main.tsx"],
        reporter: ["text-summary", "text"],
        // Below the measured values: the complete journeys cover what these tests leave aside.
        thresholds: { statements: 85, lines: 85, functions: 78, branches: 72 },
      },
    },
  };
});
