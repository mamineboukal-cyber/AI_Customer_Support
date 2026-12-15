import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In dev, the admin page is served by Vite (port 5174, next to the customer page on
// 5173) and every /admin request is forwarded to FastAPI on port API_PORT (8000 when
// it is not set; start.sh exports it from the environment or .env). The browser then
// sees one origin, so the backend needs no CORS configuration.
export const API_PORT = process.env.API_PORT || "8000";
const API = `http://127.0.0.1:${API_PORT}`;

// Tests run in UTC unless TZ is set, so a run under another zone (TZ=Asia/Tokyo npm test)
// checks that nothing depends on the machine's time zone.
if (process.env.VITEST) process.env.TZ ||= "UTC";

export default defineConfig({
  plugins: [react()],
  publicDir: "../shared/public",
  resolve: { dedupe: ["react", "react-dom"] },
  // the port named in the "server could not be reached" message (src/strings.js)
  define: { __API_PORT__: JSON.stringify(API_PORT) },
  server: {
    fs: { allow: [".", "../shared"] },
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
