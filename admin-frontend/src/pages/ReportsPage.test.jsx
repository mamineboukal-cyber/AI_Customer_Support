import { describe, expect, it } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { json, renderRoute, server } from "../test-utils";
import { formatDate } from "../format";
import { LIST_ITEM, OLDER_ITEM } from "./reportFixtures";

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
    expect([...first.querySelectorAll("td.num")].map((td) => td.textContent)).toEqual(["40", "4", "80%"]);
    expect(within(first).getByText("loyalty program")).toBeInTheDocument();
    expect(within(second).getByRole("link", { name: /Nov 23\s–\s29, 2026/ })).toHaveAttribute("href", "/reports/2");
    expect(within(second).getByText("Opens to update")).toBeInTheDocument();
    expect([...second.querySelectorAll("td.num")].map((td) => td.textContent)).toEqual(["—", "—", "—"]);
  });

  it("says the report is made every Monday, with no button to make one", async () => {
    server({ [LIST]: [json(200, { reports: [LIST_ITEM] })] });
    renderRoute("/reports");
    await screen.findByRole("table", { name: "Weekly reports" });
    expect(screen.getByText(/Every Monday the dashboard makes a summary of the week that just ended/)).toBeInTheDocument();
    expect(screen.getByText(/no AI model writes the report/)).toBeInTheDocument();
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
