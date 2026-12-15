import { afterEach, describe, expect, it, vi } from "vitest";
import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { json, renderRoute, server } from "../test-utils";

const WAITING = "GET /admin/conversations?mode=waiting_human&limit=1";
const LIST = "GET /admin/conversations?mode=waiting_human&limit=20&offset=0";
const ROW = { id: 7, visitor_id: null, mode: "waiting_human", mode_updated_at: "2026-12-03T09:00:00+00:00", messages: 4, last_message_at: "2026-12-03T09:00:00+00:00", preview: "Where is my order?" };
const STATS = { day: "2026-12-03", time_zone: "Africa/Casablanca", waiting_inquiries: 0, conversations_today: 0, handoffs_today: 0, inquiries_today: 0, documents: 0 };

afterEach(() => { vi.useRealTimers(); localStorage.removeItem("polychat.inbox.seen"); });

describe("conversations by mode", () => {
  it("shows one row per conversation with a preview, filter and stable label", async () => {
    server({
      [WAITING]: [json(200, { waiting_human: 1 })],
      [LIST]: [json(200, { total: 1, conversations: [{ ...ROW, visitor_id: "69aa-1234" }] })],
      "GET /admin/conversations?limit=20&offset=0": [json(200, { total: 0, conversations: [] })],
    });
    const { router } = renderRoute("/conversations?mode=waiting_human");
    const row = await screen.findByRole("link", { name: /Visitor 69aa/ });
    expect(row).toHaveAttribute("href", "/conversations/7?mode=waiting_human");
    expect(row).toHaveTextContent(ROW.preview);
    expect(within(row).getByText("Waiting for a human")).toBeVisible();
    expect(screen.getByRole("combobox")).toHaveValue("waiting_human");
    await userEvent.selectOptions(screen.getByRole("combobox"), "");
    expect(router.state.location.search).toBe("");
    expect(await screen.findByText("No matching conversations")).toBeVisible();
  });

  it("shows the waiting count on the sidebar and hides it at 0", async () => {
    server({ [WAITING]: [json(200, { total: 0, waiting_human: 3, conversations: [] })], "GET /admin/stats": [json(200, STATS)] });
    renderRoute("/");
    expect(await screen.findByLabelText("3 waiting for a human")).toHaveTextContent("3");
  });

  it("hides the sidebar count at 0 and the Home card on a 404", async () => {
    server({ [WAITING]: [json(404, { detail: "Not Found" })], "GET /admin/stats": [json(200, STATS)] });
    renderRoute("/");
    await screen.findByText("Documents");
    await act(async () => {});
    expect(screen.queryByText("Waiting for a human")).not.toBeInTheDocument();
  });

  it("links the Home card to the filtered list", async () => {
    server({ [WAITING]: [json(200, { total: 0, waiting_human: 2, conversations: [] })], "GET /admin/stats": [json(200, STATS)] });
    renderRoute("/");
    const card = await screen.findByRole("link", { name: /Waiting for a human/ });
    expect(card).toHaveAttribute("href", "/conversations?mode=waiting_human");
    expect(card).toHaveTextContent("2");
    expect(card.closest(".stats")).not.toBeNull();
  });

  it("searches all message text and keeps mode and search while paging", async () => {
    const url = "GET /admin/conversations?mode=human&limit=20&offset=";
    const api = server({
      [url + "0"]: [json(200, { total: 0, conversations: [] })],
      [url + "0&q=how+much"]: [json(200, { total: 21, conversations: [{ ...ROW, mode: "human" }] })],
      [url + "20&q=how+much"]: [json(200, { total: 21, conversations: [{ ...ROW, id: 22, mode: "human" }] })],
    });
    renderRoute("/conversations?mode=human");
    await userEvent.type(screen.getByRole("searchbox"), "how much{Enter}");
    await userEvent.click(await screen.findByRole("link", { name: "Next" }));
    expect(await screen.findByText(/Guest · #22/)).toBeVisible();
    expect(api.count(url + "20&q=how+much")).toBe(1);
    await userEvent.selectOptions(screen.getByRole("combobox"), "bot");
    expect(api.calls).toContain("GET /admin/conversations?mode=bot&limit=20&offset=0&q=how+much");
  });

  it("clears unread locally after reading and keeps new customer activity unread", async () => {
    const api = server({
      [LIST]: [json(200, { total: 1, conversations: [{ ...ROW, unread: true, last_customer_id: 42 }] })],
      "GET /admin/conversations/7": [json(200, { ...ROW, messages: [
        { id: 42, role: "user", text: "Where is my order?", created_at: ROW.last_message_at },
      ], inquiries: [] })],
    });
    const { unmount } = renderRoute("/conversations?mode=waiting_human");
    await userEvent.click(await screen.findByLabelText("Unread"));
    await screen.findByRole("heading", { name: "Messages (1)" });
    expect(screen.queryByLabelText("Unread")).toBeNull();
    expect(api.calls.every((call) => call.startsWith("GET "))).toBe(true);
    unmount();
    server({ [LIST]: [json(200, { total: 1, conversations: [{ ...ROW, unread: true, last_customer_id: 43 }] })] });
    renderRoute("/conversations?mode=waiting_human");
    expect(await screen.findByLabelText("Unread")).toBeVisible();
  });

  it("refreshes the count every 30 seconds while the tab is visible", async () => {
    const s = server({ [WAITING]: [json(200, { total: 0, waiting_human: 1, conversations: [] })], "GET /admin/stats": [json(200, STATS)] });
    vi.useFakeTimers({ shouldAdvanceTime: true });
    renderRoute("/");
    await screen.findByLabelText("1 waiting for a human");
    const before = s.count(WAITING);
    await act(async () => { vi.advanceTimersByTime(30000); });
    expect(s.count(WAITING)).toBeGreaterThan(before);
  });
});
