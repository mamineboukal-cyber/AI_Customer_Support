// 👍 / 👎 under the bot's replies: PUT /chat/{session}/messages/{id}/rating.
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "./App";
import { rateMessage, ChatError } from "./api";
import { loadChat } from "./storage";

const CHAT_KEY = "moroccotech-chat-v1";
const VISITOR_KEY = "moroccotech-visitor-v1";
const V = "11111111-1111-4111-8111-111111111111";
const S = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
const time = "2026-12-09T10:00:00.000Z";

const json = (data, status = 200) => new Response(JSON.stringify(data), { status });

// /settings and polls answer nothing new; each rating answers from `ratings` in turn.
function fakeServer(ratings = []) {
  const queue = [...ratings];
  const puts = [];
  vi.stubGlobal(
    "fetch",
    vi.fn((url, options = {}) => {
      if (url === "/settings") return Promise.resolve(json({}));
      if (options.method === "PUT") {
        const body = JSON.parse(options.body);
        puts.push({ url, body });
        const answer = queue.length > 1 ? queue.shift() : queue[0];
        if (typeof answer === "number") return Promise.resolve(json({ detail: "x" }, answer));
        return Promise.resolve(json({ message_id: 5, rating: answer === undefined ? body.rating : answer }));
      }
      if (url.startsWith("/chat/")) return Promise.resolve(json({ messages: [], has_more: false, mode: "bot" }));
      return Promise.reject(new TypeError(`unexpected ${url}`));
    }),
  );
  return puts;
}

function savedChat(extra = []) {
  localStorage.setItem(VISITOR_KEY, V);
  localStorage.setItem(
    CHAT_KEY,
    JSON.stringify({
      sessionId: S,
      cursor: 7,
      messages: [
        { id: "g", role: "bot", text: "", time, greeting: true },
        { id: "q", role: "user", text: "Delivery to Tangier?", time, serverId: 4 },
        { id: "r", role: "bot", text: "2 to 3 business days.", time, kind: "normal", serverId: 5 },
        ...extra,
      ],
    }),
  );
}

function reply(text) {
  return screen.getByText(text).closest("li");
}

beforeEach(() => localStorage.clear());
afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

describe("rating a reply", () => {
  test("only stored bot replies get the buttons", () => {
    fakeServer();
    savedChat([
      { id: "a", role: "bot", text: "A team member here.", time, serverId: 6, byAdmin: true },
      { id: "e", role: "bot", text: "Something went wrong.", time, kind: "error", serverId: 7 },
      { id: "old", role: "bot", text: "From an older page.", time },
    ]);
    render(<App />);
    expect(within(reply("2 to 3 business days.")).getByRole("group", { name: "Was this answer helpful?" })).toBeInTheDocument();
    for (const text of ["Delivery to Tangier?", "A team member here.", "Something went wrong.", "From an older page."]) {
      expect(within(reply(text)).queryByRole("button", { name: "Helpful" })).not.toBeInTheDocument();
    }
    expect(screen.getAllByRole("button", { name: "Helpful" })).toHaveLength(1); // not on the greeting
  });

  test("👍 is sent, shown pressed and kept after a reload; pressing it again takes it back", async () => {
    const puts = fakeServer();
    savedChat();
    const { unmount } = render(<App />);
    const up = within(reply("2 to 3 business days.")).getByRole("button", { name: "Helpful" });
    expect(up).toHaveAttribute("aria-pressed", "false");

    await userEvent.click(up);
    expect(up).toHaveAttribute("aria-pressed", "true");
    await waitFor(() => expect(puts).toHaveLength(1));
    expect(puts[0]).toEqual({ url: `/chat/${S}/messages/5/rating`, body: { visitor_id: V, rating: "up" } });
    await waitFor(() => expect(loadChat().messages.find((m) => m.id === "r").rating).toBe("up"));

    unmount();
    render(<App />);
    const again = within(reply("2 to 3 business days.")).getByRole("button", { name: "Helpful" });
    expect(again).toHaveAttribute("aria-pressed", "true");
    await userEvent.click(again);
    expect(again).toHaveAttribute("aria-pressed", "false");
    await waitFor(() => expect(puts.at(-1).body.rating).toBeNull());
  });

  test("👎 replaces 👍", async () => {
    const puts = fakeServer();
    savedChat();
    render(<App />);
    const buttons = within(reply("2 to 3 business days."));
    await userEvent.click(buttons.getByRole("button", { name: "Helpful" }));
    await userEvent.click(buttons.getByRole("button", { name: "Not helpful" }));
    expect(buttons.getByRole("button", { name: "Not helpful" })).toHaveAttribute("aria-pressed", "true");
    expect(buttons.getByRole("button", { name: "Helpful" })).toHaveAttribute("aria-pressed", "false");
    await waitFor(() => expect(puts.map((p) => p.body.rating)).toEqual(["up", "down"]));
  });

  test("a refused rating goes back and says so", async () => {
    fakeServer([500]);
    savedChat();
    render(<App />);
    const buttons = within(reply("2 to 3 business days."));
    await userEvent.click(buttons.getByRole("button", { name: "Not helpful" }));
    expect(await buttons.findByRole("status")).toHaveTextContent("Your rating was not saved.");
    expect(buttons.getByRole("button", { name: "Not helpful" })).toHaveAttribute("aria-pressed", "false");
  });
});

describe("rateMessage", () => {
  test("refuses an answer without a known rating", async () => {
    vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(json({ message_id: 5, rating: "great" }))));
    await expect(rateMessage(S, V, 5, "up")).rejects.toBeInstanceOf(ChatError);
  });

  test("passes the HTTP status on", async () => {
    vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(json({ detail: "conversation not found" }, 404))));
    await expect(rateMessage(S, V, 5, null)).rejects.toMatchObject({ status: 404 });
  });
});
