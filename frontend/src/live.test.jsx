// The page going live: texts from GET /settings, and polling
// GET /chat/{session}/messages for messages that came later (an admin's answer).
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { act, fireEvent, render, renderHook, screen } from "@testing-library/react";
import App from "./App";
import useChat, { MAX_BACKOFF_MS, POLL_FAST_MS, POLL_MS } from "./useChat";
import STRINGS from "./strings";

const CHAT_KEY = "moroccotech-chat-v1";
const VISITOR_KEY = "moroccotech-visitor-v1";
const V = "11111111-1111-4111-8111-111111111111";
const S = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
const time = "2026-12-09T10:00:00.000Z";

const json = (data, status = 200) => new Response(JSON.stringify(data), { status });

// A fake backend. Every route can be given a list of answers, used in order (the
// last one repeats): an object is sent as JSON, a number is an HTTP error status,
// an Error is a network failure, "never" never answers.
function fakeServer({ settings = [{}], polls = [{ messages: [], has_more: false }], chats = [] } = {}) {
  const queues = { settings: [...settings], polls: [...polls], chats: [...chats] };
  const requests = [];
  function next(name) {
    const queue = queues[name];
    const answer = queue.length > 1 ? queue.shift() : queue[0];
    if (answer === "never") return new Promise(() => {});
    if (answer instanceof Error) return Promise.reject(answer);
    if (typeof answer === "number") return Promise.resolve(json({ detail: "x" }, answer));
    return Promise.resolve(json(answer));
  }
  const fetchMock = vi.fn((url, options = {}) => {
    requests.push({ url, body: options.body ? JSON.parse(options.body) : null });
    if (url === "/settings") return next("settings");
    if (url === "/chat") return next("chats");
    if (url.startsWith("/chat/")) return next("polls");
    return Promise.reject(new TypeError(`unexpected ${url}`));
  });
  vi.stubGlobal("fetch", fetchMock);
  const pollUrls = () => requests.filter((r) => r.url.startsWith("/chat/")).map((r) => new URL(r.url, "http://x"));
  return { requests, polls: pollUrls };
}

// A conversation saved by an earlier visit: greeting, question, reply id 5.
function savedChat({ cursor = 5, extra = [] } = {}) {
  localStorage.setItem(VISITOR_KEY, V);
  localStorage.setItem(
    CHAT_KEY,
    JSON.stringify({
      sessionId: S,
      cursor,
      messages: [
        { id: "g", role: "bot", text: "", time, greeting: true },
        { id: "q", role: "user", text: "Loyalty program?", time },
        { id: "r", role: "bot", text: "We will check and come back to you.", time, kind: "inquiry", serverId: 5 },
        ...extra,
      ],
    }),
  );
}

const admin = (id, text = "Yes, 10% off after your third order.") => ({
  messages: [{ id, role: "assistant", text, created_at: time, reply_kind: "normal" }],
  has_more: false,
});

// Response bodies are read on real event-loop turns, which fake timers do not
// cover: move the fake clock in small steps and let real turns run in between,
// as a browser would.
async function flushRealTurns() {
  for (let i = 0; i < 3; i += 1) await new Promise((resolve) => setImmediate(resolve));
}

async function wait(ms) {
  await act(async () => {
    let left = ms;
    do {
      const step = Math.min(left, 500);
      await vi.advanceTimersByTimeAsync(step);
      await flushRealTurns();
      left -= step;
    } while (left > 0);
  });
}

let visibility = "visible";
function setVisibility(state) {
  visibility = state;
  act(() => {
    document.dispatchEvent(new Event("visibilitychange"));
  });
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval"] });
  visibility = "visible";
  Object.defineProperty(document, "visibilityState", { configurable: true, get: () => visibility });
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

// --------------------------------------------------------------------- settings

describe("texts from GET /settings", () => {
  test("the bot name and welcome message come from the settings", async () => {
    fakeServer({ settings: [{ bot_name: "Nour", welcome_message: "Salam! Ana Nour.", handoff_notice: "h", error_message: "e" }] });

    render(<App />);
    await wait(0);

    expect(screen.getByText("Salam! Ana Nour.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Nour" })).toBeInTheDocument();
    expect(document.querySelector(".chat-header-text p")).toHaveTextContent(/^Nour$/);
    expect(screen.queryByText(STRINGS.greeting)).toBeNull();
  });

  test("the page shows its own texts at once, and keeps them when the request fails", async () => {
    fakeServer({ settings: [500] });

    render(<App />);
    expect(screen.getByText(STRINGS.greeting)).toBeInTheDocument(); // before any answer
    await wait(0);

    expect(screen.getByText(STRINGS.greeting)).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: STRINGS.botName })).toBeInTheDocument();
  });

  test("a slow settings request never blocks the chat", async () => {
    const server = fakeServer({
      settings: ["never"],
      chats: [{ reply: "Yes, 8 in stock.", session_id: S, visitor_id: V, reply_kind: "normal", handoff: false }],
    });
    render(<App />);

    fireEvent.change(screen.getByRole("textbox", { name: STRINGS.inputLabel }), { target: { value: "K1?" } });
    fireEvent.submit(screen.getByRole("textbox", { name: STRINGS.inputLabel }).closest("form"));
    await wait(0);

    expect(screen.getByText("Yes, 8 in stock.")).toBeInTheDocument();
    expect(screen.getByText(STRINGS.greeting)).toBeInTheDocument();
    expect(server.requests.map((r) => r.url)).toContain("/chat");
  });

  test("damaged settings values fall back one by one", async () => {
    fakeServer({ settings: [{ bot_name: "", welcome_message: 42, error_message: "Edited error." }] });

    render(<App />);
    await wait(0);

    expect(screen.getByText(STRINGS.greeting)).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: STRINGS.botName })).toBeInTheDocument();
  });

  test("the page's network error shows the error text from the settings, with Retry", async () => {
    fakeServer({ settings: [{ error_message: "Oops, our side failed. Please retry." }], chats: [new TypeError("offline")] });
    render(<App />);
    await wait(0);

    fireEvent.change(screen.getByRole("textbox", { name: STRINGS.inputLabel }), { target: { value: "hi" } });
    fireEvent.submit(screen.getByRole("textbox", { name: STRINGS.inputLabel }).closest("form"));
    await wait(0);

    expect(screen.getByRole("alert")).toHaveTextContent("Oops, our side failed. Please retry.");
    expect(screen.getByRole("button", { name: STRINGS.retry })).toBeInTheDocument();
  });

  test("an error reply from the server is its own text, marked as an error, without Retry", async () => {
    fakeServer({
      chats: [{ reply: "Edited error text from the server.", session_id: S, visitor_id: V, reply_kind: "error", handoff: false }],
    });
    const { container } = render(<App />);

    fireEvent.change(screen.getByRole("textbox", { name: STRINGS.inputLabel }), { target: { value: "hi" } });
    fireEvent.submit(screen.getByRole("textbox", { name: STRINGS.inputLabel }).closest("form"));
    await wait(0);

    const items = [...container.querySelectorAll(".message-list > li")];
    expect(items.at(-1)).toHaveTextContent("Edited error text from the server.");
    expect(items.at(-1).dataset.kind).toBe("error");
    expect(screen.queryByRole("button", { name: STRINGS.retry })).toBeNull();
  });
});

// ---------------------------------------------------------------------- polling

describe("new messages", () => {
  test("an admin's later answer appears, polled with the visitor and the cursor", async () => {
    savedChat();
    const server = fakeServer({ polls: [admin(9)] });
    render(<App />);

    await wait(POLL_MS - 1);
    expect(server.polls()).toHaveLength(0); // about every 10 seconds
    await wait(1);

    const [url] = server.polls();
    expect(url.pathname).toBe(`/chat/${S}/messages`);
    expect(url.searchParams.get("visitor_id")).toBe(V);
    expect(url.searchParams.get("after")).toBe("5");
    expect(screen.getByText("Yes, 10% off after your third order.")).toBeInTheDocument();
  });

  test("the same message is never shown twice", async () => {
    savedChat();
    // the server repeats id 9, and sends 5 (already shown) and a user message
    const server = fakeServer({
      polls: [
        admin(9),
        admin(9),
        {
          messages: [
            { id: 5, role: "assistant", text: "We will check and come back to you.", reply_kind: "inquiry" },
            { id: 9, role: "assistant", text: "Yes, 10% off after your third order.", reply_kind: "normal" },
            { id: 10, role: "user", text: "Loyalty program?", reply_kind: null },
          ],
          has_more: false,
        },
      ],
    });
    render(<App />);

    await wait(POLL_MS * 3);

    expect(server.polls()).toHaveLength(3);
    expect(screen.getAllByText("Yes, 10% off after your third order.")).toHaveLength(1);
    expect(screen.getAllByText("We will check and come back to you.")).toHaveLength(1);
    expect(screen.getAllByText("Loyalty program?")).toHaveLength(1);
    expect(server.polls()[1].searchParams.get("after")).toBe("9");
  });

  test("a reply already shown by polling is not added again by /chat", async () => {
    // the poll sees the reply (id 12) before the /chat response arrives
    localStorage.setItem(VISITOR_KEY, V);
    let answerChat;
    fakeServer({ polls: [admin(12, "Yes, 8 in stock.")] });
    const fetchMock = globalThis.fetch;
    vi.stubGlobal(
      "fetch",
      vi.fn((url, options) =>
        url === "/chat" ? new Promise((resolve) => (answerChat = resolve)) : fetchMock(url, options),
      ),
    );
    const { result } = renderHook(() => useChat());
    act(() => result.current.send("first"));
    await act(async () =>
      answerChat(json({ reply: "Hi!", session_id: S, visitor_id: V, reply_kind: "normal", user_message_id: 1, reply_message_id: 2 })),
    );
    await wait(POLL_MS); // the poll shows 12
    act(() => result.current.send("K1?"));
    await act(async () =>
      answerChat(json({ reply: "Yes, 8 in stock.", session_id: S, visitor_id: V, reply_kind: "normal", user_message_id: 11, reply_message_id: 12 })),
    );

    expect(result.current.messages.filter((m) => m.text === "Yes, 8 in stock.")).toHaveLength(1);
  });

  test("a message already on screen is not added again even if the saved cursor is behind it", async () => {
    // damaged or older saved data: the cursor (5) is behind a shown reply (id 9)
    savedChat({
      extra: [{ id: "a", role: "bot", text: "Yes, 10% off after your third order.", time, serverId: 9 }],
    });
    fakeServer({ polls: [admin(9)] });
    render(<App />);

    await wait(POLL_MS);

    expect(screen.getAllByText("Yes, 10% off after your third order.")).toHaveLength(1);
  });

  test("a poll answered after the tab was hidden does not start another one", async () => {
    savedChat();
    let answerPoll;
    const server = fakeServer();
    const fetchMock = globalThis.fetch;
    vi.stubGlobal(
      "fetch",
      vi.fn((url, options) => {
        if (url.startsWith("/chat/")) {
          server.requests.push({ url });
          return new Promise((resolve) => (answerPoll = resolve));
        }
        return fetchMock(url, options);
      }),
    );
    render(<App />);
    await wait(POLL_MS); // a poll is on its way
    setVisibility("hidden");
    await act(async () => answerPoll(json({ messages: [], has_more: false })));

    await wait(POLL_MS * 5);

    expect(server.polls()).toHaveLength(1);
  });

  test("a /chat reply sets the cursor: the next poll asks only for later messages", async () => {
    localStorage.setItem(VISITOR_KEY, V);
    const server = fakeServer({
      chats: [{ reply: "Hi!", session_id: S, visitor_id: V, reply_kind: "normal", user_message_id: 41, reply_message_id: 42 }],
    });
    const { result } = renderHook(() => useChat());

    act(() => result.current.send("hello"));
    await wait(0);
    await wait(POLL_MS);

    expect(server.polls()[0].searchParams.get("after")).toBe("42");
    expect(JSON.parse(localStorage.getItem(CHAT_KEY)).cursor).toBe(42);
  });

  test("after errors the wait doubles, up to a maximum, and resets after a success", async () => {
    savedChat();
    const server = fakeServer({
      polls: [new TypeError("offline"), 500, new TypeError("offline"), 503, 502, 500, admin(9), { messages: [], has_more: false }],
    });
    render(<App />);

    const times = [];
    let elapsed = 0;
    for (let step = 0; step < 800; step += 1) {
      await wait(1000);
      elapsed += 1000;
      while (times.length < server.polls().length) times.push(elapsed);
      if (times.length >= 8) break;
    }
    const gaps = times.map((t, i) => t - (i ? times[i - 1] : 0));

    expect(gaps).toEqual([
      POLL_MS,
      POLL_MS * 2,
      POLL_MS * 4,
      POLL_MS * 8,
      Math.min(POLL_MS * 16, MAX_BACKOFF_MS),
      Math.min(POLL_MS * 32, MAX_BACKOFF_MS),
      Math.min(POLL_MS * 64, MAX_BACKOFF_MS),
      POLL_MS, // the success at 7 resets the wait
    ]);
    expect(screen.getByText("Yes, 10% off after your third order.")).toBeInTheDocument();
  });

  test("a hidden tab does not poll; coming back polls at once", async () => {
    savedChat();
    const server = fakeServer({ polls: [admin(9)] });
    render(<App />);

    setVisibility("hidden");
    await wait(POLL_MS * 5);
    expect(server.polls()).toHaveLength(0);

    setVisibility("visible");
    await wait(0);
    expect(server.polls()).toHaveLength(1);
    expect(screen.getByText("Yes, 10% off after your third order.")).toBeInTheDocument();
  });

  test("a page opened in a hidden tab waits until it is shown", async () => {
    savedChat();
    visibility = "hidden";
    const server = fakeServer();
    render(<App />);

    await wait(POLL_MS * 3);
    expect(server.polls()).toHaveLength(0);
    setVisibility("visible");
    await wait(0);
    expect(server.polls()).toHaveLength(1);
  });

  test("New chat stops polling, and a late poll answer is dropped", async () => {
    savedChat();
    let answerPoll;
    const server = fakeServer();
    const fetchMock = globalThis.fetch;
    vi.stubGlobal(
      "fetch",
      vi.fn((url, options) => {
        if (url.startsWith("/chat/")) {
          server.requests.push({ url });
          return new Promise((resolve) => (answerPoll = resolve));
        }
        return fetchMock(url, options);
      }),
    );
    render(<App />);
    await wait(POLL_MS); // a poll is on its way

    fireEvent.click(screen.getByRole("button", { name: STRINGS.newChat }));
    await act(async () => answerPoll(json(admin(9))));
    await wait(POLL_MS * 5);

    expect(server.polls()).toHaveLength(1);
    expect(screen.queryByText("Yes, 10% off after your third order.")).toBeNull();
    expect(screen.queryByText("Loyalty program?")).toBeNull();
  });

  test("no conversation yet: no polling", async () => {
    localStorage.setItem(VISITOR_KEY, V);
    const server = fakeServer();
    render(<App />);

    await wait(POLL_MS * 5);

    expect(server.polls()).toHaveLength(0);
  });

  test("the cursor survives a reload", async () => {
    savedChat();
    const server = fakeServer({ polls: [admin(9), { messages: [], has_more: false }] });
    const { unmount } = render(<App />);
    await wait(POLL_MS);
    unmount();

    expect(JSON.parse(localStorage.getItem(CHAT_KEY)).cursor).toBe(9);
    render(<App />);
    await wait(POLL_MS);

    expect(server.polls()[1].searchParams.get("after")).toBe("9");
    expect(screen.getAllByText("Yes, 10% off after your third order.")).toHaveLength(1);
  });

  test("a chat saved before cursors existed catches up without repeating old replies", async () => {
    savedChat({ cursor: null });
    const server = fakeServer({
      polls: [
        { messages: [{ id: 4, role: "user", text: "Loyalty program?" }, { id: 5, role: "assistant", text: "We will check and come back to you." }], has_more: true },
        { messages: [{ id: 6, role: "assistant", text: "an older reply, already on screen" }], has_more: false },
        admin(9),
      ],
    });
    render(<App />);

    await wait(POLL_MS); // catch-up, page 1
    await wait(500); // page 2 follows at once (has_more), not 10 seconds later
    expect(server.polls().map((u) => u.searchParams.get("after"))).toEqual(["0", "5"]);
    expect(screen.queryByText("an older reply, already on screen")).toBeNull();

    await wait(POLL_MS);
    expect(server.polls()[2].searchParams.get("after")).toBe("6");
    expect(screen.getByText("Yes, 10% off after your third order.")).toBeInTheDocument();
    expect(screen.getAllByText("We will check and come back to you.")).toHaveLength(1);
  });

  test("a 404 stops polling until the next message", async () => {
    savedChat();
    const server = fakeServer({
      polls: [404, admin(9)],
      chats: [{ reply: "Sure.", session_id: S, visitor_id: V, reply_kind: "normal", user_message_id: 7, reply_message_id: 8 }],
    });
    render(<App />);

    await wait(POLL_MS * 10);
    expect(server.polls()).toHaveLength(1);

    fireEvent.change(screen.getByRole("textbox", { name: STRINGS.inputLabel }), { target: { value: "and?" } });
    fireEvent.submit(screen.getByRole("textbox", { name: STRINGS.inputLabel }).closest("form"));
    await wait(0);
    await wait(POLL_MS);

    expect(server.polls()).toHaveLength(2);
    expect(server.polls()[1].searchParams.get("after")).toBe("8");
  });

  test("everything still works when localStorage is blocked", async () => {
    for (const method of ["getItem", "setItem", "removeItem"]) {
      vi.spyOn(Storage.prototype, method).mockImplementation(() => {
        throw new Error("storage blocked");
      });
    }
    const server = fakeServer({
      chats: [{ reply: "We will check.", session_id: S, visitor_id: V, reply_kind: "inquiry", user_message_id: 1, reply_message_id: 2 }],
      polls: [admin(3)],
    });
    render(<App />);

    fireEvent.change(screen.getByRole("textbox", { name: STRINGS.inputLabel }), { target: { value: "Loyalty?" } });
    fireEvent.submit(screen.getByRole("textbox", { name: STRINGS.inputLabel }).closest("form"));
    await wait(0);
    await wait(POLL_MS);

    expect(server.polls()[0].searchParams.get("visitor_id")).toBe(V);
    expect(server.polls()[0].searchParams.get("after")).toBe("2");
    expect(screen.getByText("Yes, 10% off after your third order.")).toBeInTheDocument();
  });

  test("polling waits while a message is on its way", async () => {
    savedChat();
    const server = fakeServer({ chats: ["never"] });
    render(<App />);

    fireEvent.change(screen.getByRole("textbox", { name: STRINGS.inputLabel }), { target: { value: "and?" } });
    fireEvent.submit(screen.getByRole("textbox", { name: STRINGS.inputLabel }).closest("form"));
    await wait(POLL_MS * 3);

    expect(server.polls()).toHaveLength(0);
  });
});

// ------------------------------------------------------------- conversation mode

describe("conversation mode", () => {
  const chatReply = (extra) => ({ reply: "r", session_id: S, visitor_id: V, reply_kind: "normal", handoff: false, ...extra });
  const say = async (text) => {
    const box = screen.getByRole("textbox", { name: STRINGS.inputLabel });
    fireEvent.change(box, { target: { value: text } });
    fireEvent.submit(box.closest("form"));
    await wait(0);
  };

  test("a POST /chat in waiting_human shows the banner with the setting text; the composer stays enabled", async () => {
    fakeServer({
      settings: [{ waiting_human_notice: "Custom waiting text." }],
      chats: [chatReply({ reply: "Passing you on.", reply_kind: "handoff", handoff: true, mode: "waiting_human", bot_silent: false, reply_message_id: 6 })],
    });
    render(<App />);
    await wait(0);
    await say("human please");

    const banner = document.querySelector(".mode-banner");
    expect(banner).toHaveTextContent(STRINGS.waitingTitle);
    expect(banner).toHaveTextContent("Custom waiting text.");
    expect(screen.getByText("Passing you on.")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: STRINGS.inputLabel })).toBeEnabled();
  });

  test("a silent turn adds no assistant bubble", async () => {
    fakeServer({
      chats: [
        chatReply({ reply: "Passing you on.", reply_kind: "handoff", handoff: true, mode: "waiting_human", bot_silent: false, reply_message_id: 6 }),
        chatReply({ reply: "NOTICE-TEXT", reply_kind: "handoff", handoff: true, mode: "waiting_human", bot_silent: true, reply_message_id: null }),
      ],
    });
    render(<App />);
    await say("human please");
    await say("hello??");

    expect(screen.getByText("hello??")).toBeInTheDocument();
    expect(screen.queryByText("NOTICE-TEXT")).toBeNull();
    expect(screen.getAllByText("Passing you on.")).toHaveLength(1);
  });

  test("polls every 3 s while not in bot mode, back to POLL_MS after bot, admin label shown", async () => {
    savedChat();
    const server = fakeServer({
      polls: [
        { messages: [], has_more: false, mode: "waiting_human" },
        { messages: [{ id: 9, role: "assistant", text: "Hello from the team", by_admin: true, reply_kind: "normal" }], has_more: false, mode: "human" },
        { messages: [], has_more: false, mode: "bot" },
        { messages: [], has_more: false },
      ],
    });
    render(<App />);

    await wait(POLL_MS);
    expect(server.polls()).toHaveLength(1);
    expect(document.querySelector(".mode-banner")).toHaveTextContent(STRINGS.waitingTitle);
    await wait(POLL_FAST_MS - 1);
    expect(server.polls()).toHaveLength(1);
    await wait(1);
    expect(server.polls()).toHaveLength(2);
    expect(document.querySelector(".mode-banner")).toHaveTextContent(STRINGS.humanTitle);
    expect(screen.getByText("Hello from the team")).toBeInTheDocument();
    expect(document.body).toHaveTextContent(`${STRINGS.supportTeam} ·`);

    await wait(POLL_FAST_MS); // third poll says bot
    expect(server.polls()).toHaveLength(3);
    expect(document.querySelector(".mode-banner")).toBeNull();
    await wait(POLL_FAST_MS * 2);
    expect(server.polls()).toHaveLength(3);
    await wait(POLL_MS - POLL_FAST_MS * 2);
    expect(server.polls()).toHaveLength(4);
  });

  test("backoff after an error still wins in fast mode", async () => {
    savedChat();
    const server = fakeServer({
      polls: [{ messages: [], has_more: false, mode: "waiting_human" }, 500],
    });
    render(<App />);
    await wait(POLL_MS);
    await wait(POLL_FAST_MS); // second poll fails
    expect(server.polls()).toHaveLength(2);
    await wait(POLL_MS * 2 - 1);
    expect(server.polls()).toHaveLength(2);
    await wait(1);
    expect(server.polls()).toHaveLength(3);
  });

  test("an older server without mode behaves as bot", async () => {
    savedChat();
    const server = fakeServer({ polls: [admin(9)] });
    render(<App />);
    await wait(POLL_MS);
    expect(document.querySelector(".mode-banner")).toBeNull();
    await wait(POLL_FAST_MS);
    expect(server.polls()).toHaveLength(1);
  });
});

describe("reload after the customer's message reached the server", () => {
  const silent = { reply: "NOTICE", session_id: S, visitor_id: V, reply_kind: "handoff", handoff: true, mode: "waiting_human", bot_silent: true, reply_message_id: null, user_message_id: 7 };
  const type = async (text) => {
    const box = screen.getByRole("textbox", { name: STRINGS.inputLabel });
    fireEvent.change(box, { target: { value: text } });
    fireEvent.submit(box.closest("form"));
    await wait(0);
  };

  test("after a silent turn the user message keeps its server id and a remount shows no error", async () => {
    fakeServer({ chats: [silent] });
    const first = render(<App />);
    await type("anyone there?");
    const saved = JSON.parse(localStorage.getItem(CHAT_KEY));
    expect(saved.messages.at(-1)).toMatchObject({ role: "user", text: "anyone there?", serverId: 7 });
    first.unmount();

    render(<App />);
    await wait(0);
    expect(screen.queryByRole("button", { name: STRINGS.retry })).toBeNull();
    expect(screen.getByText("anyone there?")).toBeInTheDocument();
  });

  test("a trailing user message without a server id still gets the Retry error", async () => {
    savedChat({ extra: [{ id: "u2", role: "user", text: "lost one", time }] });
    fakeServer();
    render(<App />);
    await wait(0);
    expect(screen.getByRole("button", { name: STRINGS.retry })).toBeInTheDocument();
  });

  test("a normal bot-mode turn is unchanged: reply shown, user message stored with its id", async () => {
    fakeServer({ chats: [{ reply: "Yes, 8.", session_id: S, visitor_id: V, reply_kind: "normal", handoff: false, reply_message_id: 8, user_message_id: 7 }] });
    render(<App />);
    await type("K1?");
    expect(screen.getByText("Yes, 8.")).toBeInTheDocument();
    const saved = JSON.parse(localStorage.getItem(CHAT_KEY));
    expect(saved.cursor).toBe(8);
    expect(saved.messages.filter((m) => m.role === "user")[0].serverId).toBe(7);
  });
});
