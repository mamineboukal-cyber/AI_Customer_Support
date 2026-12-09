import { describe, expect, it } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { json, renderRoute, server } from "../test-utils";
import { QUESTION } from "./inquiryFixtures";

const DETAIL = "GET /admin/inquiries/7";
const ANSWER = "POST /admin/inquiries/7/answer";
const AFTER = { ...QUESTION, status: "reviewed", waiting: 0 };

async function openAndType(text = "Yes, the PS5 arrives next week.") {
  renderRoute("/inquiries/7");
  const box = await screen.findByLabelText("Your answer");
  await userEvent.type(box, text);
  await userEvent.click(screen.getByRole("button", { name: "Send…" }));
  return screen.getByRole("alertdialog", { name: "Send this answer?" });
}

describe("answer flow", () => {
  it("confirms, sends, shows how many customers received it, and reloads", async () => {
    const s = server({
      [DETAIL]: [json(200, QUESTION), json(200, AFTER)],
      [ANSWER]: [
        json(200, {
          ledger_id: 7,
          delivered: 1,
          total: 1,
          results: [{ inquiry_id: 11, conversation_id: 40, status: "delivered", delivered: true, reply: "Yes! It arrives next week.", reason: null }],
        }),
      ],
    });
    const dialog = await openAndType();
    expect(dialog).toHaveTextContent("for the 1 waiting customer and add it to their chat");
    expect(dialog).toHaveTextContent("Yes, the PS5 arrives next week.");
    expect(s.count(ANSWER)).toBe(0);

    await userEvent.click(within(dialog).getByRole("button", { name: "Send to 1 customer" }));
    expect(await screen.findByText("Delivered to 1 of 1 waiting customer.")).toBeInTheDocument();
    expect(screen.getByText("Yes! It arrives next week.")).toBeInTheDocument();
    expect(s.body(ANSWER)).toEqual({ text: "Yes, the PS5 arrives next week." });
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    await waitFor(() => expect(s.count(DETAIL)).toBe(2));
    // reloaded: nobody waits any more, the result stays on screen
    expect(await screen.findByText("No customer is waiting on this question, so there is nothing to send.")).toBeInTheDocument();
    expect(screen.getByText("Delivered to 1 of 1 waiting customer.")).toBeInTheDocument();
  });

  it("shows each customer's result and reason as the server gives them", async () => {
    server({
      [DETAIL]: [json(200, QUESTION)],
      [ANSWER]: [
        json(200, {
          ledger_id: 7,
          delivered: 0,
          total: 1,
          results: [{ inquiry_id: 11, conversation_id: 40, status: "failed", delivered: false, reply: null, reason: "the reply adds numbers not in the admin answer: ['2']: 'Yes, in 2 days'" }],
        }),
      ],
    });
    const dialog = await openAndType("Yes, soon.");
    await userEvent.click(within(dialog).getByRole("button", { name: "Send to 1 customer" }));
    expect(await screen.findByText("Delivered to 0 of 1 waiting customer.")).toBeInTheDocument();
    expect(screen.getByText("Failed")).toBeInTheDocument();
    expect(screen.getByText("the reply adds numbers not in the admin answer: ['2']: 'Yes, in 2 days'")).toBeInTheDocument();
  });

  it("shows the server's rejection as it is", async () => {
    server({
      [DETAIL]: [json(200, QUESTION)],
      [ANSWER]: [json(409, { detail: "no waiting inquiries for ledger question 7" })],
    });
    const dialog = await openAndType();
    await userEvent.click(within(dialog).getByRole("button", { name: "Send to 1 customer" }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("The answer was not sent: no waiting inquiries for ledger question 7");
    expect(alert).not.toHaveTextContent("The connection failed");
    expect(screen.getByLabelText("Your answer")).toHaveValue("Yes, the PS5 arrives next week.");
  });

  it("sends once even when Send is clicked twice, and disables it while sending", async () => {
    let finish;
    const s = server({
      [DETAIL]: [json(200, QUESTION)],
      [ANSWER]: [() => new Promise((resolve) => (finish = resolve))],
    });
    const dialog = await openAndType();
    const confirm = within(dialog).getByRole("button", { name: "Send to 1 customer" });
    await userEvent.dblClick(confirm);
    expect(within(dialog).getByRole("button", { name: "Sending…" })).toBeDisabled();
    expect(within(dialog).getByRole("button", { name: "Cancel" })).toBeDisabled();
    expect(screen.getByText("Sending… one model call per customer, this can take a while.")).toBeInTheDocument();
    expect(s.count(ANSWER)).toBe(1);
    finish(json(200, { ledger_id: 7, delivered: 1, total: 1, results: [] }));
    expect(await screen.findByText("Delivered to 1 of 1 waiting customer.")).toBeInTheDocument();
    expect(s.count(ANSWER)).toBe(1);
  });

  it("sends nothing when the confirmation is cancelled", async () => {
    const s = server({ [DETAIL]: [json(200, QUESTION)] });
    const dialog = await openAndType();
    await userEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(s.count(ANSWER)).toBe(0);
    expect(screen.getByLabelText("Your answer")).toHaveValue("Yes, the PS5 arrives next week.");
  });

  it("keeps Send disabled for an empty answer, and hides the form when nobody waits", async () => {
    server({ [DETAIL]: [json(200, QUESTION)] });
    const { unmount } = renderRoute("/inquiries/7");
    expect(await screen.findByRole("button", { name: "Send…" })).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Your answer"), "   ");
    expect(screen.getByRole("button", { name: "Send…" })).toBeDisabled();
    unmount();

    server({ [DETAIL]: [json(200, AFTER)] });
    renderRoute("/inquiries/7");
    expect(await screen.findByText("No customer is waiting on this question, so there is nothing to send.")).toBeInTheDocument();
    expect(screen.queryByLabelText("Your answer")).not.toBeInTheDocument();
  });
});
