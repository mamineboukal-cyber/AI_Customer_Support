import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { json, renderRoute, server } from "../test-utils";
import { STATS } from "./homeFixtures";
import { LIST_ITEM, OLDER_ITEM, REPORT } from "./reportFixtures";

const STATS_URL = "GET /admin/stats";
const WAITING = "GET /admin/inquiries?status=waiting";
const REPORTS = "GET /admin/reports";

const q = (id, topic, waiting) => ({ id, topic, status: "pending", frequency: waiting, waiting, first_asked: null, last_asked: null });

// Every Home request answered: stats, waiting questions, reports (+ the newest one).
function allOk(overrides = {}) {
  return server({
    [STATS_URL]: [json(200, STATS)],
    [WAITING]: [json(200, { status: "waiting", questions: [q(7, "do you sell ps5", 2), q(9, "do you repair laptops", 1)] })],
    [REPORTS]: [json(200, { reports: [LIST_ITEM, OLDER_ITEM] })],
    "GET /admin/reports/4": [json(200, REPORT)],
    ...overrides,
  });
}

function card(name) {
  return within(screen.getByRole("heading", { name }).closest("section"));
}

// Wednesday Dec 9, 2026, 18:00 UTC: 18:00 or 19:00 in Casablanca depending on the
// runtime's tz database, "Good evening" either way.
beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-12-09T18:00:00Z"));
});
afterEach(() => vi.useRealTimers());

function cards() {
  return [...document.querySelectorAll(".stats--home .stat")].map((c) => [
    c.querySelector(".stat__label").textContent,
    c.querySelector(".stat__value").textContent,
  ]);
}

describe("home", () => {
  it("greets by the Casablanca time and shows the stats route's numbers", async () => {
    allOk();
    renderRoute("/");
    expect(screen.getByRole("heading", { level: 2, name: "Good evening" })).toBeInTheDocument();
    expect(await screen.findByText(/Today is Wednesday, December 9, 2026 in Casablanca\./)).toBeInTheDocument();
    expect(screen.getByText(/3 inquiries are waiting for an answer\./)).toBeInTheDocument();
    expect(cards()).toEqual([
      ["Conversations today", "8"],
      ["Handoffs today", "1"],
      ["Follow-up promises today", "2"],
      ["Waiting inquiries", "3"],
      ["Documents", "12"],
      ["Messages today", "40"],
      ["Errors today", "0"],
      ["New waiting today", "2"],
    ]);
    expect(screen.getByText(/"Today" is the calendar day in Casablanca \(Africa\/Casablanca\)/)).toBeInTheDocument();
  });

  it("hides the cards whose field an older server leaves out", async () => {
    const { messages_today, errors_today, new_waiting_today, ...old } = STATS;
    allOk({ [STATS_URL]: [json(200, { ...old, errors_today: 0 })] });
    renderRoute("/");
    await screen.findByText(/Today is/);
    const labels = cards().map(([l]) => l);
    expect(labels).toContain("Errors today");
    expect(labels).not.toContain("Messages today");
    expect(labels).not.toContain("New waiting today");
  });

  it("has only links as quick actions, and no button that changes data", async () => {
    allOk();
    renderRoute("/");
    await screen.findByText(/Today is/);
    const quick = within(screen.getByRole("heading", { name: "Quick actions" }).closest("section"));
    expect(quick.getByRole("link", { name: "Upload a document" })).toHaveAttribute("href", "/documents");
    expect(quick.getByRole("link", { name: "Open inquiries" })).toHaveAttribute("href", "/inquiries");
    expect(quick.getByRole("link", { name: "Open settings" })).toHaveAttribute("href", "/settings");
    expect(within(screen.getByRole("main")).queryAllByRole("button")).toHaveLength(0);
  });

  it("shows the stats error with Retry, and keeps the rest of the page", async () => {
    allOk({
      [STATS_URL]: [json(500, { detail: "could not read the statistics: OperationalError: down" }), json(200, STATS)],
    });
    renderRoute("/");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Could not load today's numbers: could not read the statistics: OperationalError: down",
    );
    expect(screen.getByRole("heading", { name: "Good evening" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Quick actions" })).toBeInTheDocument();
    expect(await card("Needs attention").findByRole("link", { name: "do you sell ps5" })).toBeInTheDocument();
    expect(await card("Latest report").findByText("loyalty program")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText(/Today is Wednesday/)).toBeInTheDocument();
    expect(cards()).toHaveLength(8);
  });

  it("needs attention: the waiting questions in the API's order, linked, top 5", async () => {
    const many = Array.from({ length: 7 }, (_, i) => q(i + 1, `question ${i + 1}`, 7 - i));
    allOk({ [WAITING]: [json(200, { status: "waiting", questions: many })] });
    renderRoute("/");
    const attention = card("Needs attention");
    expect(await attention.findByRole("link", { name: "question 1" })).toHaveAttribute("href", "/inquiries/1");
    expect(attention.getAllByRole("listitem")).toHaveLength(5);
    expect(attention.getByText("7 waiting")).toBeInTheDocument();
    expect(attention.getByRole("link", { name: "All waiting questions (2 more)" })).toHaveAttribute("href", "/inquiries");
  });

  it("needs attention: a friendly message when nothing waits", async () => {
    allOk({ [WAITING]: [json(200, { status: "waiting", questions: [] })] });
    renderRoute("/");
    expect(await card("Needs attention").findByText(/Nothing is waiting/)).toBeInTheDocument();
  });

  it("latest report: the newest week, its top gaps and a link", async () => {
    const s = allOk();
    renderRoute("/");
    const latest = card("Latest report");
    expect(await latest.findByRole("heading", { name: /^Week of Nov 30\s–\sDec 6, 2026$/ })).toBeInTheDocument();
    expect(latest.getByText("40 conversations · satisfaction 80%.")).toBeInTheDocument();
    const gaps = within(latest.getByRole("list", { name: "Top knowledge gaps" })).getAllByRole("listitem");
    expect(gaps.map((li) => li.textContent)).toEqual([
      "loyalty program5 customer messages",
      "warranty for a laptop bought abroad2 customer messages",
      "delivery to Dakhla1 customer message",
    ]);
    expect(latest.getByRole("link", { name: "Open the report" })).toHaveAttribute("href", "/reports/4");
    expect(s.count("GET /admin/reports/2")).toBe(0);
  });

  it("latest report: says when the first one comes when there is none", async () => {
    const s = allOk({ [REPORTS]: [json(200, { reports: [] })] });
    renderRoute("/");
    const latest = card("Latest report");
    expect(await latest.findByText(/No report yet/)).toBeInTheDocument();
    expect(latest.getByRole("link", { name: "Go to Reports" })).toHaveAttribute("href", "/reports");
    expect(s.count("GET /admin/reports/4")).toBe(0);
  });

  it("each failing request shows its own error and Retry; the other cards still work", async () => {
    allOk({
      [WAITING]: [json(500, { detail: "could not list the inquiries: OperationalError: down" }), json(200, { status: "waiting", questions: [q(7, "do you sell ps5", 2)] })],
      "GET /admin/reports/4": [json(404, { detail: "report 4 not found" }), json(200, REPORT)],
    });
    renderRoute("/");
    const attention = card("Needs attention");
    const latest = card("Latest report");
    expect(await attention.findByRole("alert")).toHaveTextContent(
      "Could not load the waiting questions: could not list the inquiries: OperationalError: down",
    );
    expect(await latest.findByRole("alert")).toHaveTextContent("Could not load the latest report: report 4 not found");
    expect(await screen.findByText(/Today is Wednesday/)).toBeInTheDocument();
    expect(cards()).toHaveLength(8);

    await userEvent.click(attention.getByRole("button", { name: "Retry" }));
    expect(await attention.findByRole("link", { name: "do you sell ps5" })).toBeInTheDocument();
    expect(latest.getByRole("alert")).toBeInTheDocument(); // still its own error
    await userEvent.click(latest.getByRole("button", { name: "Retry" }));
    expect(await latest.findByText("loyalty program")).toBeInTheDocument();
  });
});
