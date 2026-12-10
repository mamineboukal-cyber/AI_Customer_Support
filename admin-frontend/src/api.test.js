import { describe, expect, it, vi } from "vitest";
import {
  ApiError,
  answerInquiry,
  deleteDocument,
  generateReport,
  getConversation,
  getInquiry,
  getReport,
  getSettings,
  getStats,
  getVisitorConversations,
  listDocuments,
  listInquiries,
  listReports,
  listVisitors,
  requeueInquiry,
  setInquiryStatus,
  updateSettings,
  uploadDocument,
} from "./api";
import STRINGS from "./strings";

function mockFetch(status, body) {
  const text = body === undefined ? "" : typeof body === "string" ? body : JSON.stringify(body);
  const fn = vi.fn().mockResolvedValue(new Response(text || null, { status }));
  vi.stubGlobal("fetch", fn);
  return fn;
}

describe("listDocuments", () => {
  it("returns the documents and skips malformed ones", async () => {
    const fetch = mockFetch(200, {
      documents: [
        { id: 1, name: "faq.md", title: "FAQ", chunks: 12, updated_at: "2026-12-01T10:00:00+00:00" },
        { id: "x", name: "broken" },
      ],
    });
    const docs = await listDocuments();
    expect(fetch).toHaveBeenCalledWith("/admin/documents", undefined);
    expect(docs).toEqual([
      { id: 1, name: "faq.md", title: "FAQ", chunks: 12, updatedAt: "2026-12-01T10:00:00+00:00" },
    ]);
  });

  it("uses the server's detail text for an error", async () => {
    mockFetch(500, { detail: "could not list the documents: OperationalError: down" });
    await expect(listDocuments()).rejects.toThrow("could not list the documents: OperationalError: down");
  });

  it("falls back to the HTTP status when the body is not JSON", async () => {
    mockFetch(502, "<html>Bad gateway</html>");
    await expect(listDocuments()).rejects.toMatchObject({ message: STRINGS.errors.http(502), status: 502 });
  });

  it("turns a network failure into an ApiError", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    const error = await listDocuments().catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error.message).toBe(STRINGS.errors.network);
    expect(error.status).toBeNull();
  });
});

describe("uploadDocument", () => {
  it("posts the file in a form field named file", async () => {
    const fetch = mockFetch(200, { filename: "a.pdf", status: "created", chunks: 4 });
    const file = new File(["%PDF-1.4"], "a.pdf", { type: "application/pdf" });
    expect(await uploadDocument(file)).toEqual({ filename: "a.pdf", status: "created", chunks: 4 });
    const [url, options] = fetch.mock.calls[0];
    expect(url).toBe("/admin/upload");
    expect(options.method).toBe("POST");
    expect(options.body.get("file")).toBeInstanceOf(File);
  });

  it("rejects an unknown status", async () => {
    mockFetch(200, { filename: "a.pdf", status: "weird", chunks: 1 });
    await expect(uploadDocument(new File(["x"], "a.pdf"))).rejects.toThrow(STRINGS.errors.unexpected);
  });
});

describe("deleteDocument", () => {
  it("sends DELETE and accepts an empty 204", async () => {
    const fetch = mockFetch(204);
    await expect(deleteDocument(7)).resolves.toBeUndefined();
    expect(fetch).toHaveBeenCalledWith("/admin/documents/7", { method: "DELETE" });
  });

  it("uses the server's 404 text", async () => {
    mockFetch(404, { detail: "document 7 not found" });
    await expect(deleteDocument(7)).rejects.toMatchObject({ message: "document 7 not found", status: 404 });
  });
});

describe("inquiries", () => {
  const Q = { id: 3, topic: "do you sell ps5", status: "pending", frequency: 2, waiting: 2, first_asked: "2026-12-01T10:00:00+00:00", last_asked: "2026-12-02T10:00:00+00:00" };

  it("lists with the status filter and keeps the API's fields", async () => {
    const fetch = mockFetch(200, { status: "all", questions: [Q, { id: "bad" }] });
    expect(await listInquiries("all")).toEqual([Q]);
    expect(fetch).toHaveBeenCalledWith("/admin/inquiries?status=all", undefined);
  });

  it("reads one question with its inquiries", async () => {
    mockFetch(200, { ...Q, approved_answer: null, reviewed_at: null, inquiries: [{ inquiry_id: 9, messages: [] }] });
    const q = await getInquiry(3);
    expect(q.topic).toBe("do you sell ps5");
    expect(q.inquiries[0].inquiry_id).toBe(9);
  });

  it("posts the answer as JSON", async () => {
    const fetch = mockFetch(200, { ledger_id: 3, delivered: 1, total: 2, results: [] });
    await answerInquiry(3, "Yes, from Monday.");
    const [url, options] = fetch.mock.calls[0];
    expect(url).toBe("/admin/inquiries/3/answer");
    expect(options.method).toBe("POST");
    expect(options.headers["Content-Type"]).toBe("application/json");
    expect(JSON.parse(options.body)).toEqual({ text: "Yes, from Monday." });
  });

  it("keeps the server's rejection text", async () => {
    mockFetch(409, { detail: "no waiting inquiries for ledger question 3" });
    await expect(answerInquiry(3, "x")).rejects.toMatchObject({
      message: "no waiting inquiries for ledger question 3",
      status: 409,
    });
  });

  it("changes the status with PATCH and requeues with POST", async () => {
    let fetch = mockFetch(200, { ...Q, status: "ignored" });
    expect((await setInquiryStatus(3, "ignored")).status).toBe("ignored");
    expect(fetch.mock.calls[0][1].method).toBe("PATCH");
    expect(JSON.parse(fetch.mock.calls[0][1].body)).toEqual({ status: "ignored" });

    fetch = mockFetch(200, { ledger_id: 3, requeued: [4, 5] });
    expect((await requeueInquiry(3)).requeued).toEqual([4, 5]);
    expect(fetch.mock.calls[0][0]).toBe("/admin/inquiries/3/requeue");
  });
});

describe("conversations", () => {
  it("lists visitors with limit and offset", async () => {
    const fetch = mockFetch(200, { total: 1, limit: 20, offset: 40, visitors: [{ id: null, conversations: 2 }] });
    expect((await listVisitors(20, 40)).visitors[0].id).toBeNull();
    expect(fetch).toHaveBeenCalledWith("/admin/visitors?limit=20&offset=40", undefined);
  });

  it("reads the conversations of the no-visitor group with the word null", async () => {
    const fetch = mockFetch(200, { visitor_id: null, total: 0, conversations: [] });
    await getVisitorConversations("null");
    expect(fetch).toHaveBeenCalledWith("/admin/visitors/null/conversations", undefined);
  });

  it("reads one conversation and keeps the 404 text", async () => {
    mockFetch(200, { id: 5, session_id: "s", visitor_id: null, started_at: null, messages: [], inquiries: [] });
    expect((await getConversation(5)).id).toBe(5);
    mockFetch(404, { detail: "conversation 5 not found" });
    await expect(getConversation(5)).rejects.toThrow("conversation 5 not found");
  });
});

describe("settings", () => {
  const S = { key: "bot_name", value: "Zelli", kind: "ui", updated_at: "2026-12-01T09:00:00+00:00" };

  it("reads the settings list", async () => {
    mockFetch(200, { settings: [S, { key: 3 }] });
    expect(await getSettings()).toEqual([S]);
  });

  it("sends only the given keys with PATCH and keeps the 422 text", async () => {
    const fetch = mockFetch(200, { settings: [S] });
    await updateSettings({ bot_name: "Zelli" });
    expect(fetch.mock.calls[0][0]).toBe("/admin/settings");
    expect(fetch.mock.calls[0][1].method).toBe("PATCH");
    expect(JSON.parse(fetch.mock.calls[0][1].body)).toEqual({ bot_name: "Zelli" });

    mockFetch(422, { detail: "bot_name: must not be empty" });
    await expect(updateSettings({ bot_name: "" })).rejects.toMatchObject({ message: "bot_name: must not be empty", status: 422, errors: [] });
  });

  it("keeps the per-key errors of a 422, dropping malformed entries", async () => {
    mockFetch(422, { detail: "x", errors: [{ key: "bot_name", reason: "empty" }, { key: 1 }, "no"] });
    await expect(updateSettings({ bot_name: "" })).rejects.toMatchObject({ errors: [{ key: "bot_name", reason: "empty" }] });
  });
});

describe("reports", () => {
  const REPORT = { id: 4, created_at: "2026-12-08T09:00:00+00:00", week_start: "2026-11-30", week_end: "2026-12-06", time_zone: "Africa/Casablanca", totals: {}, inquiries_per_day: [], groups: [] };

  it("lists the reports and reads one", async () => {
    mockFetch(200, { reports: [{ id: 4, week_start: "2026-11-30", week_end: "2026-12-06", created_at: "x", groups: 2, inquiries: 5 }, { id: "x" }] });
    expect(await listReports()).toHaveLength(1);
    const fetch = mockFetch(200, REPORT);
    expect((await getReport(4)).week_start).toBe("2026-11-30");
    expect(fetch).toHaveBeenCalledWith("/admin/reports/4", undefined);
  });

  it("generates with the API's body: week_start only when chosen, replace always", async () => {
    let fetch = mockFetch(200, REPORT);
    await generateReport();
    expect(fetch.mock.calls[0][0]).toBe("/admin/reports/weekly");
    expect(JSON.parse(fetch.mock.calls[0][1].body)).toEqual({ replace: false });

    fetch = mockFetch(200, REPORT);
    await generateReport({ weekStart: "2026-11-23", replace: true });
    expect(JSON.parse(fetch.mock.calls[0][1].body)).toEqual({ week_start: "2026-11-23", replace: true });
  });

  it("keeps the 409 text and status", async () => {
    mockFetch(409, { detail: "a report for the week of 2026-11-30 already exists" });
    await expect(generateReport()).rejects.toMatchObject({ status: 409, message: "a report for the week of 2026-11-30 already exists" });
  });
});

describe("stats", () => {
  it("reads the stats and checks the numbers", async () => {
    const STATS = { day: "2026-12-09", time_zone: "Africa/Casablanca", waiting_inquiries: 3, conversations_today: 8, handoffs_today: 1, inquiries_today: 2, documents: 12 };
    mockFetch(200, STATS);
    expect(await getStats()).toEqual(STATS);
    mockFetch(200, { ...STATS, documents: "12" });
    await expect(getStats()).rejects.toThrow(STRINGS.errors.unexpected);
  });
});
