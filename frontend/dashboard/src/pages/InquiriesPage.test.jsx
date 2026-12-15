import { describe, expect, it } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { json, renderRoute, server } from "../test-utils";
import { formatDate } from "../format";

const OLD = { id: 1, topic: "do you repair laptops", status: "pending", frequency: 4, waiting: 3, first_asked: "2026-11-01T09:00:00+00:00", last_asked: "2026-11-05T09:00:00+00:00" };
const NEW = { id: 2, topic: "do you sell ps5", status: "reviewed", frequency: 1, waiting: 1, first_asked: "2026-12-01T09:00:00+00:00", last_asked: "2026-12-01T09:00:00+00:00" };
const IGNORED = { id: 3, topic: "can i pay in bitcoin", status: "ignored", frequency: 2, waiting: 0, first_asked: "2026-11-10T09:00:00+00:00", last_asked: "2026-11-11T09:00:00+00:00" };

const WAITING = "GET /admin/inquiries?status=waiting";
const ALL = "GET /admin/inquiries?status=all";

function questionsIn(table) {
  return within(table).getAllByRole("link").map((a) => a.textContent);
}

describe("inquiries list", () => {
  it("shows the waiting questions, newest first, with the API's fields", async () => {
    server({ [WAITING]: [json(200, { status: "waiting", questions: [OLD, NEW] })] });
    renderRoute("/inquiries");
    expect(screen.getByText("Loading inquiries…")).toBeInTheDocument();
    const table = await screen.findByRole("table", { name: "Inquiries" });
    expect(questionsIn(table)).toEqual(["do you sell ps5", "do you repair laptops"]);
    const row = within(table).getAllByRole("row")[2];
    expect(within(row).getByText("Pending")).toBeInTheDocument();
    expect(within(row).getByText("3")).toBeInTheDocument();
    expect(within(row).getByText("4")).toBeInTheDocument();
    expect(within(row).getByText(formatDate("2026-11-01T09:00:00Z"))).toBeInTheDocument();
    expect(within(table).getByRole("link", { name: "do you sell ps5" })).toHaveAttribute("href", "/inquiries/2");
  });

  it("can keep the server's order (most waiting first)", async () => {
    server({ [WAITING]: [json(200, { status: "waiting", questions: [OLD, NEW] })] });
    renderRoute("/inquiries");
    await screen.findByRole("table");
    await userEvent.selectOptions(screen.getByLabelText("Order"), "Most customers waiting first");
    expect(questionsIn(screen.getByRole("table"))).toEqual(["do you repair laptops", "do you sell ps5"]);
  });

  it("asks the API for all questions, and filters one status in the page", async () => {
    const s = server({
      [WAITING]: [json(200, { status: "waiting", questions: [NEW] })],
      [ALL]: [json(200, { status: "all", questions: [OLD, NEW, IGNORED] })],
    });
    const { router } = renderRoute("/inquiries");
    await screen.findByRole("table");

    await userEvent.selectOptions(screen.getByLabelText("Show"), "All questions");
    await waitFor(() => expect(questionsIn(screen.getByRole("table"))).toHaveLength(3));
    expect(router.state.location.search).toBe("?show=all");

    await userEvent.selectOptions(screen.getByLabelText("Show"), "Ignored");
    expect(questionsIn(screen.getByRole("table"))).toEqual(["can i pay in bitcoin"]);
    expect(s.count(ALL)).toBe(1); // the status filter does not ask the API again
  });

  it("shows an empty state for no waiting customer and for an empty filter", async () => {
    server({
      [WAITING]: [json(200, { status: "waiting", questions: [] })],
      [ALL]: [json(200, { status: "all", questions: [OLD] })],
    });
    renderRoute("/inquiries");
    expect(await screen.findByText("No customer is waiting for an answer.")).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Show"), "Resolved");
    expect(await screen.findByText("No question matches this filter.")).toBeInTheDocument();
  });

  it("shows the server's error and retries", async () => {
    server({
      [WAITING]: [
        json(500, { detail: "could not list the inquiries: OperationalError: down" }),
        json(200, { status: "waiting", questions: [NEW] }),
      ],
    });
    renderRoute("/inquiries");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Could not load the inquiries: could not list the inquiries: OperationalError: down",
    );
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByRole("link", { name: "do you sell ps5" })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});
