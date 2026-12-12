import { describe, expect, it } from "vitest";
import { fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { json, renderRoute, server } from "../test-utils";
import { REPORT } from "./reportFixtures";

const DETAIL = "GET /admin/reports/4";

function section(name) {
  return screen.getByRole("heading", { name }).closest("section");
}

function cardsOf(element) {
  return [...element.querySelectorAll(".stat")].map((c) => [
    c.querySelector(".stat__label").textContent,
    c.querySelector(".stat__value").textContent,
    c.querySelector(".stat__hint")?.textContent ?? null,
    c.querySelector(".stat__hint--good") ? "good" : c.querySelector(".stat__hint--bad") ? "bad" : null,
  ]);
}

describe("report detail", () => {
  it("shows the week with its dates and time zone, and says who counted", async () => {
    server({ [DETAIL]: [json(200, REPORT)] });
    renderRoute("/reports/4");
    expect(screen.getByText("Loading the report…")).toBeInTheDocument();
    expect(await screen.findByRole("heading", { level: 1, name: /^Week of Nov 30\s–\sDec 6, 2026$/ })).toBeInTheDocument();
    expect(
      screen.getByText(/Monday, November 30, 2026 to Sunday, December 6, 2026, Casablanca time \(Africa\/Casablanca\)\./),
    ).toBeInTheDocument();
    expect(screen.getByText(/Every number is counted by the server's code; no AI model writes the report\./)).toBeInTheDocument();
  });

  it("compares the week with the one before, green for good news", async () => {
    server({ [DETAIL]: [json(200, REPORT)] });
    renderRoute("/reports/4");
    await screen.findByRole("heading", { name: "Compared with the week before" });
    expect(cardsOf(section("Compared with the week before"))).toEqual([
      ["Conversations", "40", "Up 8 from the week before. Week before: 32", null],
      ["Handoffs", "4", "Down 2 from the week before. Week before: 6", "good"],
      ["Satisfaction", "80%", "Up 10 points from the week before. Week before: 70%", "good"],
    ]);
  });

  it("marks bad news red and says when there is nothing to compare", async () => {
    const comparison = [
      { metric: "conversations", this_week: 5, previous_week: 5, change: 0, trend: "same", better: null },
      { metric: "handoffs", this_week: 6, previous_week: 4, change: 2, trend: "up", better: false },
      { metric: "satisfaction", this_week: null, previous_week: 0.7, change: null, trend: null, better: null },
    ];
    server({ [DETAIL]: [json(200, { ...REPORT, comparison })] });
    renderRoute("/reports/4");
    await screen.findByRole("heading", { name: "Compared with the week before" });
    expect(cardsOf(section("Compared with the week before"))).toEqual([
      ["Conversations", "5", "Same as the week before. Week before: 5", null],
      ["Handoffs", "6", "Up 2 from the week before. Week before: 4", "bad"],
      ["Satisfaction", "No ratings", "Nothing to compare with the week before. Week before: 70%", null],
    ]);
  });

  it("lists the top gaps in the API's order, each with what to do", async () => {
    server({ [DETAIL]: [json(200, REPORT)] });
    renderRoute("/reports/4");
    await screen.findByRole("heading", { name: "Top knowledge gaps" });
    const gaps = section("Top knowledge gaps");
    expect(within(gaps).getAllByRole("heading", { level: 3 }).map((h) => h.textContent)).toEqual([
      "loyalty program",
      "warranty for a laptop bought abroad",
      "delivery to Dakhla",
    ]);
    const loyalty = within(gaps).getByRole("heading", { name: "loyalty program" }).closest("article");
    expect(within(loyalty).getByText("5 customer messages · 4 conversations")).toBeInTheDocument();
    expect(within(loyalty).getByText(/answer the question in Inquiries and save it/)).toBeInTheDocument();
    expect(within(loyalty).getByText("“points for my orders?”")).toBeInTheDocument();
    expect(within(loyalty).getByRole("link", { name: "Open the question" })).toHaveAttribute("href", "/inquiries/7");
    const warranty = within(gaps).getByRole("heading", { name: "warranty for a laptop bought abroad" }).closest("article");
    expect(within(warranty).getByText(/correct or complete the document/)).toBeInTheDocument();
    expect(within(warranty).queryByRole("link")).not.toBeInTheDocument();
    expect(within(gaps).queryByText(/handed these customers/)).not.toBeInTheDocument(); // a handoff alone is no gap
    expect(within(gaps).getByRole("link", { name: "All knowledge gaps" })).toHaveAttribute("href", "/knowledge-gaps");
  });

  it("says what improved since the week before", async () => {
    server({ [DETAIL]: [json(200, REPORT)] });
    renderRoute("/reports/4");
    await screen.findByRole("heading", { name: "What improved" });
    const items = within(section("What improved")).getAllByRole("listitem").map((li) => li.textContent);
    expect(items).toEqual([
      "store in dubai Answered and saved to the knowledge base · 3 customer messages the week before",
      "gift wrapping No customer ran into it this week · 1 customer message the week before",
    ]);
  });

  it("says so when the week has no gap and nothing improved", async () => {
    server({ [DETAIL]: [json(200, { ...REPORT, top_gaps: [], improved: [] })] });
    renderRoute("/reports/4");
    expect(await screen.findByText("No knowledge gap this week: the bot answered every question.")).toBeInTheDocument();
    expect(screen.getByText("None of the week before's gaps has gone away yet.")).toBeInTheDocument();
  });

  it("shows the other numbers and one bar per day", async () => {
    server({ [DETAIL]: [json(200, REPORT)] });
    renderRoute("/reports/4");
    await screen.findByRole("heading", { name: "More numbers" });
    expect(cardsOf(section("More numbers")).map(([label, value]) => [label, value])).toEqual([
      ["Messages", "310"],
      ["Errors", "1"],
      ["Inquiries", "9"],
      ["Thumbs up", "16"],
      ["Thumbs down", "4"],
    ]);
    const chart = section("Inquiries per day");
    expect(within(chart).getByRole("img", { name: "Bar chart of inquiries per day, 9 in the week." })).toBeInTheDocument();
    const days = within(chart).getAllByTestId("chart-day");
    expect(days.map((g) => g.querySelectorAll("path").length)).toEqual([1, 0, 1, 1, 0, 1, 1]); // no bar for 0
    fireEvent.mouseEnter(days[5]);
    expect(days[5]).toHaveAccessibleName("Saturday, December 5, 2026: 2 inquiries");
  });

  it("shows the server's 404 text and retries", async () => {
    server({ [DETAIL]: [json(404, { detail: "report 4 not found" }), json(200, REPORT)] });
    renderRoute("/reports/4");
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load the report: report 4 not found");
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByRole("heading", { name: "Top knowledge gaps" })).toBeInTheDocument();
  });
});
