import { describe, expect, it } from "vitest";
import { casablancaHour, casablancaToday, finishedWeeks, lastFullWeek } from "./weeks";
import { formatDay, formatWeek, formatWeekday } from "./format";

describe("weeks", () => {
  it("finds the Monday of the last finished week, like the server", () => {
    expect(lastFullWeek("2026-12-09")).toBe("2026-11-30"); // a Wednesday
    expect(lastFullWeek("2026-12-07")).toBe("2026-11-30"); // a Monday: last week is over
    expect(lastFullWeek("2026-12-06")).toBe("2026-11-23"); // a Sunday: this week is not over
  });

  it("lists finished weeks newest first", () => {
    expect(finishedWeeks("2026-12-09", 3)).toEqual(["2026-11-30", "2026-11-23", "2026-11-16"]);
  });

  it("uses the Casablanca day and hour, not the browser's", () => {
    // 23:30 UTC on Dec 6 is already Dec 7 in Casablanca (UTC+1)
    expect(casablancaToday(new Date("2026-12-06T23:30:00Z"))).toBe("2026-12-07");
    expect(casablancaHour(new Date("2026-12-06T23:30:00Z"))).toBe(0);
  });

  it("formats calendar dates without shifting the day", () => {
    expect(formatDay("2026-11-30")).toBe("Monday, November 30, 2026");
    expect(formatWeekday("2026-12-06")).toBe("Sun");
    expect(formatWeek("2026-11-30", "2026-12-06")).toMatch(/^Nov 30\s–\sDec 6, 2026$/);
  });
});
