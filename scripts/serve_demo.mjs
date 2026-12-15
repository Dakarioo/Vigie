// Serve the compiled public demonstration the way GitHub Pages does: files only, under /Vigie/,
// with the exact case of their names, and « 404 » for anything else.
//
//   node scripts/serve_demo.mjs [port]        (after « npm run build:demo »)
import { readdirSync, readFileSync } from "node:fs";
import { createServer } from "node:http";
import { extname, join, resolve } from "node:path";
import { gzipSync } from "node:zlib";

const BASE = "/Vigie/";
const FOLDER = resolve(import.meta.dirname, "../frontend/dist-demo");
const TYPES = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".svg": "image/svg+xml",
  ".webp": "image/webp",
  ".woff2": "font/woff2",
  ".ico": "image/x-icon",
  ".txt": "text/plain; charset=utf-8",
};
const COMPRESSED = new Set([".html", ".js", ".css", ".json", ".svg", ".txt"]);

// The list of the real names makes the comparison sensitive to the case, also on Windows.
const files = new Map(
  readdirSync(FOLDER, { recursive: true, withFileTypes: true })
    .filter((entry) => entry.isFile())
    .map((entry) => join(entry.parentPath, entry.name))
    .map((path) => [path.slice(FOLDER.length + 1).replaceAll("\\", "/"), path]),
);

const port = Number(process.argv[2] ?? 8780);
createServer((request, response) => {
  const { pathname } = new URL(request.url ?? "/", "http://localhost");
  if (pathname === BASE.slice(0, -1)) {
    response.writeHead(301, { Location: BASE }).end();
    return;
  }
  const name = pathname.startsWith(BASE) ? pathname.slice(BASE.length) || "index.html" : "";
  const path = files.get(decodeURIComponent(name));
  if (!path || (request.method !== "GET" && request.method !== "HEAD")) {
    response.writeHead(404, { "Content-Type": "text/plain" }).end("Not found");
    return;
  }
  const extension = extname(path);
  const gzip =
    COMPRESSED.has(extension) && (request.headers["accept-encoding"] ?? "").includes("gzip");
  const content = readFileSync(path);
  response.writeHead(200, {
    "Content-Type": TYPES[extension] ?? "application/octet-stream",
    "Cache-Control": "max-age=600",
    ...(gzip && { "Content-Encoding": "gzip" }),
  });
  response.end(gzip ? gzipSync(content) : content);
}).listen(port, "127.0.0.1", () => console.log(`http://127.0.0.1:${port}${BASE}`));
