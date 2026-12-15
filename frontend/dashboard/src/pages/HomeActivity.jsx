import { useEffect, useState } from "react";
import { getConversation, getVisitorConversations, listVisitors, NO_VISITOR } from "../api";
import { formatDay, formatNumber, formatWeek, formatWeekday } from "../format";

// Reports contain weekly conversation totals and daily inquiries. Match the
// stats query instead: one count per conversation with a message on a local day.
export async function conversationDays(day, zone, signal) {
  const local = new Intl.DateTimeFormat("sv-SE", { timeZone: zone });
  const dateOf = (stamp) => local.format(new Date(stamp));
  const counts = new Map();
  for (let back = 6; back >= 0; back--) {
    const date = new Date(day + "T00:00:00Z");
    date.setUTCDate(date.getUTCDate() - back);
    counts.set(date.toISOString().slice(0, 10), 0);
  }
  const [start] = counts.keys();
  const add = (date) => {
    if (counts.has(date)) counts.set(date, counts.get(date) + 1);
  };

  async function countVisitor(visitor) {
    if (!visitor.messages) return;
    const first = dateOf(visitor.first_activity);
    const last = dateOf(visitor.last_activity);
    // Most visitors have a single conversation on just one day.
    if (visitor.conversations === 1 && first === last) {
      add(last);
      return;
    }
    const { conversations } = await getVisitorConversations(visitor.id ?? NO_VISITOR);
    for (const c of conversations) {
      signal.throwIfAborted();
      if (!c.messages) continue;
      const end = dateOf(c.last_message);
      if (end < start) continue;
      const begin = dateOf(c.first_message);
      const dates = new Set([begin, end]);
      // Only interior days are ambiguous. Never fill gaps by interpolation.
      if (c.messages > 2 && [...counts.keys()].some((d) => d > begin && d < end)) {
        const { messages } = await getConversation(c.id);
        for (const message of messages) dates.add(dateOf(message.created_at));
      }
      dates.forEach(add);
    }
  }

  const seen = new Set();
  for (let offset = 0; ; offset += 100) {
    signal.throwIfAborted();
    const { visitors, total } = await listVisitors(100, offset);
    const recent = visitors.filter((v) => dateOf(v.last_activity) >= start && !seen.has(v.id));
    // Bound concurrency and stop at the first page crossing the 7-day cutoff.
    for (let i = 0; i < recent.length; i += 4) {
      signal.throwIfAborted();
      await Promise.all(recent.slice(i, i + 4).map(countVisitor));
    }
    visitors.forEach((v) => seen.add(v.id));
    if (offset + visitors.length >= total || !visitors.length || dateOf(visitors.at(-1).last_activity) < start) break;
  }
  return Array.from(counts, ([date, count]) => ({ date, count }));
}

export default function HomeActivity({ day, zone, today }) {
  const [days, setDays] = useState(null);
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    setDays(null);
    conversationDays(day, zone, signal).then(
      (result) => { if (!signal.aborted) setDays(result); },
      () => { if (!signal.aborted) setDays([]); },
    );
    return () => controller.abort();
  }, [day, zone, attempt]);

  // Use the same snapshot as the Conversations today tile.
  const series = days?.map((item) => item.date === day ? { ...item, count: today } : item);
  const max = Math.max(1, ...(series ?? []).map((item) => item.count));
  return (
    <section className="home-activity" aria-labelledby="activity-title" aria-busy={!days}>
      <header>
        <h3 id="activity-title">Conversations per day</h3>
        <span className="muted small">{series?.length ? formatWeek(series[0].date, day) : "Last 7 days"}</span>
      </header>
      {!days && <p role="status" className="muted">Loading conversations…</p>}
      {days?.length === 0 && (
        <p role="alert">Conversation history unavailable.{" "}
          <button className="btn btn--small" onClick={() => retry(attempt + 1)}>Retry</button>
        </p>
      )}
      {series?.length > 0 && (
        <ol className="home-chart" aria-label="Daily active conversations">
          {series.map(({ date, count }) => (
            <li key={date} title={formatDay(date)} aria-current={date === day ? "date" : undefined}>
              <strong>{formatNumber(count)}</strong>
              <svg width="100%" height={100 * count / max} aria-hidden="true">
                <rect width="100%" height="100%" rx="4" fill="currentColor" />
              </svg>
              <time dateTime={date}>{date === day ? "Today" : formatWeekday(date)}</time>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
