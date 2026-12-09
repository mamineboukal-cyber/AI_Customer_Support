import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import DocumentsPage from "./DocumentsPage";

const FAQ = { id: 1, name: "faq.md", title: "FAQ", category: null, chunks: 12, created_at: "2026-11-01T09:00:00+00:00", updated_at: "2026-12-01T10:30:00+00:00" };
const PHONES = { id: 2, name: "phones.pdf", title: "phones", category: null, chunks: 5, created_at: "2026-11-02T09:00:00+00:00", updated_at: "2026-11-20T08:00:00+00:00" };

function json(status, body) {
  return new Response(body === undefined ? null : JSON.stringify(body), { status });
}

// A fake server: `routes` maps "METHOD /path" to a list of responses served in turn
// (the last one repeats). Every call is recorded.
function server(routes) {
  const calls = [];
  const fn = vi.fn(async (url, options = {}) => {
    const key = `${options.method ?? "GET"} ${url}`;
    calls.push(key);
    const queue = routes[key];
    if (!queue) throw new Error(`unexpected request ${key}`);
    const next = queue.length > 1 ? queue.shift() : queue[0];
    return typeof next === "function" ? next() : next.clone();
  });
  vi.stubGlobal("fetch", fn);
  return { fn, calls, count: (key) => calls.filter((c) => c === key).length };
}

const pdf = (name = "phones.pdf") => new File(["%PDF-1.4 test"], name, { type: "application/pdf" });

async function renderLoaded() {
  render(<DocumentsPage />);
  await waitFor(() => expect(screen.queryByText("Loading documents…")).not.toBeInTheDocument());
}

describe("documents table", () => {
  it("shows loading, then name, chunks and last updated", async () => {
    server({ "GET /admin/documents": [json(200, { documents: [FAQ, PHONES] })] });
    render(<DocumentsPage />);
    expect(screen.getByText("Loading documents…")).toBeInTheDocument();

    const table = await screen.findByRole("table", { name: "Knowledge base documents" });
    const rows = within(table).getAllByRole("row");
    expect(rows).toHaveLength(3);
    expect(within(rows[1]).getByText("faq.md")).toBeInTheDocument();
    expect(within(rows[1]).getByText("12")).toBeInTheDocument();
    expect(within(rows[1]).getByText("Dec 1, 2026, 10:30 AM")).toBeInTheDocument();
    expect(within(rows[2]).getByText("phones.pdf")).toBeInTheDocument();
    expect(screen.getByText("2 documents")).toBeInTheDocument();
  });

  it("shows a clear empty state", async () => {
    server({ "GET /admin/documents": [json(200, { documents: [] })] });
    await renderLoaded();
    expect(screen.getByText("No documents yet")).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("shows the server's error and retries", async () => {
    const s = server({
      "GET /admin/documents": [
        json(500, { detail: "could not list the documents: OperationalError: db down" }),
        json(200, { documents: [FAQ] }),
      ],
    });
    await renderLoaded();
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Could not load the documents: could not list the documents: OperationalError: db down",
    );
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("faq.md")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(s.count("GET /admin/documents")).toBe(2);
  });
});

describe("upload", () => {
  it("uploads a chosen PDF, says it was uploaded and refreshes the table", async () => {
    const s = server({
      "GET /admin/documents": [json(200, { documents: [FAQ] }), json(200, { documents: [PHONES, FAQ] })],
      "POST /admin/upload": [json(200, { filename: "phones.pdf", status: "created", chunks: 5 })],
    });
    await renderLoaded();
    await userEvent.upload(screen.getByLabelText("choose a file"), pdf());

    expect(await screen.findByText("Uploaded phones.pdf: new document, 5 chunks.")).toBeInTheDocument();
    expect(await screen.findByText("phones.pdf", { selector: "td" })).toBeInTheDocument();
    expect(s.count("POST /admin/upload")).toBe(1);
    expect(s.count("GET /admin/documents")).toBe(2);
    const form = s.fn.mock.calls.find(([url]) => url === "/admin/upload")[1].body;
    expect(form.get("file").name).toBe("phones.pdf");
  });

  it("shows the uploading state while the request runs", async () => {
    let finish;
    server({
      "GET /admin/documents": [json(200, { documents: [] })],
      "POST /admin/upload": [() => new Promise((resolve) => (finish = resolve))],
    });
    await renderLoaded();
    await userEvent.upload(screen.getByLabelText("choose a file"), pdf());
    expect(await screen.findByText(/Uploading phones\.pdf/)).toBeInTheDocument();
    expect(screen.getByLabelText("choose a file")).toBeDisabled();
    finish(json(200, { filename: "phones.pdf", status: "updated", chunks: 6 }));
    expect(await screen.findByText("Updated phones.pdf: the document was replaced, 6 chunks.")).toBeInTheDocument();
  });

  it("says when the file was skipped because it is unchanged", async () => {
    server({
      "GET /admin/documents": [json(200, { documents: [PHONES] })],
      "POST /admin/upload": [json(200, { filename: "phones.pdf", status: "skipped", chunks: 5 })],
    });
    await renderLoaded();
    await userEvent.upload(screen.getByLabelText("choose a file"), pdf());
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Skipped phones.pdf: it is unchanged since the last upload.",
    );
  });

  it("shows the server's error text for a dropped non-PDF", async () => {
    server({
      "GET /admin/documents": [json(200, { documents: [] })],
      "POST /admin/upload": [json(415, { detail: "only PDF files are accepted (the name must end in .pdf)" })],
    });
    await renderLoaded();
    const notes = new File(["hello"], "notes.txt", { type: "text/plain" });
    fireEvent.drop(screen.getByTestId("dropzone"), { dataTransfer: { files: [notes] } });
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "notes.txt was not uploaded: only PDF files are accepted (the name must end in .pdf)",
    );
  });

  it("shows the server's error text for a file that is too large", async () => {
    server({
      "GET /admin/documents": [json(200, { documents: [] })],
      "POST /admin/upload": [json(413, { detail: "file too large: the limit is 10 MB" })],
    });
    await renderLoaded();
    await userEvent.upload(screen.getByLabelText("choose a file"), pdf("big.pdf"));
    expect(await screen.findByRole("alert")).toHaveTextContent("big.pdf was not uploaded: file too large: the limit is 10 MB");
  });

  it("refuses several dropped files without sending anything", async () => {
    const s = server({ "GET /admin/documents": [json(200, { documents: [] })] });
    await renderLoaded();
    fireEvent.drop(screen.getByTestId("dropzone"), { dataTransfer: { files: [pdf("a.pdf"), pdf("b.pdf")] } });
    expect(screen.getByRole("alert")).toHaveTextContent("Drop one file at a time.");
    expect(s.count("POST /admin/upload")).toBe(0);
  });
});

describe("delete", () => {
  it("asks for confirmation naming the document, then deletes and refreshes", async () => {
    const s = server({
      "GET /admin/documents": [json(200, { documents: [FAQ, PHONES] }), json(200, { documents: [PHONES] })],
      "DELETE /admin/documents/1": [json(204)],
    });
    await renderLoaded();
    await userEvent.click(screen.getByRole("button", { name: "Delete faq.md" }));

    const dialog = screen.getByRole("alertdialog", { name: "Delete this document?" });
    expect(dialog).toHaveTextContent("“faq.md” and its chunks will be removed");
    expect(dialog).toHaveTextContent("The processed file stays on disk");
    expect(s.count("DELETE /admin/documents/1")).toBe(0);

    await userEvent.click(within(dialog).getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument());
    expect(screen.getByText("Deleted faq.md.")).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByText("faq.md", { selector: "td" })).not.toBeInTheDocument());
    expect(s.count("DELETE /admin/documents/1")).toBe(1);
    expect(s.count("GET /admin/documents")).toBe(2);
  });

  it("cancel closes the dialog and deletes nothing", async () => {
    const s = server({ "GET /admin/documents": [json(200, { documents: [FAQ] })] });
    await renderLoaded();
    await userEvent.click(screen.getByRole("button", { name: "Delete faq.md" }));
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(screen.getByText("faq.md")).toBeInTheDocument();
    expect(s.calls).toEqual(["GET /admin/documents"]);
  });

  it("Escape also cancels", async () => {
    const s = server({ "GET /admin/documents": [json(200, { documents: [FAQ] })] });
    await renderLoaded();
    await userEvent.click(screen.getByRole("button", { name: "Delete faq.md" }));
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(s.calls).toEqual(["GET /admin/documents"]);
  });

  it("keeps the dialog open with the server's error text", async () => {
    server({
      "GET /admin/documents": [json(200, { documents: [FAQ] })],
      "DELETE /admin/documents/1": [json(404, { detail: "document 1 not found" })],
    });
    await renderLoaded();
    await userEvent.click(screen.getByRole("button", { name: "Delete faq.md" }));
    const dialog = screen.getByRole("alertdialog");
    await userEvent.click(within(dialog).getByRole("button", { name: "Delete" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("Could not delete: document 1 not found");
  });
});
