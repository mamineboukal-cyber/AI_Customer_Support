import { describe, expect, it } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { json, renderRoute, server } from "../test-utils";
import { QUESTION } from "./inquiryFixtures";

const DETAIL = "GET /admin/inquiries/7";

describe("inquiry detail", () => {
  it("shows the question, its facts and every customer who asked", async () => {
    server({ [DETAIL]: [json(200, QUESTION)] });
    renderRoute("/inquiries/7");
    expect(screen.getByText("Loading the question…")).toBeInTheDocument();
    expect(await screen.findByText("do you sell ps5")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "Question 7" })).toBeInTheDocument();
    expect(screen.getByText("Pending")).toBeInTheDocument();
    expect(screen.getByText("None yet")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Customers who asked (2)" })).toBeInTheDocument();

    const waiting = screen.getByRole("heading", { name: "Inquiry 11" }).closest("article");
    expect(within(waiting).getByText("Waiting")).toBeInTheDocument();
    expect(within(waiting).getByRole("link", { name: "Conversation 40" })).toHaveAttribute("href", "/conversations/40");
    expect(within(waiting).getByRole("link", { name: QUESTION.inquiries[0].visitor_id })).toHaveAttribute(
      "href",
      `/conversations/visitors/${QUESTION.inquiries[0].visitor_id}`,
    );

    const undelivered = screen.getByRole("heading", { name: "Inquiry 12" }).closest("article");
    expect(within(undelivered).getByText("Answered, not delivered")).toBeInTheDocument();
    expect(within(undelivered).getByText("No visitor")).toBeInTheDocument();
    expect(within(undelivered).getByText("Yes, from next week.")).toBeInTheDocument();
    expect(
      within(undelivered).getByText("the reply adds numbers not in the admin answer: ['5']: 'Yes, in 5 days'"),
    ).toBeInTheDocument();
  });

  it("labels the messages around the trigger honestly, with who said what", async () => {
    server({ [DETAIL]: [json(200, QUESTION)] });
    renderRoute("/inquiries/7");
    const article = (await screen.findByRole("heading", { name: "Inquiry 11" })).closest("article");
    expect(within(article).getByRole("heading", { name: "Conversation around this question" })).toBeInTheDocument();
    const items = within(article).getAllByRole("listitem");
    expect(items.map((li) => li.querySelector("strong").textContent)).toEqual(["Customer", "Bot", "Customer", "Bot"]);
    expect(within(items[2]).getByText("Probably raised this question (matched by time)")).toBeInTheDocument();
    expect(within(items[1]).queryByText(/matched by time/)).not.toBeInTheDocument();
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
