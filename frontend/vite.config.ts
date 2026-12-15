import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

/** Server started by « vigie app » or scripts/start-dev. */
const server = process.env.VIGIE_SERVER ?? "http://127.0.0.1:8710";

export default defineConfig({
  plugins: [react()],
  build: {
    outDir: "../src/vigie_server/static",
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
    proxy: {
      "/api": { target: server, changeOrigin: true },
      "/session": { target: server, changeOrigin: true },
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["src/test/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
    css: false,
    coverage: {
      provider: "v8",
      include: ["src/**/*.{ts,tsx}"],
      exclude: ["src/**/*.test.*", "src/test/**", "src/api/schema.d.ts", "src/main.tsx"],
      reporter: ["text-summary", "text"],
    },
  },
});
