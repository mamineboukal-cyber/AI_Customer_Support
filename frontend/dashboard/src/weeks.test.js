import { afterEach, describe, expect, it, vi } from "vitest";
import { casablancaHour } from "./weeks";
import { formatDay, formatWeek, formatWeekday } from "./format";

// Morocco left UTC+1 for UTC+0 on 2026-09-20 (tzdata 2026c and later), so the offset
// of a given instant depends on the tz database the runtime ships. The instants below
// are in May-June 2026, where every tz database version agrees on UTC+1.
const SUNDAY_2330 = "2026-05-31T22:30:00Z"; // Sunday May 31, 23:30 in Casablanca
const MONDAY_0030 = "2026-05-31T23:30:00Z"; // Monday June 1, 00:30 in Casablanca (still Sunday in UTC)

afterEach(() => vi.useRealTimers());

describe("weeks", () => {
  it("uses the Casablanca hour, not the browser's or UTC's", () => {
    expect(casablancaHour(new Date(SUNDAY_2330))).toBe(23);
    expect(casablancaHour(new Date(MONDAY_0030))).toBe(0);
  });

  it("reads the current time when no date is given", () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(MONDAY_0030));
    expect(casablancaHour()).toBe(0);
  });

  it("formats calendar dates without shifting the day", () => {
    expect(formatDay("2026-11-30")).toBe("Monday, November 30, 2026");
    expect(formatWeekday("2026-12-06")).toBe("Sun");
    expect(formatWeek("2026-11-30", "2026-12-06")).toMatch(/^Nov 30\s–\sDec 6, 2026$/);
  });
});
