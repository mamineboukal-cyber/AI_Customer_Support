import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In dev, the page is served by Vite (port 5173) and API calls are forwarded
// to FastAPI on port 8000, so the browser sees one origin and no CORS is needed.
const API = "http://127.0.0.1:8000";

// Tests run in UTC unless TZ is set, so a run under another zone (TZ=Asia/Tokyo npm test)
// checks that nothing depends on the machine's time zone.
if (process.env.VITEST) process.env.TZ ||= "UTC";

export default defineConfig({
  plugins: [react()],
  server: {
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
