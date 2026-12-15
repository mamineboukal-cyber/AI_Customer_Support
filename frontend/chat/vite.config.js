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

export default defineConfig({
  plugins: [react()],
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
