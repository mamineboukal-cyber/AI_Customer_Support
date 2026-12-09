import { describe, expect, it, vi } from "vitest";
import { ApiError, deleteDocument, listDocuments, uploadDocument } from "./api";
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
