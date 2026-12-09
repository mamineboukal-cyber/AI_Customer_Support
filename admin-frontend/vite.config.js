import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In dev, the admin page is served by Vite (port 5174, next to the customer page on
// 5173) and every /admin request is forwarded to FastAPI on port 8000. The browser
// then sees one origin, so the backend needs no CORS configuration.
const API = "http://127.0.0.1:8000";

// Tests show dates: run them in UTC so they pass on any machine.
if (process.env.VITEST) process.env.TZ = "UTC";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5174,
    strictPort: true,
    proxy: {
      "/admin": API,
    },
  },
  test: {
    environment: "jsdom",
    setupFiles: "./src/test-setup.js",
  },
});
