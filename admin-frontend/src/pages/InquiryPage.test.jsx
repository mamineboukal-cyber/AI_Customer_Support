import { describe, expect, it } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { json, renderRoute, server } from "../test-utils";
import { formatDate } from "../format";
import { LINKED_QUESTION, QUESTION, UNDELIVERED_INQUIRY, WAITING_INQUIRY } from "./inquiryFixtures";

const DETAIL = "GET /admin/inquiries/7";

describe("inquiry detail", () => {
  it("shows the question, its summary and every customer who asked", async () => {
    server({ [DETAIL]: [json(200, QUESTION)] });
    renderRoute("/inquiries/7");
    expect(screen.getByText("Loading the question…")).toBeInTheDocument();
    expect(await screen.findByText("do you sell ps5")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "Question 7" })).toBeInTheDocument();
    expect(screen.getByText("Pending")).toBeInTheDocument();
    expect(screen.getByText("None yet")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Conversations that asked (2)" })).toBeInTheDocument();

    const waiting = screen.getByRole("article", { name: "Inquiry 11" });
    expect(within(waiting).getByText("Waiting")).toBeInTheDocument();
    expect(within(waiting).getByRole("link", { name: "Conversation 40" })).toHaveAttribute("href", "/conversations/40");

    const undelivered = screen.getByRole("article", { name: "Inquiry 12" });
    expect(within(undelivered).getByText("Answered, not delivered")).toBeInTheDocument();
    expect(within(undelivered).getByRole("heading", { name: "No visitor" })).toBeInTheDocument();
    expect(within(undelivered).getByText("Yes, from next week.")).toBeInTheDocument();
    expect(
      within(undelivered).getByText("the reply adds numbers not in the admin answer: ['5']: 'Yes, in 5 days'"),
    ).toBeInTheDocument();
  });

  it("summary: waiting count once, no repeated dates, and the asked count only when it differs", async () => {
    server({ [DETAIL]: [json(200, { ...QUESTION, status: "reviewed", reviewed_at: "2026-12-03T10:00:00+00:00" })] });
    const { unmount } = renderRoute("/inquiries/7");
    const summary = await screen.findByRole("region", { name: "Question" });
    expect(within(summary).getByText("1 conversation waiting")).toBeInTheDocument();
    expect(within(summary).getByText(`Reviewed or ignored ${formatDate("2026-12-03T10:00:00Z")}`)).toBeInTheDocument();
    expect(within(summary).queryByText(/Asked in/)).not.toBeInTheDocument(); // 2 asked, 2 listed
    expect(within(summary).queryByText(/Dec 1, 2026/)).not.toBeInTheDocument(); // first asked: on the customer
    unmount();

    server({ [DETAIL]: [json(200, { ...QUESTION, frequency: 5 })] });
    renderRoute("/inquiries/7");
    expect(await screen.findByText("Asked in 5 conversations (2 listed below)")).toBeInTheDocument();
  });

  it("an ignored question says its waiting customers no longer count as waiting", async () => {
    server({ [DETAIL]: [json(200, { ...QUESTION, status: "ignored" })] });
    renderRoute("/inquiries/7");
    const summary = await screen.findByRole("region", { name: "Question" });
    expect(within(summary).getByText(/1 customer was waiting when it was ignored/)).toBeInTheDocument();
    expect(within(summary).queryByText("1 conversation waiting")).not.toBeInTheDocument();
  });

  it("one header line per customer: short visitor with the full id as a tooltip, conversation, date once, status", async () => {
    server({ [DETAIL]: [json(200, QUESTION)] });
    renderRoute("/inquiries/7");
    const article = await screen.findByRole("article", { name: "Inquiry 11" });
    const visitor = within(article).getByRole("link", { name: "Visitor 6f1c2a3b" });
    expect(visitor).toHaveAttribute("href", `/conversations/visitors/${WAITING_INQUIRY.visitor_id}`);
    expect(visitor).toHaveAttribute("title", WAITING_INQUIRY.visitor_id);
    expect(within(article).getByRole("heading", { level: 3, name: "Visitor 6f1c2a3b" })).toBeInTheDocument();
    expect(within(article).queryByText(WAITING_INQUIRY.visitor_id)).not.toBeInTheDocument();
    // the date once, in the header (the messages keep their own times)
    expect(within(article).getAllByText(/^asked /)).toEqual([within(article).getByText(`asked ${formatDate("2026-12-01T09:00:00Z")}`)]);
    expect(within(article).queryByText("Asked at")).not.toBeInTheDocument();
    expect(within(article).queryByText("Admin answer")).not.toBeInTheDocument(); // waiting: no answer block
  });

  it("answer block: delivered, and not delivered with its reason, in words", async () => {
    const delivered = {
      ...UNDELIVERED_INQUIRY, inquiry_id: 13, status: "delivered", delivered: true,
      delivered_at: "2026-12-03T09:00:05+00:00", not_delivered_reason: null, admin_answer: "Yes, in black.",
    };
    server({ [DETAIL]: [json(200, { ...QUESTION, inquiries: [UNDELIVERED_INQUIRY, delivered] })] });
    renderRoute("/inquiries/7");

    const notSent = await screen.findByRole("article", { name: "Inquiry 12" });
    expect(within(notSent).getByText("Admin answer")).toBeInTheDocument();
    expect(within(notSent).getByText(`answered ${formatDate("2026-12-03T09:00:00Z")}`)).toBeInTheDocument();
    expect(within(notSent).getByText("Yes, from next week.").tagName).toBe("BLOCKQUOTE");
    const failed = within(notSent).getByText("Not delivered:").closest("p");
    expect(failed).toHaveTextContent("Not delivered: the reply adds numbers not in the admin answer");
    expect(failed.closest(".answer-block")).toHaveClass("answer-block--danger");
    expect(within(notSent).queryByText(/^Delivered:/)).not.toBeInTheDocument();

    const sent = screen.getByRole("article", { name: "Inquiry 13" });
    expect(within(sent).getByText("Delivered")).toBeInTheDocument(); // the badge
    const ok = within(sent).getByText("Delivered: the reply is in the customer's chat.");
    expect(ok.closest(".answer-block")).toHaveClass("answer-block--success");
    expect(within(sent).queryByText("Not delivered:")).not.toBeInTheDocument();
  });

  it("explains 'matched by time' in an info tip reachable by keyboard, and keeps the badge on the message", async () => {
    server({ [DETAIL]: [json(200, QUESTION)] });
    renderRoute("/inquiries/7");
    const article = await screen.findByRole("article", { name: "Inquiry 11" });
    expect(within(article).getByRole("heading", { name: "Conversation around this question" })).toBeInTheDocument();
    expect(within(article).queryByRole("tooltip")).not.toBeInTheDocument(); // closed: no long sentence shown
    expect(within(article).getByText(/The server finds the message by time/)).not.toBeVisible();

    const info = within(article).getByRole("button", { name: "How the marked message is found" });
    expect(info).toHaveAccessibleDescription(/The server finds the message by time/);
    expect(info).toHaveAttribute("aria-expanded", "false");

    await userEvent.tab(); // keyboard: tab until the info button has focus
    while (document.activeElement !== info) await userEvent.tab();
    expect(within(article).getByRole("tooltip")).toHaveTextContent(/first customer message saved at or after the inquiry/);
    expect(info).toHaveAttribute("aria-expanded", "true");
    await userEvent.keyboard("{Escape}");
    expect(within(article).queryByRole("tooltip")).not.toBeInTheDocument();

    await userEvent.click(info); // touch / mouse
    expect(within(article).getByRole("tooltip")).toBeVisible();
  });

  it("labels the messages around the trigger honestly, with who said what", async () => {
    server({ [DETAIL]: [json(200, QUESTION)] });
    renderRoute("/inquiries/7");
    const article = await screen.findByRole("article", { name: "Inquiry 11" });
    const items = within(article).getAllByRole("listitem");
    expect(items.map((li) => li.querySelector("strong").textContent)).toEqual(["Customer", "Bot", "Customer", "Bot"]);
    expect(within(items[2]).getByText("Probably raised this question (matched by time)")).toBeInTheDocument();
    expect(within(items[1]).queryByText(/matched by time/)).not.toBeInTheDocument();
  });

  it("with trigger_method link marks the exact message, labels admin and non-normal reply kinds", async () => {
    server({ [DETAIL]: [json(200, LINKED_QUESTION)] });
    renderRoute("/inquiries/7");
    const article = await screen.findByRole("article", { name: "Inquiry 13" });
    const items = within(article).getAllByRole("listitem");
    expect(within(items[2]).getByText("Raised this question")).toBeInTheDocument();
    expect(within(article).queryByText(/matched by time/)).not.toBeInTheDocument();
    expect(within(article).getByRole("button", { name: "How the marked message is known" })).toBeInTheDocument();
    expect(within(items[1]).queryByText("Answer")).not.toBeInTheDocument();
    expect(within(items[3]).getByText("Handoff")).toBeInTheDocument();
    expect(items[4].querySelector("strong")).toHaveTextContent("Admin");
    expect(within(items[4]).queryByText("Answer")).not.toBeInTheDocument();
    expect(within(items[5]).getByText("Error")).toBeInTheDocument();
    expect(within(article).queryByText(/stored as a bot message/)).not.toBeInTheDocument();
  });

  it("shows the server's 404 text and retries", async () => {
    server({
      [DETAIL]: [json(404, { detail: "ledger question 7 does not exist" }), json(200, QUESTION)],
    });
    renderRoute("/inquiries/7");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Could not load the question: ledger question 7 does not exist",
    );
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("do you sell ps5")).toBeInTheDocument();
  });

  it("is reached from the list, and the back button returns to it", async () => {
    server({
      "GET /admin/inquiries?status=waiting": [json(200, { status: "waiting", questions: [QUESTION] })],
      [DETAIL]: [json(200, QUESTION)],
    });
    const { router } = renderRoute("/inquiries");
    await userEvent.click(await screen.findByRole("link", { name: "do you sell ps5" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Question 7" })).toBeInTheDocument();
    await router.navigate(-1);
    expect(await screen.findByRole("table", { name: "Inquiries" })).toBeInTheDocument();
  });
});
