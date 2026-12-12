// Shapes copied from app.reports (list_reports, get_report / build_weekly_report).
export const LIST_ITEM = { id: 4, week_start: "2026-11-30", week_end: "2026-12-06", created_at: "2026-12-07T09:00:00+00:00", conversations: 40, handoffs: 4, satisfaction: 0.8, top_gap: "loyalty program" };
// a report saved before the summary format: no figures until it is opened
export const OLDER_ITEM = { id: 2, week_start: "2026-11-23", week_end: "2026-11-29", created_at: "2026-12-01T09:00:00+00:00", conversations: null, handoffs: null, satisfaction: null, top_gap: null };

const TOTALS = { conversations: 40, messages: 310, handoffs: 4, errors: 1, inquiries: 9, ratings_up: 16, ratings_down: 4, satisfaction: 0.8 };
const PREVIOUS_TOTALS = { conversations: 32, messages: 250, handoffs: 6, errors: 0, inquiries: 7, ratings_up: 14, ratings_down: 6, satisfaction: 0.7 };

export const REPORT = {
  id: 4,
  version: 2,
  created_at: "2026-12-07T09:00:00+00:00",
  week_start: "2026-11-30",
  week_end: "2026-12-06",
  previous_week_start: "2026-11-23",
  time_zone: "Africa/Casablanca",
  totals: TOTALS,
  previous_totals: PREVIOUS_TOTALS,
  comparison: [
    { metric: "conversations", this_week: 40, previous_week: 32, change: 8, trend: "up", better: null },
    { metric: "handoffs", this_week: 4, previous_week: 6, change: -2, trend: "down", better: true },
    { metric: "satisfaction", this_week: 0.8, previous_week: 0.7, change: 0.1, trend: "up", better: true },
  ],
  inquiries_per_day: [
    { date: "2026-11-30", inquiries: 1 },
    { date: "2026-12-01", inquiries: 0 },
    { date: "2026-12-02", inquiries: 3 },
    { date: "2026-12-03", inquiries: 2 },
    { date: "2026-12-04", inquiries: 0 },
    { date: "2026-12-05", inquiries: 2 },
    { date: "2026-12-06", inquiries: 1 },
  ],
  top_gaps: [
    {
      topic: "loyalty program", count: 5, conversations: 4, reasons: { inquiry: 4, handoff: 1, thumbs_down: 0 },
      ledger_ids: [7], questions: ["loyalty card?", "points for my orders?"], suggestion: "answer_inquiry",
    },
    {
      topic: "warranty for a laptop bought abroad", count: 2, conversations: 2, reasons: { inquiry: 0, handoff: 0, thumbs_down: 2 },
      ledger_ids: [], questions: ["warranty for a laptop bought abroad"], suggestion: "fix_document",
    },
    {
      topic: "delivery to Dakhla", count: 1, conversations: 1, reasons: { inquiry: 0, handoff: 1, thumbs_down: 0 },
      ledger_ids: [], questions: ["delivery to Dakhla"], suggestion: "add_document",
    },
  ],
  improved: [
    { topic: "store in dubai", previous_count: 3, saved_answer: true },
    { topic: "gift wrapping", previous_count: 1, saved_answer: false },
  ],
  gaps_total: 8,
  grouping: "meaning",
};
