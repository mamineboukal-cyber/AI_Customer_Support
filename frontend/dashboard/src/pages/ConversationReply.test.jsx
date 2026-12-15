import { afterEach, describe, expect, it, vi } from "vitest";
import { act, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { json, renderRoute, server } from "../test-utils";

const GET = "GET /admin/conversations/40";
const SEND = "POST /admin/conversations/40/messages";
const RETURN = "POST /admin/conversations/40/return-to-bot";
const detail = (mode, extra = []) => ({
  id: 40, session_id: "s-1", visitor_id: null, started_at: "2026-12-01T08:59:00+00:00", mode,
  messages: [{ id: 1, role: "user", text: "hello", created_at: "2026-12-01T09:00:00+00:00", reply_kind: null, by_admin: false }, ...extra],
  inquiries: [],
});

afterEach(() => {
  vi.useRealTimers();
  Object.defineProperty(document, "visibilityState", { value: "visible", configurable: true });
});

function setVisibility(value) {
  Object.defineProperty(document, "visibilityState", { value, configurable: true });
  document.dispatchEvent(new Event("visibilitychange"));
}

describe("reply box", () => {
  it("blocks an empty message, shows the counter, sends and clears", async () => {
    const s = server({
      [GET]: [json(200, detail("waiting_human")), json(200, detail("human", [{ id: 2, role: "assistant", text: "Hi there", created_at: "2026-12-01T09:01:00+00:00", reply_kind: "normal", by_admin: true }]))],
      [SEND]: [json(200, { message: {}, mode: "human", previous_mode: "waiting_human" })],
      "GET /admin/conversations?mode=waiting_human&limit=1": [json(200, { total: 0, waiting_human: 0, conversations: [] })],
    });
    renderRoute("/conversations/40");
    const box = await screen.findByLabelText("Your message");
    const send = screen.getByRole("button", { name: "Send" });
    expect(send).toBeDisabled();
    await userEvent.type(box, "   ");
    expect(send).toBeDisabled();
    await userEvent.type(box, "Hi there");
    expect(screen.getByText("8 / 2000")).toBeInTheDocument();
    expect(screen.getByText("Waiting for a human", { selector: ".inbox-head .badge" })).toBeInTheDocument();
    await userEvent.click(send);
    expect(await screen.findByText("Hi there", { selector: "p" })).toBeInTheDocument();
    expect(s.body(SEND)).toEqual({ text: "   Hi there" });
    expect(box).toHaveValue("");
  });

  it("prepares takeover without sending until the admin submits a reply", async () => {
    const api = server({ [GET]: [json(200, detail("bot"))] });
    renderRoute("/conversations/40");
    await userEvent.click(await screen.findByRole("button", { name: "Take over" }));
    expect(screen.getByLabelText("Your message")).toHaveFocus();
    expect(screen.getByText(/Send your first reply to take over/)).toBeVisible();
    expect(api.calls.every((call) => call.startsWith("GET "))).toBe(true);
  });

  it("keeps the text and shows the server's detail on error", async () => {
    server({
      [GET]: [json(200, detail("bot"))],
      [SEND]: [json(400, { detail: "message is too long" })],
    });
    renderRoute("/conversations/40");
    const box = await screen.findByLabelText("Your message");
    await userEvent.type(box, "abc");
    await userEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("message is too long");
    expect(box).toHaveValue("abc");
  });
});

describe("return to bot", () => {
  it("is hidden in bot mode", async () => {
    server({ [GET]: [json(200, detail("bot"))] });
    renderRoute("/conversations/40");
    await screen.findByLabelText("Your message");
    expect(screen.queryByRole("button", { name: "Return to bot" })).not.toBeInTheDocument();
  });

  it("confirms, returns and reports what changed", async () => {
    server({
      [GET]: [json(200, detail("human")), json(200, detail("bot"))],
      [RETURN]: [json(200, { conversation_id: 40, previous_mode: "human", mode: "bot", changed: true })],
    });
    renderRoute("/conversations/40");
    await userEvent.click(await screen.findByRole("button", { name: "Return to bot" }));
    expect(screen.getByRole("alertdialog")).toHaveTextContent("The bot will answer the customer's next message.");
    await userEvent.click(screen.getAllByRole("button", { name: "Return to bot" }).at(-1));
    expect(await screen.findByRole("status")).toHaveTextContent(/Returned to the bot/);
    expect(screen.queryByRole("button", { name: "Return to bot" })).not.toBeInTheDocument();
  });

  it("says so when nothing changed", async () => {
    server({
      [GET]: [json(200, detail("human"))],
      [RETURN]: [json(200, { conversation_id: 40, previous_mode: "bot", mode: "bot", changed: false })],
    });
    renderRoute("/conversations/40");
    await userEvent.click(await screen.findByRole("button", { name: "Return to bot" }));
    await userEvent.click(screen.getAllByRole("button", { name: "Return to bot" }).at(-1));
    expect(await screen.findByRole("status")).toHaveTextContent("Nothing changed");
  });
});

describe("refresh", () => {
  it("reloads every 5 s while visible, keeps typed text, pauses when hidden, resumes on show", async () => {
    const s = server({
      [GET]: [json(200, detail("bot")), json(200, detail("bot", [{ id: 2, role: "assistant", text: "late news", created_at: "2026-12-01T09:01:00+00:00", reply_kind: "normal", by_admin: false }]))],
    });
    vi.useFakeTimers({ shouldAdvanceTime: true });
    renderRoute("/conversations/40");
    const box = await screen.findByLabelText("Your message");
    await userEvent.type(box, "draft", { delay: null });
    await act(async () => { vi.advanceTimersByTime(5000); });
    expect(await screen.findByText("late news")).toBeInTheDocument();
    expect(box).toHaveValue("draft");
    expect(screen.queryByText("Loading the conversation…")).not.toBeInTheDocument();
    const n = s.count(GET);
    setVisibility("hidden");
    await act(async () => { vi.advanceTimersByTime(20000); });
    expect(s.count(GET)).toBe(n);
    setVisibility("visible");
    await act(async () => {});
    expect(s.count(GET)).toBe(n + 1);
  });

  it("keeps the last good data when a refresh fails", async () => {
    server({ [GET]: [json(200, detail("bot")), json(500, { detail: "boom" })] });
    vi.useFakeTimers({ shouldAdvanceTime: true });
    renderRoute("/conversations/40");
    await screen.findByText("hello");
    await act(async () => { vi.advanceTimersByTime(5000); });
    expect(screen.getByText("hello")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});
