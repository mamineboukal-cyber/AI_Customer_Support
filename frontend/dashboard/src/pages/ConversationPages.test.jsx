import { describe, expect, it, vi } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { json, renderRoute, server } from "../test-utils";
import { formatDate } from "../format";

const VID = "6f1c2a3b-0000-4000-8000-000000000001";
const CONV = { id: 40, session_id: "a1b2c3d4-0000-4000-8000-0000000000aa", messages: 4, first_message: "2026-12-01T09:00:00+00:00", last_message: "2026-12-01T09:05:00+00:00", handoffs: 1, inquiries: 1, preview: "do you sell ps5?" };
const EMPTY_CONV = { ...CONV, id: 41, messages: 0, first_message: null, last_message: null, handoffs: 0, inquiries: 0, preview: null };

const DETAIL = {
  id: 40,
  session_id: CONV.session_id,
  visitor_id: VID,
  started_at: "2026-12-01T08:59:00+00:00",
  messages: [
    { id: 1, role: "user", text: "do you sell ps5?", created_at: "2026-12-01T09:00:00+00:00", reply_kind: null },
    { id: 2, role: "assistant", text: "I will check and come back to you.", created_at: "2026-12-01T09:00:02+00:00", reply_kind: "inquiry" },
    { id: 3, role: "user", text: "can I talk to someone?", created_at: "2026-12-01T09:01:00+00:00", reply_kind: null },
    { id: 4, role: "assistant", text: "Sorry, I could not answer that.", created_at: "2026-12-01T09:01:02+00:00", reply_kind: "handoff" },
  ],
  inquiries: [{ inquiry_id: 11, ledger_id: 7, topic: "do you sell ps5", status: "waiting" }],
};

describe("a visitor's conversations", () => {
  it("lists them with preview, counts and links", async () => {
    server({ [`GET /admin/visitors/${VID}/conversations`]: [json(200, { visitor_id: VID, total: 2, conversations: [CONV, EMPTY_CONV] })] });
    renderRoute(`/conversations/visitors/${VID}`);
    expect(screen.getByRole("heading", { level: 1, name: "Visitor 6f1c2a3b" })).toBeInTheDocument();
    const table = await screen.findByRole("table", { name: "Conversations" });
    const [, first, second] = within(table).getAllByRole("row");
    expect(within(first).getByRole("link", { name: "Conversation 40" })).toHaveAttribute("href", "/conversations/40");
    expect(within(first).getByText("do you sell ps5?")).toBeInTheDocument();
    expect(within(second).getByText("(no customer message)")).toBeInTheDocument();
    expect(screen.getByText("2 conversations")).toBeInTheDocument();
  });

  it("shows the group without a visitor honestly", async () => {
    server({ "GET /admin/visitors/null/conversations": [json(200, { visitor_id: null, total: 1, conversations: [CONV] })] });
    renderRoute("/conversations/visitors/null");
    expect(screen.getByRole("heading", { level: 1, name: "Conversations without a visitor" })).toBeInTheDocument();
    expect(screen.getByText(/from before visitors were recorded/)).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "Conversation 40" })).toBeInTheDocument();
  });

  it("shows an empty state, and the server's 404 with Retry", async () => {
    server({ [`GET /admin/visitors/${VID}/conversations`]: [json(200, { visitor_id: VID, total: 0, conversations: [] })] });
    const { unmount } = renderRoute(`/conversations/visitors/${VID}`);
    expect(await screen.findByText("This visitor has no conversations yet.")).toBeInTheDocument();
    unmount();

    server({
      [`GET /admin/visitors/${VID}/conversations`]: [
        json(404, { detail: `visitor ${VID} not found` }),
        json(200, { visitor_id: VID, total: 1, conversations: [CONV] }),
      ],
    });
    renderRoute(`/conversations/visitors/${VID}`);
    expect(await screen.findByRole("alert")).toHaveTextContent(`Could not load the conversations: visitor ${VID} not found`);
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByRole("link", { name: "Conversation 40" })).toBeInTheDocument();
  });
});

describe("conversation view", () => {
  it("shows every message in order with who wrote it, the reply kind and the time", async () => {
    server({ "GET /admin/conversations/40": [json(200, DETAIL)] });
    renderRoute("/conversations/40");
    const messages = await screen.findByRole("heading", { name: "Messages (4)" });
    const items = within(messages.closest("section")).getAllByRole("listitem");
    expect(items.map((li) => li.querySelector("strong").textContent)).toEqual(["Customer", "Bot", "Customer", "Bot"]);
    expect(within(items[0]).getByText("do you sell ps5?")).toBeInTheDocument();
    expect(within(items[1]).getByText("Promised follow-up")).toBeInTheDocument();
    expect(within(items[3]).getByText("Handoff")).toBeInTheDocument();
    expect(within(items[1]).getByText(formatDate("2026-12-01T09:00:00Z"))).toBeInTheDocument();
    expect(screen.getByText(/stored as a bot message/)).toBeInTheDocument();
  });

  it("links the inquiries and the visitor, and has no Return to bot button without a mode", async () => {
    server({ "GET /admin/conversations/40": [json(200, DETAIL)] });
    renderRoute("/conversations/40");
    await userEvent.click(await screen.findByRole("button", { name: "Context" }));
    expect(await screen.findByRole("link", { name: "do you sell ps5" })).toHaveAttribute("href", "/inquiries/7");
    expect(screen.getByText("Waiting")).toBeInTheDocument();
    const context = screen.getByRole("dialog", { name: "Conversation context" });
    expect(within(context).getByRole("link", { name: "All activity of this visitor" })).toHaveAttribute("href", `/conversations/visitors/${VID}`);
    expect(within(context).getByText("Last handoff").nextElementSibling).toHaveTextContent(formatDate(DETAIL.messages[3].created_at));
    expect(screen.queryByRole("button", { name: "Return to bot" })).toBeNull();
    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
  });

  it("links a conversation without a visitor to that group", async () => {
    server({ "GET /admin/conversations/40": [json(200, { ...DETAIL, visitor_id: null, inquiries: [] })] });
    renderRoute("/conversations/40");
    await userEvent.click(await screen.findByRole("button", { name: "Context" }));
    expect(await screen.findByRole("link", { name: "All conversations without a visitor" })).toHaveAttribute("href", "/conversations/visitors/null");
    expect(screen.getByText("None.")).toBeInTheDocument();
  });

  it("opens the mobile context as a drawer and returns to the filtered inbox", async () => {
    vi.stubGlobal("matchMedia", () => ({ matches: true, addEventListener() {}, removeEventListener() {} }));
    server({
      "GET /admin/conversations/40": [json(200, DETAIL)],
      "GET /admin/conversations?mode=human&limit=20&offset=0": [json(200, { total: 0, conversations: [] })],
    });
    const { router } = renderRoute("/conversations/40?mode=human");
    const button = await screen.findByRole("button", { name: "Context" });
    const drawer = document.querySelector("dialog");
    // jsdom does not implement all native dialog methods.
    drawer.showModal = () => drawer.setAttribute("open", "");
    drawer.close = () => drawer.removeAttribute("open");
    await userEvent.click(button);
    expect(screen.getByRole("dialog", { name: "Conversation context" })).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Close context" }));
    expect(drawer).not.toHaveAttribute("open");
    await userEvent.click(screen.getByRole("link", { name: "Back to conversations" }));
    expect(router.state.location.pathname).toBe("/conversations");
    expect(router.state.location.search).toBe("?mode=human");
  });

  it("shows the server's 404 text and retries", async () => {
    server({
      "GET /admin/conversations/40": [json(404, { detail: "conversation 40 not found" }), json(200, DETAIL)],
    });
    renderRoute("/conversations/40");
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load the conversation: conversation 40 not found");
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByRole("heading", { name: "Messages (4)" })).toBeInTheDocument();
  });

  it("goes visitors → visitor → conversation, and back with the browser", async () => {
    server({
      "GET /admin/visitors?limit=20&offset=0": [json(200, { total: 1, limit: 20, offset: 0, visitors: [{ id: VID, conversations: 1, messages: 4, handoffs: 1, inquiries: 1, first_activity: null, last_activity: null }] })],
      [`GET /admin/visitors/${VID}/conversations`]: [json(200, { visitor_id: VID, total: 1, conversations: [CONV] })],
      "GET /admin/conversations/40": [json(200, DETAIL)],
    });
    const { router } = renderRoute("/conversations/visitors");
    await userEvent.click(await screen.findByRole("link", { name: "6f1c2a3b" }));
    await userEvent.click(await screen.findByRole("link", { name: "Conversation 40" }));
    expect(await screen.findByRole("heading", { name: "Messages (4)" })).toBeInTheDocument();
    await router.navigate(-1);
    expect(await screen.findByRole("heading", { level: 1, name: "Visitor 6f1c2a3b" })).toBeInTheDocument();
    await router.navigate(-1);
    expect(await screen.findByRole("table", { name: "Visitors" })).toBeInTheDocument();
  });
});
