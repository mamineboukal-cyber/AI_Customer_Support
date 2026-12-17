import { render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { formatDate } from "../format";
import Timestamp from "./Timestamp";

afterEach(() => vi.restoreAllMocks());

it.each([
  [0, "Just now"], [1, "1 minute ago"], [59, "59 minutes ago"],
  [60, "1 hour ago"], [1320, "22 hours ago"], [1440, "1 day ago"],
  [4320, "3 days ago"], [10079, "6 days ago"], [10080, "Dec 7"],
])("formats an age of %i minutes", (minutes, expected) => {
  const now = new Date(2026, 11, 14, 12).getTime();
  vi.spyOn(Date, "now").mockReturnValue(now);
  expect(formatDate(new Date(now - minutes * 60000).toISOString())).toBe(expected);
});

it("preserves the exact timestamp and a full local tooltip", () => {
  const iso = new Date(2020, 11, 7, 15, 21).toISOString();
  render(<Timestamp iso={iso} />);
  const time = screen.getByText("Dec 7");
  expect(time).toHaveAttribute("datetime", iso);
  expect(time.title).toMatch(/Dec 7, 2020.*3:21/);
});

it("handles absent or invalid timestamps", () => {
  expect(formatDate(null)).toBe("—");
  expect(formatDate("invalid")).toBe("—");
});
