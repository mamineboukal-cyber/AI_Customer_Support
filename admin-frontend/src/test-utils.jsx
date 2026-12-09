import { vi } from "vitest";
import { render } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { routes } from "./routes";

export function json(status, body) {
  return new Response(body === undefined ? null : JSON.stringify(body), { status });
}

// A fake server: `routes` maps "METHOD /path?query" to a list of responses served
// in turn (the last one repeats). A response can also be a function returning a
// promise, to hold a request open. Every call is recorded with its options.
export function server(map) {
  const calls = [];
  const fn = vi.fn(async (url, options = {}) => {
    const key = `${options.method ?? "GET"} ${url}`;
    calls.push(key);
    const queue = map[key];
    if (!queue) throw new Error(`unexpected request ${key}`);
    const next = queue.length > 1 ? queue.shift() : queue[0];
    return typeof next === "function" ? next() : next.clone();
  });
  vi.stubGlobal("fetch", fn);
  return {
    fn,
    calls,
    count: (key) => calls.filter((c) => c === key).length,
    body: (key) => {
      const call = fn.mock.calls.find(([url, o = {}]) => `${o.method ?? "GET"} ${url}` === key);
      return call ? JSON.parse(call[1].body) : undefined;
    },
  };
}

// Renders the whole dashboard at `path` with an in-memory router.
export function renderRoute(path) {
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  return { router, ...render(<RouterProvider router={router} />) };
}
