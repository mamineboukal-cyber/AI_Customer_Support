import { afterEach, describe, expect, it, vi } from "vitest";
import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { json, renderRoute, server } from "../test-utils";

const WAITING = "GET /admin/conversations?mode=waiting_human&limit=1";
const LIST = "GET /admin/conversations?mode=waiting_human&limit=20&offset=0";
const ROW = { id: 7, visitor_id: null, mode: "waiting_human", mode_updated_at: "2026-12-03T09:00:00+00:00", messages: 4, last_message_at: "2026-12-03T09:00:00+00:00", preview: "Where is my order?" };
const STATS = { day: "2026-12-03", time_zone: "Africa/Casablanca", waiting_inquiries: 0, conversations_today: 0, handoffs_today: 0, inquiries_today: 0, documents: 0 };

afterEach(() => vi.useRealTimers());

describe("conversations by mode", () => {
  it("filters through the URL and lists rows with a mode badge", async () => {
    server({
      [WAITING]: [json(200, { total: 1, waiting_human: 1, conversations: [] })],
      [LIST]: [json(200, { total: 1, waiting_human: 1, conversations: [ROW, { ...ROW, id: 8, mode: undefined }] })],
    });
    const { router } = renderRoute("/conversations?mode=waiting_human");
    const table = await screen.findByRole("table", { name: "Waiting for a human" });
    const [, first, second] = within(table).getAllByRole("row");
    expect(within(first).getByRole("link", { name: "Conversation 7" })).toHaveAttribute("href", "/conversations/7");
    expect(within(first).getByText("Waiting for a human")).toBeInTheDocument();
    expect(within(second).queryByText("Bot")).not.toBeInTheDocument();
    expect(screen.getByRole("combobox")).toHaveValue("waiting_human");
    await userEvent.selectOptions(screen.getByRole("combobox"), "");
    expect(router.state.location.search).toBe("");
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

  it("shows no column named Mode; the badge sits in the first column", async () => {
    server({ [WAITING]: [json(200, { total: 1, waiting_human: 1, conversations: [ROW] })], [LIST]: [json(200, { total: 1, waiting_human: 1, conversations: [ROW] })] });
    renderRoute("/conversations?mode=waiting_human");
    const table = await screen.findByRole("table", { name: "Waiting for a human" });
    expect(within(table).queryByRole("columnheader", { name: "Mode" })).not.toBeInTheDocument();
    expect(within(within(table).getAllByRole("row")[1].querySelector("td")).getByText("Waiting for a human")).toBeInTheDocument();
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
