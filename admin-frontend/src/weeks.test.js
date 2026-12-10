import { afterEach, describe, expect, it, vi } from "vitest";
import { casablancaHour, casablancaToday, finishedWeeks, lastFullWeek } from "./weeks";
import { formatDay, formatWeek, formatWeekday } from "./format";

// Morocco left UTC+1 for UTC+0 on 2026-09-20 (tzdata 2026c and later), so the offset
// of a given instant depends on the tz database the runtime ships. The instants below
// are in May-June 2026, where every tz database version agrees on UTC+1.
const SUNDAY_2330 = "2026-05-31T22:30:00Z"; // Sunday May 31, 23:30 in Casablanca
const MONDAY_0030 = "2026-05-31T23:30:00Z"; // Monday June 1, 00:30 in Casablanca (still Sunday in UTC)

afterEach(() => vi.useRealTimers());

describe("weeks", () => {
  it("finds the Monday of the last finished week, like the server", () => {
    expect(lastFullWeek("2026-12-09")).toBe("2026-11-30"); // a Wednesday
    expect(lastFullWeek("2026-12-07")).toBe("2026-11-30"); // a Monday: last week is over
    expect(lastFullWeek("2026-12-06")).toBe("2026-11-23"); // a Sunday: this week is not over
  });

  it("lists finished weeks newest first", () => {
    expect(finishedWeeks("2026-12-09", 3)).toEqual(["2026-11-30", "2026-11-23", "2026-11-16"]);
  });

  it("crosses month and year boundaries", () => {
    expect(lastFullWeek("2026-06-01")).toBe("2026-05-25"); // Monday June 1
    expect(lastFullWeek("2026-05-31")).toBe("2026-05-18"); // Sunday May 31
    expect(lastFullWeek("2027-01-04")).toBe("2026-12-28"); // Monday Jan 4, 2027
    expect(lastFullWeek("2027-01-03")).toBe("2026-12-21"); // Sunday Jan 3, 2027
    expect(finishedWeeks("2027-01-06", 3)).toEqual(["2026-12-28", "2026-12-21", "2026-12-14"]);
    expect(finishedWeeks("2026-03-02", 2)).toEqual(["2026-02-23", "2026-02-16"]);
  });

  it("uses the Casablanca day and hour, not the browser's or UTC's", () => {
    expect(casablancaToday(new Date(SUNDAY_2330))).toBe("2026-05-31");
    expect(casablancaHour(new Date(SUNDAY_2330))).toBe(23);
    expect(casablancaToday(new Date(MONDAY_0030))).toBe("2026-06-01");
    expect(casablancaHour(new Date(MONDAY_0030))).toBe(0);
  });

  it("reads the current time when no date is given", () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(SUNDAY_2330));
    expect(casablancaToday()).toBe("2026-05-31");
    expect(lastFullWeek(casablancaToday())).toBe("2026-05-18"); // Sunday: this week is not over
    vi.setSystemTime(new Date(MONDAY_0030));
    expect(casablancaToday()).toBe("2026-06-01");
    expect(lastFullWeek(casablancaToday())).toBe("2026-05-25"); // Monday: last week is over
  });

  it("formats calendar dates without shifting the day", () => {
    expect(formatDay("2026-11-30")).toBe("Monday, November 30, 2026");
    expect(formatWeekday("2026-12-06")).toBe("Sun");
    expect(formatWeek("2026-11-30", "2026-12-06")).toMatch(/^Nov 30\s–\sDec 6, 2026$/);
  });
});
