// Calendar weeks as the server counts them: Monday to Sunday in Africa/Casablanca.
// Dates are "YYYY-MM-DD" strings, handled at UTC midnight so no local time zone
// can shift them by a day.
export const TIME_ZONE = "Africa/Casablanca";

const DAY_MS = 24 * 60 * 60 * 1000;

function toDate(iso) {
  return new Date(`${iso}T00:00:00Z`);
}

function toIso(date) {
  return date.toISOString().slice(0, 10);
}

export function addDays(iso, days) {
  return toIso(new Date(toDate(iso).getTime() + days * DAY_MS));
}

// Today's date in Casablanca ("en-CA" formats as YYYY-MM-DD).
export function casablancaToday(now = new Date()) {
  return new Intl.DateTimeFormat("en-CA", { timeZone: TIME_ZONE }).format(now);
}

// The Monday of the last finished week, like app.reports.last_full_week.
export function lastFullWeek(today) {
  const sinceMonday = (toDate(today).getUTCDay() + 6) % 7;
  return addDays(today, -sinceMonday - 7);
}

// The Mondays of the `count` last finished weeks, newest first.
export function finishedWeeks(today, count) {
  const last = lastFullWeek(today);
  return Array.from({ length: count }, (_, k) => addDays(last, -7 * k));
}

// The hour (0-23) in Casablanca, for the greeting.
export function casablancaHour(now = new Date()) {
  const hour = new Intl.DateTimeFormat("en-GB", { timeZone: TIME_ZONE, hour: "2-digit", hour12: false }).format(now);
  return Number(hour) % 24;
}

export { toDate };
