import { afterEach, describe, expect, it, vi } from "vitest";
import STRINGS from "./strings";

// API_PORT (vite.config.js): the API's port in development, 8000 when it is not set.
describe("API_PORT", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.resetModules();
  });

  it("forwards /admin to 8000 when API_PORT is not set", async () => {
    vi.stubEnv("API_PORT", "");
    const { default: config } = await import("../vite.config.js");
    expect(config.server.proxy["/admin"]).toBe("http://127.0.0.1:8000");
    expect(config.define.__API_PORT__).toBe('"8000"');
  });

  it("forwards /admin to API_PORT when it is set", async () => {
    vi.stubEnv("API_PORT", "8123");
    const { default: config } = await import("../vite.config.js");
    expect(config.server.proxy["/admin"]).toBe("http://127.0.0.1:8123");
    expect(config.define.__API_PORT__).toBe('"8123"');
  });

  it("names the port in the message shown when the API cannot be reached", () => {
    // the tests run without API_PORT: the default port
    expect(STRINGS.errors.network).toBe("the server could not be reached. Is the API running on 127.0.0.1:8000?");
  });
});
