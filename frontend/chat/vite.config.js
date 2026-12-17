import { readdirSync, readFileSync, statSync } from "node:fs";
import { extname, join, relative, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In dev, the page is served by Vite (port 5173) and API calls are forwarded
// to FastAPI on port API_PORT (8000 when it is not set; start.sh exports it from the
// environment or .env), so the browser sees one origin and no CORS is needed.
export const API_PORT = process.env.API_PORT || "8000";
const API = `http://127.0.0.1:${API_PORT}`;

// Tests run in UTC unless TZ is set, so a run under another zone (TZ=Asia/Tokyo npm test)
// checks that nothing depends on the machine's time zone.
if (process.env.VITEST) process.env.TZ ||= "UTC";

// The chat's own static files (public/: widget.js, demo/store.html). publicDir is
// already ../shared/public (brand assets shared with the dashboard) and Vite takes
// only one, so this plugin serves public/ as it is in dev and copies it into dist
// on build. Files are sent untouched, never through Vite's HTML or JS transforms.
// Resolved when the plugin runs: the tests import this file under jsdom, where
// import.meta.url is not a file: URL.
const chatPublic = () => fileURLToPath(new URL("./public", import.meta.url));
const TYPES = { ".js": "text/javascript", ".html": "text/html", ".css": "text/css" };

function listFiles(dir) {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const path = join(dir, entry.name);
    return entry.isDirectory() ? listFiles(path) : [path];
  });
}

function chatPublicFiles() {
  return {
    name: "chat-public-files",
    configureServer(server) {
      const CHAT_PUBLIC = chatPublic();
      server.middlewares.use((req, res, next) => {
        let file;
        try {
          file = resolve(CHAT_PUBLIC, `.${decodeURIComponent(new URL(req.url, "http://x").pathname)}`);
        } catch {
          return next();
        }
        if (!file.startsWith(CHAT_PUBLIC + sep)) return next();
        let stats;
        try {
          stats = statSync(file);
        } catch {
          return next();
        }
        if (!stats.isFile()) return next();
        res.setHeader("Content-Type", `${TYPES[extname(file)] ?? "application/octet-stream"}; charset=utf-8`);
        res.setHeader("Cache-Control", "no-cache");
        res.end(readFileSync(file));
      });
    },
    generateBundle() {
      const CHAT_PUBLIC = chatPublic();
      for (const file of listFiles(CHAT_PUBLIC)) {
        this.emitFile({
          type: "asset",
          fileName: relative(CHAT_PUBLIC, file).split(sep).join("/"),
          source: readFileSync(file),
        });
      }
    },
  };
}

export default defineConfig({
  plugins: [react(), chatPublicFiles()],
  publicDir: "../shared/public",
  resolve: { dedupe: ["react", "react-dom"] },
  server: {
    fs: { allow: [".", "../shared"] },
    proxy: {
      "/chat": API,
      "/settings": API,
      "/health": API,
    },
  },
  test: {
    environment: "jsdom",
    setupFiles: "./src/test-setup.js",
  },
});
