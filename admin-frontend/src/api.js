// Every request of the admin dashboard goes through this module; components never
// call fetch themselves. The routes are in app/admin_api.py:
// - GET /admin/documents -> {documents: [{id, name, title, category, chunks, created_at, updated_at}]}
// - POST /admin/upload (form field "file") -> {filename, status: created|updated|skipped, chunks}
// - DELETE /admin/documents/{id} -> 204
// - inquiries, conversations and settings: see each group below.
// Objects from those routes are returned with the API's own field names (only
// their outer shape is checked), so what a page shows is exactly what the API sent.
// Every admin error answers {"detail": "..."}. Any failure (network, HTTP error,
// unexpected body) becomes one ApiError whose message is the server's own text
// when it sent one.
// Every request carries the admin's token (auth.js) when there is one; a 401 signs
// the admin out, so the sign-in page comes back.
import STRINGS from "./strings";
import { getToken, setToken, signOut } from "./auth";

export class ApiError extends Error {
  constructor(message, status = null, errors = [], weekStart = null) {
    super(message);
    this.weekStart = weekStart; // a refused report: the week the server names (409), else null
    this.name = "ApiError";
    this.status = status; // the HTTP status when the server answered, else null
    this.errors = errors; // a refused settings save: [{key, reason}], else empty
  }
}

// The options with the Authorization header added (unchanged without a token).
function withToken(options) {
  const token = getToken();
  if (!token) return options;
  return { ...options, headers: { ...options?.headers, Authorization: `Bearer ${token}` } };
}

// Sends the request; returns the parsed JSON body, or null for an empty body (204).
async function request(url, options) {
  let response;
  try {
    response = await fetch(url, withToken(options));
  } catch {
    throw new ApiError(STRINGS.errors.network);
  }
  if (response.status === 401) {
    signOut();
    throw new ApiError(STRINGS.login.expired, 401);
  }
  const text = await response.text().catch(() => "");
  let data = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null; // not JSON: for example the dev proxy's own error page
    }
  }
  if (!response.ok) {
    const detail = typeof data?.detail === "string" && data.detail.trim() ? data.detail : null;
    const errors = Array.isArray(data?.errors)
      ? data.errors.filter((e) => typeof e?.key === "string" && typeof e.reason === "string")
      : [];
    throw new ApiError(
      detail ?? STRINGS.errors.http(response.status),
      response.status,
      errors,
      typeof data?.week_start === "string" ? data.week_start : null,
    );
  }
  if (text && data === null) throw new ApiError(STRINGS.errors.unexpected, response.status);
  return data;
}

// POST /admin/login (form: username, password) -> {access_token, token_type: "bearer"}.
// Keeps the token for the next requests. 401: wrong name or password; 429: too many
// tries; 503: sign-in is not set up on the server (ADMIN_PASSWORD, ADMIN_SECRET_KEY).
export async function login(username, password) {
  let response;
  try {
    response = await fetch("/admin/login", {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({ username, password }).toString(),
    });
  } catch {
    throw new ApiError(STRINGS.errors.network);
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const message =
      response.status === 401
        ? STRINGS.login.wrong
        : typeof data?.detail === "string"
          ? data.detail
          : STRINGS.errors.http(response.status);
    throw new ApiError(message, response.status);
  }
  if (typeof data?.access_token !== "string") throw new ApiError(STRINGS.errors.unexpected);
  setToken(data.access_token);
}

function isDocument(d) {
  return (
    Number.isSafeInteger(d?.id) &&
    typeof d.name === "string" &&
    Number.isSafeInteger(d.chunks)
  );
}

export async function listDocuments() {
  const data = await request("/admin/documents");
  if (!Array.isArray(data?.documents)) throw new ApiError(STRINGS.errors.unexpected);
  return data.documents.filter(isDocument).map((d) => ({
    id: d.id,
    name: d.name,
    title: typeof d.title === "string" ? d.title : null,
    chunks: d.chunks,
    updatedAt: typeof d.updated_at === "string" ? d.updated_at : null,
  }));
}

const UPLOAD_STATUSES = ["created", "updated", "skipped"];

export async function uploadDocument(file) {
  const form = new FormData();
  form.append("file", file);
  // No Content-Type header: the browser sets multipart/form-data with its boundary.
  const data = await request("/admin/upload", { method: "POST", body: form });
  if (!UPLOAD_STATUSES.includes(data?.status)) throw new ApiError(STRINGS.errors.unexpected);
  return {
    filename: typeof data.filename === "string" ? data.filename : file.name,
    status: data.status,
    chunks: Number.isSafeInteger(data.chunks) ? data.chunks : 0,
  };
}

export async function deleteDocument(id) {
  await request(`/admin/documents/${encodeURIComponent(id)}`, { method: "DELETE" });
}

// Sends `body` as JSON.
function sendJson(url, method, body) {
  return request(url, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}

function unexpected() {
  return new ApiError(STRINGS.errors.unexpected);
}

// --- inquiries (app.rag.admin_answers) ---
// A question ("ledger question"): {id, topic, status: pending|reviewed|resolved|ignored,
//   frequency, waiting, first_asked, last_asked}
// Its detail adds approved_answer, reviewed_at and inquiries: [{inquiry_id,
//   conversation_id, visitor_id, status: waiting|answered|delivered, created_at,
//   admin_answer, answered_at, delivered_at, delivered, not_delivered_reason,
//   messages: [{id, role, text, created_at, triggered_inquiry}]}]

function isQuestion(q) {
  return Number.isSafeInteger(q?.id) && typeof q.topic === "string" && typeof q.status === "string";
}

// GET /admin/inquiries?status=waiting|all. The server's order: most waiting first.
export async function listInquiries(status) {
  const data = await request(`/admin/inquiries?status=${encodeURIComponent(status)}`);
  if (!Array.isArray(data?.questions)) throw unexpected();
  return data.questions.filter(isQuestion);
}

export async function getInquiry(id) {
  const data = await request(`/admin/inquiries/${encodeURIComponent(id)}`);
  if (!isQuestion(data) || !Array.isArray(data.inquiries)) throw unexpected();
  return {
    ...data,
    inquiries: data.inquiries.map((i) => ({ ...i, messages: Array.isArray(i?.messages) ? i.messages : [] })),
  };
}

// POST /admin/inquiries/{id}/answer {text, save_to_knowledge?} -> {ledger_id,
//   saved_to_knowledge, save_skipped_reason (why saving was asked but skipped, or
//   null; absent from older servers), delivered, total, results: [{inquiry_id, conversation_id,
//   status: delivered|not_covered|failed|skipped, delivered, reply, reason}]}
// save_to_knowledge is sent only when true: without it the server does exactly what
// it did before saved answers existed.
export async function answerInquiry(id, text, saveToKnowledge = false) {
  const body = saveToKnowledge ? { text, save_to_knowledge: true } : { text };
  const data = await sendJson(`/admin/inquiries/${encodeURIComponent(id)}/answer`, "POST", body);
  if (!Number.isSafeInteger(data?.delivered) || !Number.isSafeInteger(data.total) || !Array.isArray(data.results)) {
    throw unexpected();
  }
  return data;
}

// PATCH /admin/inquiries/{id} {status: ignored|pending} -> the question
export async function setInquiryStatus(id, status) {
  const data = await sendJson(`/admin/inquiries/${encodeURIComponent(id)}`, "PATCH", { status });
  if (!isQuestion(data)) throw unexpected();
  return data;
}

// POST /admin/inquiries/{id}/requeue -> {ledger_id, requeued: [inquiry ids]}
export async function requeueInquiry(id) {
  const data = await sendJson(`/admin/inquiries/${encodeURIComponent(id)}/requeue`, "POST");
  if (!Array.isArray(data?.requeued)) throw unexpected();
  return data;
}

// --- saved answers (app.rag.saved_answers): admin answers kept as knowledge ---
// A saved answer: {ledger_id, question, answer, updated_at}

function isSavedAnswer(a) {
  return Number.isSafeInteger(a?.ledger_id) && typeof a.question === "string" && typeof a.answer === "string";
}

// GET /admin/saved-answers -> {answers: [...]}, most recently saved first
export async function listSavedAnswers() {
  const data = await request("/admin/saved-answers");
  if (!Array.isArray(data?.answers)) throw unexpected();
  return data.answers.filter(isSavedAnswer);
}

// PUT /admin/saved-answers/{ledger_id} {text} -> the saved answer (embedded again)
export async function editSavedAnswer(id, text) {
  const data = await sendJson(`/admin/saved-answers/${encodeURIComponent(id)}`, "PUT", { text });
  if (!isSavedAnswer(data)) throw unexpected();
  return data;
}

// DELETE /admin/saved-answers/{ledger_id} -> 204
export async function removeSavedAnswer(id) {
  await request(`/admin/saved-answers/${encodeURIComponent(id)}`, { method: "DELETE" });
}

// --- visitors and conversations (app.admin_conversations, read-only) ---

// GET /admin/visitors?limit=&offset= -> {total, limit, offset, visitors: [{id (null for
//   the conversations without a visitor), conversations, messages, first_activity,
//   last_activity, handoffs, inquiries}]}. limit 1..100 (server default 20).
export async function listVisitors(limit, offset) {
  const query = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  const data = await request(`/admin/visitors?${query}`);
  if (!Array.isArray(data?.visitors) || !Number.isSafeInteger(data.total)) throw unexpected();
  return data;
}

// The path word for the conversations that have no visitor.
export const NO_VISITOR = "null";

// GET /admin/visitors/{id or null}/conversations -> {visitor_id, total, conversations:
//   [{id, session_id, messages, first_message, last_message, handoffs, inquiries, preview}]}
export async function getVisitorConversations(visitorId) {
  const data = await request(`/admin/visitors/${encodeURIComponent(visitorId)}/conversations`);
  if (!Array.isArray(data?.conversations)) throw unexpected();
  return data;
}

// GET /admin/conversations?mode=bot|waiting_human|human&limit=&offset= -> {total,
//   waiting_human (all of them, whatever the filter), conversations: [{id, visitor_id,
//   mode (the effective one: an expired mode reads "bot"), mode_updated_at, messages,
//   last_message_at, preview}]}. 422 for an unknown mode.
export async function listConversations(mode, limit, offset) {
  const query = new URLSearchParams({ mode, limit: String(limit), offset: String(offset) });
  const data = await request(`/admin/conversations?${query}`);
  if (!Array.isArray(data?.conversations) || !Number.isSafeInteger(data.total)) throw unexpected();
  return data;
}

// The number of conversations waiting for a human (the sidebar badge and the Home
// card). Returns null when the server has no such route (404, an older server).
export async function getWaitingCount() {
  let data;
  try {
    data = await request("/admin/conversations?mode=waiting_human&limit=1");
  } catch (e) {
    if (e.status === 404) return null;
    throw e;
  }
  if (!Number.isSafeInteger(data?.waiting_human)) throw unexpected();
  return data.waiting_human;
}

// GET /admin/conversations/{id} -> {id, session_id, visitor_id, started_at,
//   messages: [{id, role, text, created_at, reply_kind, by_admin,
//     rating ("up" | "down" | null), sources: [{kind, name, content, query, score,
//     similarity}]}] (rating and sources on newer servers only),
//   inquiries: [{inquiry_id, ledger_id, topic, status}]}
export async function getConversation(id) {
  const data = await request(`/admin/conversations/${encodeURIComponent(id)}`);
  if (!Number.isSafeInteger(data?.id) || !Array.isArray(data.messages) || !Array.isArray(data.inquiries)) {
    throw unexpected();
  }
  return data;
}

// POST /admin/conversations/{id}/messages {text} -> {message, mode: "human", previous_mode}.
//   400 {detail} for empty or over-long text, 404 for an unknown id.
export async function sendAdminMessage(id, text) {
  const data = await sendJson(`/admin/conversations/${encodeURIComponent(id)}/messages`, "POST", { text });
  if (data?.mode !== "human") throw unexpected();
  return data;
}

// POST /admin/conversations/{id}/return-to-bot -> {conversation_id, previous_mode, mode: "bot", changed}
export async function returnToBot(id) {
  const data = await sendJson(`/admin/conversations/${encodeURIComponent(id)}/return-to-bot`, "POST");
  if (data?.mode !== "bot") throw unexpected();
  return data;
}

// --- settings (app.settings) ---
// GET /admin/settings -> {settings: [{key, value, kind: ui|store, max_length, rule, updated_at}]}
//   rule is null, "single_line" or "email"
// PATCH /admin/settings {key: value, ...} -> the same list after saving. All or nothing:
//   a problem gives 422 {detail: every problem in one text, errors: [{key, reason}]}
//   and nothing is saved. The ApiError keeps the errors.

function isSetting(s) {
  return typeof s?.key === "string" && typeof s.value === "string" && typeof s.kind === "string";
}

function settingsFrom(data) {
  if (!Array.isArray(data?.settings)) throw unexpected();
  return data.settings.filter(isSetting);
}

export async function getSettings() {
  return settingsFrom(await request("/admin/settings"));
}

export async function updateSettings(changes) {
  return settingsFrom(await sendJson("/admin/settings", "PATCH", changes));
}

// --- weekly reports (app.reports) ---
// A week is Monday to Sunday in Africa/Casablanca. The model only groups the week's
// questions into themes; every number is counted by the server's code.
// GET /admin/reports -> {reports: [{id, week_start, week_end, created_at, groups, inquiries}]}
//   newest week first
// GET /admin/reports/{id} and POST /admin/reports/weekly -> {id, created_at, week_start,
//   week_end, time_zone, totals: {conversations, messages, handoffs, errors, inquiries,
//   questions, customers_waiting}, inquiries_per_day: [{date, inquiries}] (7 days),
//   groups: [{theme, questions, inquiries, customers_waiting,
//   items: [{id (ledger question), topic, inquiries}]}] ("Other" last)}

function isReport(r) {
  return (
    Number.isSafeInteger(r?.id) &&
    typeof r.week_start === "string" &&
    r.totals !== null &&
    typeof r.totals === "object" &&
    Array.isArray(r.inquiries_per_day) &&
    Array.isArray(r.groups)
  );
}

export async function listReports() {
  const data = await request("/admin/reports");
  if (!Array.isArray(data?.reports)) throw unexpected();
  return data.reports.filter((r) => Number.isSafeInteger(r?.id) && typeof r.week_start === "string");
}

export async function getReport(id) {
  const data = await request(`/admin/reports/${encodeURIComponent(id)}`);
  if (!isReport(data)) throw unexpected();
  return data;
}

// GET /admin/reports/weeks?count=N -> {weeks: [{week_start, week_end, has_report, report_id}]},
// newest first, starting at the last finished week. Returns null when the server has no
// such route (404, an older server): the caller then works the weeks out itself.
export async function listReportWeeks(count = 12) {
  let data;
  try {
    data = await request(`/admin/reports/weeks?count=${encodeURIComponent(count)}`);
  } catch (e) {
    if (e.status === 404) return null;
    throw e;
  }
  if (!Array.isArray(data?.weeks)) throw unexpected();
  return data.weeks.filter((w) => typeof w?.week_start === "string" && typeof w.week_end === "string");
}

// POST /admin/reports/weekly {week_start?: "YYYY-MM-DD" (a Monday of a finished week;
// omitted: the last finished week), replace}. Calls the model once and saves the report.
// 409: that week has a report and replace is false; 422: not a Monday or not over;
// 502: the model's grouping was unusable. Nothing is saved on those three.
export async function generateReport({ weekStart = null, replace = false } = {}) {
  const body = { replace };
  if (weekStart) body.week_start = weekStart;
  const data = await sendJson("/admin/reports/weekly", "POST", body);
  if (!isReport(data)) throw unexpected();
  return data;
}

// --- dashboard numbers (app.admin_data.stats) ---
// GET /admin/stats -> {day: "YYYY-MM-DD" (today in time_zone), time_zone,
//   waiting_inquiries (all waiting, not only today's), conversations_today,
//   handoffs_today, inquiries_today, documents (all); newer servers add messages_today,
//   errors_today, new_waiting_today, which an older server leaves out}
const STAT_KEYS = ["waiting_inquiries", "conversations_today", "handoffs_today", "inquiries_today", "documents"];

export async function getStats() {
  const data = await request("/admin/stats");
  if (typeof data?.day !== "string" || !STAT_KEYS.every((k) => Number.isSafeInteger(data[k]))) {
    throw unexpected();
  }
  return data;
}

// GET /admin/knowledge-gaps?days= -> {days, grouping ("meaning" | "exact"), total,
//   truncated, groups: [{topic, count, reasons: {inquiry, handoff, thumbs_down},
//   conversations, last_asked_at, ledger_ids, questions: [{text, reasons,
//   conversation_id, message_id, asked_at}]}]}, most frequent first.
export async function getKnowledgeGaps(days) {
  const data = await request(`/admin/knowledge-gaps?days=${encodeURIComponent(days)}`);
  if (!Array.isArray(data?.groups) || !Number.isSafeInteger(data.total)) throw unexpected();
  return data;
}
