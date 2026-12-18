import { describe, expect, it } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { json, renderRoute, server } from "../test-utils";

const GET = "GET /admin/conversations/40";
const MARK = "POST /admin/conversations/40/inquiries/11/mark-answered";
const ASKED_AT = "2026-12-01T09:00:00+00:00";
const customer = { id: 1, role: "user", text: "x1 battery?", created_at: ASKED_AT, reply_kind: null, by_admin: false };
const team = { id: 3, role: "assistant", text: "About 20 hours.", created_at: "2026-12-01T09:10:00+00:00", reply_kind: "normal", by_admin: true };
const detail = (messages, status = "waiting") => ({
  id: 40, session_id: "s-1", visitor_id: null, started_at: ASKED_AT, mode: "human", messages,
  inquiries: [{ inquiry_id: 11, ledger_id: 7, topic: "x1 battery life", status, created_at: ASKED_AT }],
});

// The "Inquiries raised in this conversation" card, once the page has loaded.
async function inquiries() {
    await userEvent.click(await screen.findByRole("button", { name: "Context" }));
  return within(await screen.findByRole("region", { name: "Inquiries raised in this conversation" }));
}

describe("mark an inquiry answered from the conversation", () => {
  it("is offered only after a team reply, then marks it delivered", async () => {
    const s = server({
      [GET]: [json(200, detail([customer, team])), json(200, detail([customer, team], "delivered"))],
      [MARK]: [json(200, { inquiry_id: 11, status: "delivered", admin_answer: "About 20 hours." })],
    });
    renderRoute("/conversations/40");
    const card = await inquiries();
    await userEvent.click(await card.findByRole("button", { name: "Mark as answered" }));
    expect(await screen.findByText(/Marked as answered/)).toBeInTheDocument();
    expect(s.count(MARK)).toBe(1);
    expect(await card.findByText("Delivered")).toBeInTheDocument();
    expect(card.queryByRole("button", { name: "Mark as answered" })).toBeNull();
  });

  it("without a team reply since the question, explains instead of offering it", async () => {
    server({ [GET]: [json(200, detail([customer]))] });
    renderRoute("/conversations/40");
    const card = await inquiries();
    expect(await card.findByRole("button", { name: "Mark as answered" })).toBeDisabled();
    expect(card.getByText(/Reply to the customer first/)).toBeInTheDocument();
  });

  it("shows the server's reason when it refuses", async () => {
    server({
      [GET]: [json(200, detail([customer, team]))],
      [MARK]: [json(409, { detail: "inquiry 11 is already delivered" })],
    });
    renderRoute("/conversations/40");
    const card = await inquiries();
    await userEvent.click(await card.findByRole("button", { name: "Mark as answered" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("inquiry 11 is already delivered");
  });
});
