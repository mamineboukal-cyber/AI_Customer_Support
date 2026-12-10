// Shapes copied from app.reports (list_reports, get_report / build_weekly_report).
export const LIST_ITEM = { id: 4, week_start: "2026-11-30", week_end: "2026-12-06", created_at: "2026-12-08T09:00:00+00:00", groups: 3, inquiries: 9 };
export const OLDER_ITEM = { id: 2, week_start: "2026-11-23", week_end: "2026-11-29", created_at: "2026-12-01T09:00:00+00:00", groups: 1, inquiries: 2 };

export const REPORT = {
  id: 4,
  created_at: "2026-12-08T09:00:00+00:00",
  week_start: "2026-11-30",
  week_end: "2026-12-06",
  time_zone: "Africa/Casablanca",
  totals: { conversations: 40, messages: 310, handoffs: 6, errors: 1, inquiries: 9, questions: 5, customers_waiting: 3 },
  inquiries_per_day: [
    { date: "2026-11-30", inquiries: 1 },
    { date: "2026-12-01", inquiries: 0 },
    { date: "2026-12-02", inquiries: 3 },
    { date: "2026-12-03", inquiries: 2 },
    { date: "2026-12-04", inquiries: 0 },
    { date: "2026-12-05", inquiries: 2 },
    { date: "2026-12-06", inquiries: 1 },
  ],
  groups: [
    {
      theme: "Game consoles",
      questions: 2,
      inquiries: 5,
      customers_waiting: 2,
      items: [
        { id: 7, topic: "do you sell ps5", inquiries: 4 },
        { id: 8, topic: "xbox series x price", inquiries: 1 },
      ],
    },
    { theme: "Repairs", questions: 2, inquiries: 3, customers_waiting: 1, items: [{ id: 9, topic: "do you repair laptops", inquiries: 2 }, { id: 10, topic: "screen repair", inquiries: 1 }] },
    { theme: "Other", questions: 1, inquiries: 1, customers_waiting: 0, items: [{ id: 11, topic: "can i visit the shop", inquiries: 1 }] },
  ],
};

// GET /admin/reports/weeks?count=12 on Wed Dec 9, 2026: newest first, 12 weeks.
export function weeksFixture(saved = { "2026-11-30": 4 }) {
  const weeks = [];
  for (let k = 0; k < 12; k++) {
    const start = new Date(Date.UTC(2026, 10, 30) - k * 7 * 86400000);
    const end = new Date(start.getTime() + 6 * 86400000);
    const iso = (d) => d.toISOString().slice(0, 10);
    weeks.push({ week_start: iso(start), week_end: iso(end), has_report: iso(start) in saved, report_id: saved[iso(start)] ?? null });
  }
  return { weeks };
}
