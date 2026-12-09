import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { json, renderRoute, server } from "../test-utils";
import { STATS } from "./homeFixtures";

const STATS_URL = "GET /admin/stats";

// 19:00 in Casablanca on Wednesday Dec 9, 2026.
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
    server({ [STATS_URL]: [json(200, STATS)] });
    renderRoute("/");
    expect(screen.getByRole("heading", { level: 2, name: "Good evening" })).toBeInTheDocument();
    expect(await screen.findByText(/Today is Wednesday, December 9, 2026 in Casablanca\./)).toBeInTheDocument();
    expect(screen.getByText(/3 customer questions are waiting for an answer\./)).toBeInTheDocument();
    expect(cards()).toEqual([
      ["Conversations today", "8"],
      ["Handoffs today", "1"],
      ["Follow-up promises today", "2"],
      ["Waiting inquiries", "3"],
      ["Documents", "12"],
    ]);
    expect(screen.getByText(/"Today" is the calendar day in Casablanca \(Africa\/Casablanca\)/)).toBeInTheDocument();
  });

  it("has only links as quick actions, and no button that changes data", async () => {
    server({ [STATS_URL]: [json(200, STATS)] });
    renderRoute("/");
    await screen.findByText(/Today is/);
    const quick = within(screen.getByRole("heading", { name: "Quick actions" }).closest("section"));
    expect(quick.getByRole("link", { name: "Upload a document" })).toHaveAttribute("href", "/documents");
    expect(quick.getByRole("link", { name: "Open inquiries" })).toHaveAttribute("href", "/inquiries");
    expect(quick.getByRole("link", { name: "Open settings" })).toHaveAttribute("href", "/settings");
    expect(within(screen.getByRole("main")).queryAllByRole("button")).toHaveLength(0);
  });

  it("shows the stats error with Retry, and keeps the rest of the page", async () => {
    server({
      [STATS_URL]: [json(500, { detail: "could not read the statistics: OperationalError: down" }), json(200, STATS)],
    });
    renderRoute("/");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Could not load today's numbers: could not read the statistics: OperationalError: down",
    );
    expect(screen.getByRole("heading", { name: "Good evening" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Quick actions" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText(/Today is Wednesday/)).toBeInTheDocument();
    expect(cards()).toHaveLength(5);
  });
});
