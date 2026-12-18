import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "./App";
import STRINGS from "./strings";
import { isEmbedded } from "./embed";

// GET /settings fails (the page keeps its own texts); POST /chat answers at once.
function answeringFetch(reply = "Hello from Zelli") {
  vi.stubGlobal(
    "fetch",
    vi.fn((url) =>
      url === "/chat"
        ? Promise.resolve(new Response(JSON.stringify({ reply, session_id: "A", handoff: false }), { status: 200 }))
        : Promise.reject(new TypeError("not in this test")),
    ),
  );
}

function sentToParent() {
  return window.parent.postMessage.mock.calls.map(([data, target]) => ({ data, target }));
}

beforeEach(() => {
  vi.spyOn(window.parent, "postMessage").mockImplementation(() => {});
});

afterEach(() => {
  window.history.replaceState(null, "", "/");
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("isEmbedded", () => {
  test.each([
    ["?embed=1", true],
    ["?x=2&embed=1", true],
    ["", false],
    ["?embed=0", false],
    ["?embed=true", false],
  ])("%j gives %s", (search, expected) => {
    expect(isEmbedded(search)).toBe(expected);
  });
});

describe("embed mode (?embed=1)", () => {
  beforeEach(() => window.history.replaceState(null, "", "/?embed=1"));

  test("shows only the chat card, with brand, name, New chat and a close button", () => {
    render(<App />);

    expect(screen.getByRole("img", { name: STRINGS.title })).toBeInTheDocument();
    expect(screen.getByText(STRINGS.botName)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: STRINGS.newChat })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: STRINGS.closeChat })).toBeInTheDocument();
    for (const title of ["Delivery", "Product stock", "Returns", "Payment"]) {
      expect(screen.getByRole("button", { name: title })).toBeEnabled();
    }
    expect(screen.queryByText("Quick questions")).toBeNull();
    expect(screen.queryByText("Store information")).toBeNull();
    expect(document.documentElement).toHaveClass("embed");
  });

  test("the close button tells the parent page to close", async () => {
    render(<App />);

    await userEvent.click(screen.getByRole("button", { name: STRINGS.closeChat }));

    expect(sentToParent()).toEqual([{ data: { source: "polychat", type: "close" }, target: "*" }]);
  });

  test("Esc inside the chat tells the parent page to close", async () => {
    render(<App />);

    await userEvent.keyboard("{Escape}");

    expect(sentToParent()).toContainEqual({ data: { source: "polychat", type: "close" }, target: "*" });
  });

  test("a bot reply is announced to the parent page, the greeting is not", async () => {
    answeringFetch();
    render(<App />);
    expect(sentToParent()).toEqual([]);

    await userEvent.type(screen.getByRole("textbox", { name: STRINGS.inputLabel }), "hi{Enter}");

    expect(await screen.findByText("Hello from Zelli")).toBeInTheDocument();
    await waitFor(() =>
      expect(sentToParent()).toEqual([{ data: { source: "polychat", type: "message" }, target: "*" }]),
    );
  });
});

describe("without ?embed", () => {
  test("the standalone page has topics, no side panels or close button, and no parent events", async () => {
    answeringFetch();
    render(<App />);

    expect(screen.queryByRole("button", { name: STRINGS.closeChat })).toBeNull();
    for (const title of ["Delivery", "Product stock", "Returns", "Payment"]) {
      expect(screen.getByRole("button", { name: title })).toBeEnabled();
    }
    expect(screen.queryByText("Quick questions")).toBeNull();
    expect(screen.queryByText("Store information")).toBeNull();
    expect(document.documentElement).not.toHaveClass("embed");

    await userEvent.type(screen.getByRole("textbox", { name: STRINGS.inputLabel }), "hi{Enter}");
    expect(await screen.findByText("Hello from Zelli")).toBeInTheDocument();
    await userEvent.keyboard("{Escape}");

    expect(sentToParent()).toEqual([]);
  });
});
