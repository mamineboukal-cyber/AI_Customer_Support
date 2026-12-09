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
