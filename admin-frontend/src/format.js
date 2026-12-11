import STRINGS from "./strings";

const DATE = new Intl.DateTimeFormat(STRINGS.locale, { dateStyle: "medium", timeStyle: "short" });
const NUMBER = new Intl.NumberFormat(STRINGS.locale);

// An ISO time from the API as a readable date, or a dash when missing or invalid.
export function formatDate(iso) {
  const date = typeof iso === "string" && iso ? new Date(iso) : null;
  return date && !Number.isNaN(date.getTime()) ? DATE.format(date) : "—";
}

export function formatNumber(n) {
  return Number.isFinite(n) ? NUMBER.format(n) : "—";
}

const PERCENT = new Intl.NumberFormat(STRINGS.locale, { style: "percent", maximumFractionDigits: 0 });

// A whole percentage from the API (75 -> "75%"), or a dash when missing.
export function formatPercent(n) {
  return Number.isFinite(n) ? PERCENT.format(n / 100) : "—";
}

// A score with a few decimals, or nothing when missing.
export function formatScore(n, digits) {
  return Number.isFinite(n) ? n.toFixed(digits) : null;
}

// Calendar dates from the API ("YYYY-MM-DD"), shown as the same day everywhere.
const DAY_LONG = new Intl.DateTimeFormat(STRINGS.locale, { weekday: "long", day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
const DAY_SHORT = new Intl.DateTimeFormat(STRINGS.locale, { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
const WEEKDAY = new Intl.DateTimeFormat(STRINGS.locale, { weekday: "short", timeZone: "UTC" });

function calendarDate(iso) {
  const date = typeof iso === "string" && /^\d{4}-\d{2}-\d{2}$/.test(iso) ? new Date(`${iso}T00:00:00Z`) : null;
  return date && !Number.isNaN(date.getTime()) ? date : null;
}

export function formatDay(iso, style = "long") {
  const date = calendarDate(iso);
  if (!date) return iso ?? "—";
  return (style === "long" ? DAY_LONG : DAY_SHORT).format(date);
}

export function formatWeekday(iso) {
  const date = calendarDate(iso);
  return date ? WEEKDAY.format(date) : iso ?? "—";
}

// "Dec 1 – 7, 2026"
export function formatWeek(start, end) {
  const a = calendarDate(start);
  const b = calendarDate(end);
  if (!a || !b) return `${start ?? "—"} – ${end ?? "—"}`;
  return DAY_SHORT.formatRange(a, b);
}
