// Shapes copied from app.rag.admin_answers.question_detail.
export const WAITING_INQUIRY = {
  inquiry_id: 11,
  conversation_id: 40,
  visitor_id: "6f1c2a3b-0000-4000-8000-000000000001",
  status: "waiting",
  created_at: "2026-12-01T09:00:00+00:00",
  admin_answer: null,
  answered_at: null,
  delivered_at: null,
  delivered: null,
  not_delivered_reason: null,
  messages: [
    { id: 100, role: "user", text: "salam", created_at: "2026-12-01T08:59:00+00:00", triggered_inquiry: false },
    { id: 101, role: "assistant", text: "Hi! How can I help?", created_at: "2026-12-01T08:59:01+00:00", triggered_inquiry: false },
    { id: 102, role: "user", text: "do you sell ps5?", created_at: "2026-12-01T09:00:00+00:00", triggered_inquiry: true },
    { id: 103, role: "assistant", text: "I will check and come back to you.", created_at: "2026-12-01T09:00:01+00:00", triggered_inquiry: false },
  ],
};

// A newer server: the inquiry is linked to its message, messages carry reply_kind and by_admin.
export const LINKED_INQUIRY = {
  ...WAITING_INQUIRY,
  inquiry_id: 13,
  trigger_method: "link",
  messages: [
    { id: 200, role: "user", text: "hello", created_at: "2026-12-01T08:59:00+00:00", triggered_inquiry: false, reply_kind: null, by_admin: false },
    { id: 201, role: "assistant", text: "Hi! How can I help?", created_at: "2026-12-01T08:59:01+00:00", triggered_inquiry: false, reply_kind: "normal", by_admin: false },
    { id: 202, role: "user", text: "do you sell ps5?", created_at: "2026-12-01T09:00:00+00:00", triggered_inquiry: true, reply_kind: null, by_admin: false },
    { id: 203, role: "assistant", text: "Let me pass this on.", created_at: "2026-12-01T09:00:01+00:00", triggered_inquiry: false, reply_kind: "handoff", by_admin: false },
    { id: 204, role: "assistant", text: "Yes, we have it.", created_at: "2026-12-01T09:05:00+00:00", triggered_inquiry: false, reply_kind: "normal", by_admin: true },
    { id: 205, role: "assistant", text: "Sorry, something broke.", created_at: "2026-12-01T09:06:00+00:00", triggered_inquiry: false, reply_kind: "error", by_admin: false },
  ],
};

export const UNDELIVERED_INQUIRY = {
  inquiry_id: 12,
  conversation_id: 41,
  visitor_id: null,
  status: "answered",
  created_at: "2026-12-02T09:00:00+00:00",
  admin_answer: "Yes, from next week.",
  answered_at: "2026-12-03T09:00:00+00:00",
  delivered_at: null,
  delivered: false,
  not_delivered_reason: "the reply adds numbers not in the admin answer: ['5']: 'Yes, in 5 days'",
  messages: [],
};

export const QUESTION = {
  id: 7,
  topic: "do you sell ps5",
  status: "pending",
  frequency: 2,
  waiting: 1,
  first_asked: "2026-12-01T09:00:00+00:00",
  last_asked: "2026-12-02T09:00:00+00:00",
  approved_answer: null,
  reviewed_at: null,
  inquiries: [WAITING_INQUIRY, UNDELIVERED_INQUIRY],
};

export const LINKED_QUESTION = { ...QUESTION, inquiries: [LINKED_INQUIRY] };
