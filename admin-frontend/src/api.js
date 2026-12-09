// Every request of the admin dashboard goes through this module; components never
// call fetch themselves. The routes are in app/admin_api.py:
// - GET /admin/documents -> {documents: [{id, name, title, category, chunks, created_at, updated_at}]}
// - POST /admin/upload (form field "file") -> {filename, status: created|updated|skipped, chunks}
// - DELETE /admin/documents/{id} -> 204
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
