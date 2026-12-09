import { describe, expect, it } from "vitest";
import { fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { json, renderRoute, server } from "../test-utils";
import { REPORT } from "./reportFixtures";

const DETAIL = "GET /admin/reports/4";

describe("report detail", () => {
  it("shows the week with its dates and time zone, and says who counted", async () => {
    server({ [DETAIL]: [json(200, REPORT)] });
    renderRoute("/reports/4");
    expect(screen.getByText("Loading the report…")).toBeInTheDocument();
    expect(await screen.findByRole("heading", { level: 1, name: /^Week of Nov 30\s–\sDec 6, 2026$/ })).toBeInTheDocument();
    expect(
      screen.getByText(/Monday, November 30, 2026 to Sunday, December 6, 2026, Casablanca time \(Africa\/Casablanca\)\./),
    ).toBeInTheDocument();
    expect(screen.getByText(/The AI model only groups the questions into themes\. Every number is counted by the server's code\./)).toBeInTheDocument();
  });

  it("shows the week's numbers from the API", async () => {
    server({ [DETAIL]: [json(200, REPORT)] });
    renderRoute("/reports/4");
    const totals = (await screen.findByRole("heading", { name: "The week in numbers" })).closest("section");
    const cards = [...totals.querySelectorAll(".stat")].map((c) => [c.querySelector(".stat__label").textContent, c.querySelector(".stat__value").textContent]);
    expect(cards).toEqual([
      ["Conversations", "40"],
      ["Messages", "310"],
      ["Handoffs", "6"],
      ["Errors", "1"],
      ["Inquiries", "9"],
      ["Questions", "5"],
      ["Customers waiting", "3"],
    ]);
  });

  it("draws one bar per day with the API's numbers, and a table of them", async () => {
    server({ [DETAIL]: [json(200, REPORT)] });
    renderRoute("/reports/4");
    const chart = (await screen.findByRole("heading", { name: "Inquiries per day" })).closest("section");
    expect(within(chart).getByRole("img", { name: "Bar chart of inquiries per day, 9 in the week." })).toBeInTheDocument();
    const days = within(chart).getAllByTestId("chart-day");
    expect(days.map((g) => g.querySelector(".chart__day").textContent)).toEqual(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]);
    expect(days.map((g) => g.querySelectorAll("path").length)).toEqual([1, 0, 1, 1, 0, 1, 1]); // no bar for 0
    // the peak is labelled; any bar shows its value on hover
    expect(days[2].querySelector(".chart__value").textContent).toBe("3");
    fireEvent.mouseEnter(days[5]);
    expect(days[5].querySelector(".chart__value").textContent).toBe("2");
    expect(days[5]).toHaveAccessibleName("Saturday, December 5, 2026: 2 inquiries");

    const rows = within(chart).getAllByRole("row").slice(1).map((tr) => tr.textContent);
    expect(rows[0]).toBe("Monday, November 30, 20261");
    expect(rows).toHaveLength(7);
  });

  it("lists the themes in the API's order, Other last, with links to the questions", async () => {
    server({ [DETAIL]: [json(200, REPORT)] });
    renderRoute("/reports/4");
    const themes = (await screen.findByRole("heading", { name: "Themes (3)" })).closest("section");
    expect(within(themes).getAllByRole("heading", { level: 3 }).map((h) => h.textContent)).toEqual([
      "Game consoles",
      "Repairs",
      "Other",
    ]);
    const consoles = within(themes).getByRole("heading", { name: "Game consoles" }).closest("article");
    expect(within(consoles).getByText("2 questions · 5 inquiries · 2 customers waiting")).toBeInTheDocument();
    expect(within(consoles).getByRole("link", { name: "do you sell ps5" })).toHaveAttribute("href", "/inquiries/7");
    expect(within(consoles).getByText("4 inquiries")).toBeInTheDocument();
  });

  it("says so when the week has no themes", async () => {
    server({ [DETAIL]: [json(200, { ...REPORT, groups: [], totals: { ...REPORT.totals, inquiries: 0, questions: 0 } })] });
    renderRoute("/reports/4");
    expect(await screen.findByText("No question went unanswered this week, so there are no themes.")).toBeInTheDocument();
  });

  it("shows the server's 404 text and retries", async () => {
    server({ [DETAIL]: [json(404, { detail: "report 4 not found" }), json(200, REPORT)] });
    renderRoute("/reports/4");
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load the report: report 4 not found");
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByRole("heading", { name: "Themes (3)" })).toBeInTheDocument();
  });
});
