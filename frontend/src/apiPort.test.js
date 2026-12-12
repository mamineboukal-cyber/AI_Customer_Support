import { afterEach, describe, expect, it, vi } from "vitest";

// API_PORT (vite.config.js): the API's port in development, 8000 when it is not set.
describe("API_PORT", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.resetModules();
  });

  it.each([["", "8000"], ["8123", "8123"]])("API_PORT=%j forwards the API routes to %s", async (value, port) => {
    vi.stubEnv("API_PORT", value);
    const { default: config } = await import("../vite.config.js");
    for (const route of ["/chat", "/settings", "/health"]) {
      expect(config.server.proxy[route]).toBe(`http://127.0.0.1:${port}`);
    }
  });
});
