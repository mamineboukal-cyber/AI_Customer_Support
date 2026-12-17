import STRINGS from "./strings";

const DATE = new Intl.DateTimeFormat(STRINGS.locale, { dateStyle: "medium", timeStyle: "short" });
const NUMBER = new Intl.NumberFormat(STRINGS.locale);

const SHORT_DATE = new Intl.DateTimeFormat(STRINGS.locale, { month: "short", day: "numeric" });
const RELATIVE = new Intl.RelativeTimeFormat(STRINGS.locale);

// Timestamps are local instants. Calendar ranges below stay in the report's time zone.
export function formatDate(iso, style = "short") {
  const date = typeof iso === "string" && iso ? new Date(iso) : null;
  if (!date || !Number.isFinite(date.getTime())) return "—";
  if (style === "full") return DATE.format(date);

  const minutes = Math.floor((Date.now() - date.getTime()) / 60000);
  if (minutes < 0 || minutes >= 7 * 1440) return SHORT_DATE.format(date);
  if (minutes < 1) return "Just now";
  if (minutes < 60) return RELATIVE.format(-minutes, "minute");
  if (minutes < 1440) return RELATIVE.format(-Math.floor(minutes / 60), "hour");
  return RELATIVE.format(-Math.floor(minutes / 1440), "day");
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

const MONTH_DAY = new Intl.DateTimeFormat(STRINGS.locale, { month: "short", day: "numeric", timeZone: "UTC" });

// "Dec 1 – 7, 2026", or "Dec 1 - 7" in the compact weekly list.
export function formatWeek(start, end, compact = false) {
  const a = calendarDate(start);
  const b = calendarDate(end);
  if (!a || !b) return `${start ?? "—"} – ${end ?? "—"}`;
  if (compact) {
    const last = a.getUTCMonth() === b.getUTCMonth() ? b.getUTCDate() : MONTH_DAY.format(b);
    return `${MONTH_DAY.format(a)} - ${last}`;
  }
  return DAY_SHORT.formatRange(a, b);
}
