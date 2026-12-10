import { describe, expect, it } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { json, renderRoute, server } from "../test-utils";
import { QUESTION, WAITING_INQUIRY } from "./inquiryFixtures";

const DETAIL = "GET /admin/inquiries/7";
const PATCH = "PATCH /admin/inquiries/7";
const REQUEUE = "POST /admin/inquiries/7/requeue";

function listShape(q) {
  const { approved_answer, reviewed_at, inquiries, ...rest } = q; // eslint-disable-line no-unused-vars
  return rest;
}

function statusCard() {
  return within(screen.getByRole("heading", { name: "Status" }).closest("section"));
}

describe("status actions", () => {
  it("offers only what the API allows for each status", async () => {
    server({ [DETAIL]: [json(200, { ...QUESTION, status: "resolved", approved_answer: "Yes.", inquiries: [WAITING_INQUIRY] })] });
    const { unmount } = renderRoute("/inquiries/7");
    await screen.findByRole("heading", { name: "Status" });
    expect(statusCard().queryAllByRole("button")).toHaveLength(0);
    expect(statusCard().getByText("A resolved question cannot be ignored or set back to pending.")).toBeInTheDocument();
    unmount();

    server({ [DETAIL]: [json(200, { ...QUESTION, status: "ignored" })] });
    renderRoute("/inquiries/7");
    await screen.findByRole("heading", { name: "Status" });
    expect(statusCard().getAllByRole("button").map((b) => b.textContent)).toEqual([
      "Set back to pending",
      "Retry the 1 undelivered answer",
    ]);
  });

  it("ignores after confirmation and reloads", async () => {
    const s = server({
      [DETAIL]: [json(200, QUESTION), json(200, { ...QUESTION, status: "ignored" })],
      [PATCH]: [json(200, listShape({ ...QUESTION, status: "ignored" }))],
    });
    renderRoute("/inquiries/7");
    await userEvent.click(await screen.findByRole("button", { name: "Ignore this question" }));
    const dialog = screen.getByRole("alertdialog", { name: "Ignore this question?" });
    expect(dialog).toHaveTextContent("The 1 customer already waiting stay waiting");
    expect(s.count(PATCH)).toBe(0);
    await userEvent.click(within(dialog).getByRole("button", { name: "Ignore" }));
    expect(await screen.findByText("The question is now ignored.")).toBeInTheDocument();
    expect(s.body(PATCH)).toEqual({ status: "ignored" });
    expect(await screen.findByRole("button", { name: "Set back to pending" })).toBeInTheDocument();
    expect(s.count(DETAIL)).toBe(2);
  });

  it("cancelling the ignore confirmation changes nothing", async () => {
    const s = server({ [DETAIL]: [json(200, QUESTION)] });
    renderRoute("/inquiries/7");
    await userEvent.click(await screen.findByRole("button", { name: "Ignore this question" }));
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(s.calls.filter((c) => !c.includes("/admin/conversations"))).toEqual([DETAIL]); // the sidebar count is not a change
  });

  it("shows the server's error when ignoring fails", async () => {
    server({
      [DETAIL]: [json(200, QUESTION)],
      [PATCH]: [json(409, { detail: "ledger question 7 is resolved: it cannot become ignored" })],
    });
    renderRoute("/inquiries/7");
    await userEvent.click(await screen.findByRole("button", { name: "Ignore this question" }));
    await userEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: "Ignore" }));
    expect(await statusCard().findByRole("alert")).toHaveTextContent(
      "Not changed: ledger question 7 is resolved: it cannot become ignored",
    );
  });

  it("sets an ignored question back to pending", async () => {
    const s = server({
      [DETAIL]: [json(200, { ...QUESTION, status: "ignored" }), json(200, QUESTION)],
      [PATCH]: [json(200, listShape(QUESTION))],
    });
    renderRoute("/inquiries/7");
    await userEvent.click(await screen.findByRole("button", { name: "Set back to pending" }));
    expect(await screen.findByText("The question is pending again.")).toBeInTheDocument();
    expect(s.body(PATCH)).toEqual({ status: "pending" });
    expect(await screen.findByRole("button", { name: "Ignore this question" })).toBeInTheDocument();
  });

  it("requeues the undelivered answers, disabling the buttons while it runs", async () => {
    let finish;
    const s = server({
      [DETAIL]: [json(200, QUESTION)],
      [REQUEUE]: [() => new Promise((resolve) => (finish = resolve))],
    });
    renderRoute("/inquiries/7");
    const button = await screen.findByRole("button", { name: "Retry the 1 undelivered answer" });
    await userEvent.dblClick(button);
    expect(button).toBeDisabled();
    expect(statusCard().getByRole("button", { name: "Ignore this question" })).toBeDisabled();
    finish(json(200, { ledger_id: 7, requeued: [12] }));
    expect(await screen.findByText("1 customer is waiting again: send an answer above.")).toBeInTheDocument();
    expect(s.count(REQUEUE)).toBe(1);
    await waitFor(() => expect(s.count(DETAIL)).toBe(2));
  });

  it("shows the server's error when requeue fails", async () => {
    server({
      [DETAIL]: [json(200, QUESTION)],
      [REQUEUE]: [json(409, { detail: "no undelivered answers to retry for ledger question 7" })],
    });
    renderRoute("/inquiries/7");
    await userEvent.click(await screen.findByRole("button", { name: "Retry the 1 undelivered answer" }));
    expect(await statusCard().findByRole("alert")).toHaveTextContent(
      "Not changed: no undelivered answers to retry for ledger question 7",
    );
  });
});
