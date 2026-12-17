import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { json, renderRoute, server } from "../test-utils";
import { conversationDays } from "./HomeActivity";
import { STATS } from "./homeFixtures";
import { LIST_ITEM, OLDER_ITEM, REPORT } from "./reportFixtures";

const STATS_URL = "GET /admin/stats";
const TEAM = "GET /admin/conversations?mode=waiting_human&limit=1";
const VISITORS = "GET /admin/visitors?limit=100&offset=0";
const WAITING = "GET /admin/inquiries?status=waiting";
const REPORTS = "GET /admin/reports";

const q = (id, topic, waiting) => ({ id, topic, status: "pending", frequency: waiting, waiting, first_asked: null, last_asked: null });

// Every Home request answered: stats, waiting questions, reports (+ the newest one).
function allOk(overrides = {}) {
  return server({
    [STATS_URL]: [json(200, STATS)],
    [TEAM]: [json(200, { waiting_human: 4 })],
    [VISITORS]: [json(200, { visitors: [], total: 0 })],
    [WAITING]: [json(200, { status: "waiting", questions: [q(7, "do you sell ps5", 2), q(9, "do you repair laptops", 1)] })],
    [REPORTS]: [json(200, { reports: [LIST_ITEM, OLDER_ITEM] })],
    "GET /admin/reports/4": [json(200, REPORT)],
    ...overrides,
  });
}

function card(name) {
  return within(screen.getByRole("heading", { name }).closest("section"));
}

// Keep the Casablanca reporting day fixed.
beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-12-09T18:00:00Z"));
});
afterEach(() => vi.useRealTimers());

describe("home", () => {
  it("puts three actionable queues first and keeps the secondary counts compact", async () => {
    allOk();
    renderRoute("/");
    const attention = card("Needs attention");
    await attention.findByRole("link", { name: /Waiting for a human/ });
    await attention.findByRole("link", { name: /New waiting today/ });
    const links = attention.getAllByRole("link");
    expect(links.map((link) => link.getAttribute("href"))).toEqual([
      "/inquiries?show=waiting&sort=waiting", "/conversations?mode=waiting_human", "/inquiries?show=waiting&sort=newest",
    ]);
    expect(links[0]).toHaveTextContent(/Waiting inquiries3/);
    expect(links[1]).toHaveTextContent(/Waiting for a human4/);
    expect(links[2]).toHaveTextContent(/New waiting today2/);
    expect(attention.getByText(/Wednesday, December 9/).title).toContain("midnight to midnight");
    const metrics = screen.getByRole("region", { name: "Today's numbers" });
    expect(within(metrics).getAllByRole("group").map((tile) => tile.querySelector("strong").textContent))
      .toEqual(["8", "40", "1", "2", "0", "12"]);
    expect(within(metrics).getByTitle("with at least one message today")).toHaveTextContent("Conversations today");
    expect(screen.queryByText(/midnight to midnight/)).toBeNull();
  });

  it("collapses confirmed empty queues into one positive row", async () => {
    allOk({
      [STATS_URL]: [json(200, { ...STATS, waiting_inquiries: 0, new_waiting_today: 0 })],
      [TEAM]: [json(200, { waiting_human: 0 })],
    });
    renderRoute("/");
    expect(await screen.findByText(/All caught up/)).toBeVisible();
    expect(card("Needs attention").queryAllByRole("link")).toHaveLength(0);
    expect(screen.queryByText("Waiting questions")).toBeNull();
  });

  it("does not claim zero when an older server omits counts", async () => {
    const { messages_today, errors_today, new_waiting_today, ...old } = STATS;
    allOk({ [STATS_URL]: [json(200, { ...old, waiting_inquiries: 0 })], [TEAM]: [json(404, {})] });
    renderRoute("/");
    await screen.findByText("Conversations today");
    expect(screen.queryByText(/All caught up/)).toBeNull();
    expect(screen.queryByText("Messages")).toBeNull();
    expect(screen.queryByText("New waiting today")).toBeNull();
  });

  it("plots seven days ending today, with the helpful share proportional to ratings", async () => {
    allOk({
      [STATS_URL]: [json(200, { ...STATS, ratings_up: 3, ratings_down: 1, satisfaction_rate: 75, satisfaction_days: 30 })],
      [VISITORS]: [json(200, { total: 1, visitors: [{
        id: "a", conversations: 1, messages: 3, first_activity: "2026-12-05T10:00:00Z", last_activity: "2026-12-05T11:00:00Z",
      }] })],
    });
    renderRoute("/");
    const chart = await screen.findByRole("list", { name: "Daily active conversations" });
    expect(within(chart).getAllByRole("listitem").map((li) => li.querySelector("strong").textContent))
      .toEqual(["0", "0", "1", "0", "0", "0", "8"]);
    expect(screen.getByRole("meter")).toHaveAttribute("aria-valuenow", "75");
    expect(screen.getByRole("meter").firstElementChild).toHaveStyle({ width: "75%" });
  });

  it("counts distinct conversations per Casablanca day and skips inactive days", async () => {
    // June, not December: Morocco left UTC+1 for UTC+0 on 2026-09-20, and only newer
    // Node versions know it. In June 23:30 UTC is the next day in Casablanca on all of them.
    const start = "2026-06-03T23:30:00Z";
    const end = "2026-06-08T15:00:00Z";
    allOk({
      [VISITORS]: [json(200, { total: 1, visitors: [
        { id: null, conversations: 2, messages: 5, first_activity: start, last_activity: end },
      ] })],
      "GET /admin/visitors/null/conversations": [json(200, { conversations: [
        { id: 2, first_message: start, last_message: end, messages: 4 },
        { id: 3, first_message: end, last_message: end, messages: 1 },
      ] })],
      "GET /admin/conversations/2": [json(200, { id: 2, inquiries: [],
        messages: [start, start, "2026-06-06T12:00:00Z", end].map((created_at) => ({ created_at })),
      })],
    });
    const days = await conversationDays("2026-06-09", STATS.time_zone, new AbortController().signal);
    expect(days.map((d) => d.count)).toEqual([0, 1, 0, 1, 0, 2, 0]);
  });

  it("pages through recent visitors, stopping at old activity without loading single-day chats", async () => {
    const visitor = (id, day) => ({
      id, conversations: 1, messages: 2, first_activity: day, last_activity: day,
    });
    const recent = "2026-12-08T10:00:00Z";
    const api = allOk({
      [VISITORS]: [json(200, { total: 300, visitors: Array.from({ length: 100 }, (_, id) => visitor(id, recent)) })],
      "GET /admin/visitors?limit=100&offset=100": [json(200, {
        total: 300, visitors: [visitor(100, recent), visitor(101, "2026-12-01T12:00:00Z")],
      })],
    });
    const days = await conversationDays(STATS.day, STATS.time_zone, new AbortController().signal);
    expect(days.map((d) => d.count)).toEqual([0, 0, 0, 0, 0, 101, 0]);
    expect(api.calls).toHaveLength(2);
  });

  it("keeps the queues usable when history fails and retries just the chart", async () => {
    const api = allOk({ [VISITORS]: [json(500, {}), json(200, { total: 0, visitors: [] })] });
    renderRoute("/");
    await screen.findByText(/Conversation history unavailable/);
    expect(card("Needs attention").getAllByRole("link")).toHaveLength(3);
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    await screen.findByRole("list", { name: "Daily active conversations" });
    expect(api.count(STATS_URL)).toBe(1);
  });

  it("has only links as quick actions, and no button that changes data", async () => {
    allOk();
    renderRoute("/");
    await screen.findByText(/Wednesday, December 9/);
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
    expect(screen.getByRole("heading", { name: "Needs attention" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Quick actions" })).toBeInTheDocument();
    expect(await card("Waiting questions").findByRole("link", { name: "do you sell ps5" })).toBeInTheDocument();
    expect(await card("Latest report").findByText("loyalty program")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText(/Wednesday, December 9/)).toBeInTheDocument();
    expect(screen.getByText("Conversations today")).toBeVisible();
  });

  it("needs attention: the waiting questions in the API's order, linked, top 5", async () => {
    const many = Array.from({ length: 7 }, (_, i) => q(i + 1, `question ${i + 1}`, 7 - i));
    allOk({ [WAITING]: [json(200, { status: "waiting", questions: many })] });
    renderRoute("/");
    const attention = card("Waiting questions");
    expect(await attention.findByRole("link", { name: "question 1" })).toHaveAttribute("href", "/inquiries/1");
    expect(attention.getAllByRole("listitem")).toHaveLength(5);
    expect(attention.getByText("7 waiting")).toBeInTheDocument();
    expect(attention.getByRole("link", { name: "All waiting questions (2 more)" })).toHaveAttribute("href", "/inquiries");
  });

  it("needs attention: a friendly message when nothing waits", async () => {
    allOk({ [WAITING]: [json(200, { status: "waiting", questions: [] })] });
    renderRoute("/");
    expect(await card("Waiting questions").findByText(/Nothing is waiting/)).toBeInTheDocument();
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
    const attention = card("Waiting questions");
    const latest = card("Latest report");
    expect(await attention.findByRole("alert")).toHaveTextContent(
      "Could not load the waiting questions: could not list the inquiries: OperationalError: down",
    );
    expect(await latest.findByRole("alert")).toHaveTextContent("Could not load the latest report: report 4 not found");
    expect(await screen.findByText(/Wednesday, December 9/)).toBeInTheDocument();
    expect(screen.getByText("Conversations today")).toBeVisible();

    await userEvent.click(attention.getByRole("button", { name: "Retry" }));
    expect(await attention.findByRole("link", { name: "do you sell ps5" })).toBeInTheDocument();
    expect(latest.getByRole("alert")).toBeInTheDocument(); // still its own error
    await userEvent.click(latest.getByRole("button", { name: "Retry" }));
    expect(await latest.findByText("loyalty program")).toBeInTheDocument();
  });
});
