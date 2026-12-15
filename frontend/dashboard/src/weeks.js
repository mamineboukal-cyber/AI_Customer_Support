// Time in Africa/Casablanca, the zone the server counts days and weeks in.
export const TIME_ZONE = "Africa/Casablanca";

// The hour (0-23) in Casablanca, for the greeting.
export function casablancaHour(now = new Date()) {
  const hour = new Intl.DateTimeFormat("en-GB", { timeZone: TIME_ZONE, hour: "2-digit", hour12: false }).format(now);
  return Number(hour) % 24;
}
