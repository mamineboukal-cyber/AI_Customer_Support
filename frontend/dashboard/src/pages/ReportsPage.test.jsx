import { describe, expect, it } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { json, renderRoute, server } from "../test-utils";
import { formatDate } from "../format";
import { LIST_ITEM, OLDER_ITEM, REPORT } from "./reportFixtures";

const LIST = "GET /admin/reports";

describe("reports list", () => {
  it("lists the reports in the API's order with the week's figures and top gap", async () => {
    server({ [LIST]: [json(200, { reports: [LIST_ITEM, OLDER_ITEM] })] });
    renderRoute("/reports");
    expect(screen.getByText("Loading reports…")).toBeInTheDocument();
    const table = await screen.findByRole("table", { name: "Weekly reports" });
    const [, first, second] = within(table).getAllByRole("row");
    expect(within(first).getByRole("link", { name: /^Week of Nov 30\s–\sDec 6, 2026$/ })).toHaveAttribute("href", "/reports/4");
    expect(within(first).getByText(formatDate("2026-12-07T09:00:00Z"))).toBeInTheDocument();
    expect([...first.querySelectorAll("td.weekly-metric")].map((td) => td.textContent)).toEqual(["40", "4", "80%"]);
    expect(within(first).getByText("loyalty program")).toBeInTheDocument();
    expect(within(second).getByRole("link", { name: /Nov 23\s–\s29, 2026/ })).toHaveAttribute("href", "/reports/2");
    expect(within(second).getByText("Opens to update")).toBeInTheDocument();
    expect([...second.querySelectorAll("td.weekly-metric")].map((td) => td.textContent)).toEqual(["—", "—", "—"]);
  });

  it("shows compact weeks and changes, and opens a report from any cell", async () => {
    const previous = { ...OLDER_ITEM, conversations: 32, handoffs: 6, satisfaction: 0.8 };
    server({
      [LIST]: [json(200, { reports: [LIST_ITEM, previous] })],
      "GET /admin/reports/4": [json(200, REPORT)],
    });
    const { router } = renderRoute("/reports");
    const table = await screen.findByRole("table");
    expect(within(table).getByText("Nov 30 - Dec 6")).toBeVisible();
    expect(within(table).getByText("Nov 23 - 29")).toBeVisible();
    expect(within(table).getByTitle("Up 8 from the week before")).toHaveTextContent("↑");
    expect(within(table).getByTitle("Down 2 from the week before")).toHaveTextContent("↓");
    expect(within(table).getByTitle("Same as the week before")).toHaveTextContent("=");
    await userEvent.click(within(table).getByText("loyalty program"));
    expect(router.state.location.pathname).toBe("/reports/4");
  });

  it("compares satisfaction in points and skips absent weeks and missing ratings", async () => {
    const next = { ...LIST_ITEM, id: 5, week_start: "2026-12-07", week_end: "2026-12-13", satisfaction: 0.9 };
    const distant = { ...LIST_ITEM, id: 1, week_start: "2026-11-16", week_end: "2026-11-22", satisfaction: null };
    server({ [LIST]: [json(200, { reports: [next, LIST_ITEM, distant] })] });
    renderRoute("/reports");
    const table = await screen.findByRole("table");
    expect(within(table).getByText("Dec 7 - 13")).toBeVisible();
    expect(within(table).getByTitle("Up 10 points from the week before")).toBeVisible();
    expect(within(table).getByText("No ratings")).toBeVisible();
    expect(table.querySelectorAll(".weekly-trend")).toHaveLength(3);
  });

  it("shows reports directly without introductory text or a generate button", async () => {
    server({ [LIST]: [json(200, { reports: [LIST_ITEM] })] });
    renderRoute("/reports");
    await screen.findByRole("table", { name: "Weekly reports" });
    expect(screen.queryByText(/Every Monday the dashboard makes a summary of the week that just ended/)).not.toBeInTheDocument();
    expect(screen.queryByText(/no AI model writes the report/)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /generate/i })).not.toBeInTheDocument();
  });

  it("explains when the first report comes when there is none", async () => {
    server({ [LIST]: [json(200, { reports: [] })] });
    renderRoute("/reports");
    expect(await screen.findByRole("heading", { name: "No report yet" })).toBeInTheDocument();
    expect(screen.getByText(/once a full week, Monday to Sunday, has passed/)).toBeInTheDocument();
  });

  it("shows the server's error and retries", async () => {
    server({
      [LIST]: [json(500, { detail: "could not list the reports: OperationalError: down" }), json(200, { reports: [LIST_ITEM] })],
    });
    renderRoute("/reports");
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load the reports: could not list the reports: OperationalError: down");
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByRole("link", { name: /Week of/ })).toBeInTheDocument();
  });
});
