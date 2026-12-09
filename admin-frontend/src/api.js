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
import STRINGS from "./strings";

export class ApiError extends Error {
  constructor(message, status = null) {
    super(message);
    this.name = "ApiError";
    this.status = status; // the HTTP status when the server answered, else null
  }
}

// Sends the request; returns the parsed JSON body, or null for an empty body (204).
async function request(url, options) {
  let response;
  try {
    response = await fetch(url, options);
  } catch {
    throw new ApiError(STRINGS.errors.network);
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
    throw new ApiError(detail ?? STRINGS.errors.http(response.status), response.status);
  }
  if (text && data === null) throw new ApiError(STRINGS.errors.unexpected, response.status);
  return data;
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

// POST /admin/inquiries/{id}/answer {text} -> {ledger_id, delivered, total,
//   results: [{inquiry_id, conversation_id, status: delivered|not_covered|failed|skipped,
//   delivered, reply, reason}]}
export async function answerInquiry(id, text) {
  const data = await sendJson(`/admin/inquiries/${encodeURIComponent(id)}/answer`, "POST", { text });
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
