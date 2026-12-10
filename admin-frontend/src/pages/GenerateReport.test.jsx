import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { json, renderRoute, server } from "../test-utils";
import { LIST_ITEM, REPORT, weeksFixture } from "./reportFixtures";

const LIST = "GET /admin/reports";
const POST = "POST /admin/reports/weekly";
const WEEKS = "GET /admin/reports/weeks?count=12";

// Wednesday Dec 9, 2026, 10:00 UTC (10:00 or 11:00 in Casablanca, depending on the
// runtime's tz database; Wednesday either way): the last finished week is Nov 30 - Dec 6.
beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-12-09T10:00:00Z"));
});
afterEach(() => vi.useRealTimers());

async function openPage() {
  renderRoute("/reports");
  await screen.findByRole("table", { name: "Saved reports" }).catch(() => screen.findByText("No report yet"));
  await waitFor(() => expect(screen.getByRole("button", { name: "Generate report" })).toBeEnabled());
}

async function clickGenerate() {
  await userEvent.click(screen.getByRole("button", { name: "Generate report" }));
  return screen.getByRole("alertdialog", { name: "Generate the report?" });
}

describe("generate a report", () => {
  it("offers only Mondays of finished weeks, the last one by default, and marks saved ones", async () => {
    server({ [WEEKS]: [json(200, weeksFixture())], [LIST]: [json(200, { reports: [LIST_ITEM] })] });
    await openPage();
    const options = within(screen.getByLabelText("Week")).getAllByRole("option");
    expect(options).toHaveLength(12);
    expect(options[0]).toHaveValue("");
    expect(options[0].textContent).toMatch(/^Last finished week \(Nov 30\s–\sDec 6, 2026\) · report saved$/);
    expect(options[1]).toHaveValue("2026-11-23");
    expect(options[11]).toHaveValue("2026-09-14");
    expect(options.slice(1).every((o) => new Date(`${o.value}T00:00:00Z`).getUTCDay() === 1)).toBe(true);
  });

  it("marks saved weeks from the server's weeks route, not from the reports list", async () => {
    const s = server({
      [WEEKS]: [json(200, weeksFixture({ "2026-11-23": 2 }))],
      [LIST]: [json(200, { reports: [] })],
    });
    await openPage();
    const options = within(screen.getByLabelText("Week")).getAllByRole("option");
    expect(options[0].textContent).not.toMatch(/report saved/);
    expect(options[1].textContent).toMatch(/^Nov 23\s–\s29, 2026 · report saved$/);
    expect(s.count(WEEKS)).toBe(1);
  });

  it("falls back to the weeks worked out in the browser on a server without the route", async () => {
    server({ [WEEKS]: [json(404, { detail: "Not Found" })], [LIST]: [json(200, { reports: [LIST_ITEM] })] });
    await openPage();
    const options = within(screen.getByLabelText("Week")).getAllByRole("option");
    expect(options).toHaveLength(12);
    expect(options[0].textContent).toMatch(/^Last finished week \(Nov 30\s–\sDec 6, 2026\) · report saved$/);
    expect(options[1]).toHaveValue("2026-11-23");
  });

  it("falls back to the browser's weeks when the weeks route returns an empty list", async () => {
    server({ [WEEKS]: [json(200, { weeks: [] })], [LIST]: [json(200, { reports: [LIST_ITEM] })] });
    await openPage();
    const options = within(screen.getByLabelText("Week")).getAllByRole("option");
    expect(options).toHaveLength(12);
    expect(options[0].textContent).toMatch(/^Last finished week \(Nov 30\s–\sDec 6, 2026\)/);
  });

  // Casablanca midnight, in May-June 2026 where every tz database agrees on UTC+1.
  it("works out the browser's weeks on the Casablanca calendar on a Sunday at 23:30", async () => {
    vi.setSystemTime(new Date("2026-05-31T22:30:00Z")); // Sunday May 31, 23:30 in Casablanca
    server({ [WEEKS]: [json(404, { detail: "Not Found" })], [LIST]: [json(200, { reports: [] })] });
    await openPage();
    const options = within(screen.getByLabelText("Week")).getAllByRole("option");
    expect(options[0].textContent).toMatch(/^Last finished week \(May 18\s–\s24, 2026\)$/);
    expect(options[1]).toHaveValue("2026-05-11");
  });

  it("works out the browser's weeks on the Casablanca calendar on a Monday at 00:30", async () => {
    vi.setSystemTime(new Date("2026-05-31T23:30:00Z")); // Monday June 1, 00:30 in Casablanca, still Sunday in UTC
    server({ [WEEKS]: [json(404, { detail: "Not Found" })], [LIST]: [json(200, { reports: [] })] });
    await openPage();
    const options = within(screen.getByLabelText("Week")).getAllByRole("option");
    expect(options[0].textContent).toMatch(/^Last finished week \(May 25\s–\s31, 2026\)$/);
    expect(options[1]).toHaveValue("2026-05-18");
  });

  it("names the week of a 409 from the response in the replace confirmation", async () => {
    server({
      [WEEKS]: [json(200, weeksFixture())],
      [LIST]: [json(200, { reports: [LIST_ITEM] })],
      [POST]: [json(409, { detail: "a report for that week already exists", week_start: "2026-11-23" })],
    });
    await openPage();
    await userEvent.click(within(await clickGenerate()).getByRole("button", { name: "Generate" }));
    await userEvent.click(await screen.findByRole("button", { name: "Replace it" }));
    const dialog = screen.getByRole("alertdialog", { name: /^Replace the report of Nov 23\s–\s29, 2026\?$/ });
    expect(dialog).toHaveTextContent(/Week: Nov 23\s–\s29, 2026\./);
  });

  it("confirms first: cancel sends nothing", async () => {
    const s = server({ [WEEKS]: [json(200, weeksFixture())], [LIST]: [json(200, { reports: [] })] });
    await openPage();
    const dialog = await clickGenerate();
    expect(dialog).toHaveTextContent("This calls the AI model once");
    expect(dialog).toHaveTextContent("then saves a report");
    await userEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(s.count(POST)).toBe(0);
  });

  it("generates, shows it is working, prevents a double click and reloads the list", async () => {
    let finish;
    const s = server({
      [WEEKS]: [json(200, weeksFixture())],
      [LIST]: [json(200, { reports: [] }), json(200, { reports: [LIST_ITEM] })],
      [POST]: [() => new Promise((resolve) => (finish = resolve))],
    });
    await openPage();
    await userEvent.selectOptions(screen.getByLabelText("Week"), "2026-11-23");
    const dialog = await clickGenerate();
    expect(dialog).toHaveTextContent(/Week: Nov 23\s–\s29, 2026\./);
    await userEvent.dblClick(within(dialog).getByRole("button", { name: "Generate" }));
    expect(within(dialog).getByRole("button", { name: "Generating…" })).toBeDisabled();
    expect(screen.getByText(/the AI model is grouping the questions/)).toBeInTheDocument();
    expect(s.count(POST)).toBe(1);
    expect(s.body(POST)).toEqual({ week_start: "2026-11-23", replace: false });

    finish(json(200, REPORT));
    expect(await screen.findByText(/^Report saved for the week of Nov 30\s–\sDec 6, 2026\.$/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open the report" })).toHaveAttribute("href", "/reports/4");
    expect(screen.getByRole("button", { name: "Generate report" })).toBeEnabled();
    await waitFor(() => expect(s.count(LIST)).toBe(2));
    expect(await screen.findByRole("table", { name: "Saved reports" })).toBeInTheDocument();
    expect(s.count(POST)).toBe(1);
  });

  it("sends no week_start for the default week", async () => {
    const s = server({ [WEEKS]: [json(200, weeksFixture())], [LIST]: [json(200, { reports: [] })], [POST]: [json(200, REPORT)] });
    await openPage();
    await userEvent.click(within(await clickGenerate()).getByRole("button", { name: "Generate" }));
    await screen.findByText(/Report saved/);
    expect(s.body(POST)).toEqual({ replace: false });
  });

  it("on 409 shows the server's text and offers Replace it, with its own confirmation", async () => {
    const s = server({
      [WEEKS]: [json(200, weeksFixture())],
      [LIST]: [json(200, { reports: [LIST_ITEM] })],
      [POST]: [json(409, { detail: "a report for the week of 2026-11-30 already exists" }), json(200, REPORT)],
    });
    await openPage();
    await userEvent.click(within(await clickGenerate()).getByRole("button", { name: "Generate" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("a report for the week of 2026-11-30 already exists.");

    await userEvent.click(screen.getByRole("button", { name: "Replace it" }));
    const replace = screen.getByRole("alertdialog", { name: /^Replace the report of Nov 30\s–\sDec 6, 2026\?$/ });
    expect(replace).toHaveTextContent("overwritten by a new one");
    await userEvent.click(within(replace).getByRole("button", { name: "Cancel" }));
    expect(s.count(POST)).toBe(1);

    await userEvent.click(screen.getByRole("button", { name: "Replace it" }));
    await userEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: "Replace" }));
    expect(await screen.findByText(/Report saved for the week of/)).toBeInTheDocument();
    expect(s.count(POST)).toBe(2);
    expect(JSON.parse(s.fn.mock.calls.filter(([u]) => u === "/admin/reports/weekly")[1][1].body)).toEqual({ replace: true });
    expect(screen.queryByRole("button", { name: "Replace it" })).not.toBeInTheDocument();
  });

  it("shows the server's text for 502 and 422, and that nothing was saved", async () => {
    server({
      [WEEKS]: [json(200, weeksFixture())],
      [LIST]: [json(200, { reports: [] })],
      [POST]: [
        json(502, { detail: "could not group the topics: ValueError: the model did not return JSON: ''" }),
        json(422, { detail: "the week of 2026-12-07 is not over yet" }),
      ],
    });
    await openPage();
    await userEvent.click(within(await clickGenerate()).getByRole("button", { name: "Generate" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The report was not generated: could not group the topics: ValueError: the model did not return JSON: '' Nothing was saved.",
    );
    await userEvent.click(within(await clickGenerate()).getByRole("button", { name: "Generate" }));
    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent(
        "The report was not generated: the week of 2026-12-07 is not over yet Nothing was saved.",
      ),
    );
    expect(screen.queryByRole("button", { name: "Replace it" })).not.toBeInTheDocument();
  });
});
