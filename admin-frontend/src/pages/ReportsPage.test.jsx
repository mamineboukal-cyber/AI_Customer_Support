import { describe, expect, it } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { json, renderRoute, server } from "../test-utils";
import { formatDate } from "../format";
import { LIST_ITEM, OLDER_ITEM } from "./reportFixtures";

const LIST = "GET /admin/reports";

describe("reports list", () => {
  it("lists the reports in the API's order with week, themes, inquiries and created time", async () => {
    server({ [LIST]: [json(200, { reports: [LIST_ITEM, OLDER_ITEM] })] });
    renderRoute("/reports");
    expect(screen.getByText("Loading reports…")).toBeInTheDocument();
    const table = await screen.findByRole("table", { name: "Saved reports" });
    const [, first, second] = within(table).getAllByRole("row");
    expect(within(first).getByRole("link", { name: /^Week of Nov 30\s–\sDec 6, 2026$/ })).toHaveAttribute("href", "/reports/4");
    expect(within(first).getByText("3")).toBeInTheDocument();
    expect(within(first).getByText("9")).toBeInTheDocument();
    expect(within(first).getByText(formatDate("2026-12-08T09:00:00Z"))).toBeInTheDocument();
    expect(within(second).getByRole("link", { name: /Nov 23\s–\s29, 2026/ })).toHaveAttribute("href", "/reports/2");
    expect(screen.getByText(/The AI model only groups the questions into themes/)).toBeInTheDocument();
  });

  it("explains what a weekly report is when there is none", async () => {
    server({ [LIST]: [json(200, { reports: [] })] });
    renderRoute("/reports");
    expect(await screen.findByRole("heading", { name: "No report yet" })).toBeInTheDocument();
    expect(screen.getByText(/which themes customers asked about/)).toBeInTheDocument();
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
