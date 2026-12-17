import { describe, expect, it } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { json, renderRoute, server } from "../test-utils";
import { formatDate } from "../format";
import { QUESTION } from "./inquiryFixtures";

const DETAIL = "GET /admin/inquiries/7";
const ANSWER = "POST /admin/inquiries/7/answer";
const LIST = "GET /admin/saved-answers";
const PUT = "PUT /admin/saved-answers/7";
const DELETE = "DELETE /admin/saved-answers/7";
const SAVE_LABEL = "Also save this answer to the knowledge base";

const RESULT = {
  ledger_id: 7,
  delivered: 1,
  total: 1,
  results: [{ inquiry_id: 11, conversation_id: 40, status: "delivered", delivered: true, reply: "Yes!", reason: null }],
};
const SAVED_TEXT = "Yes, the PS5 Slim is in stock in black.";
const RESOLVED = { ...QUESTION, status: "resolved", waiting: 0, approved_answer: SAVED_TEXT };
const PS5 = { ledger_id: 7, question: "do you sell ps5", answer: SAVED_TEXT, updated_at: "2026-12-09T10:00:00+00:00" };
const WRAP = { ledger_id: 9, question: "gift wrapping", answer: "Yes, free of charge.", updated_at: "2026-12-08T10:00:00+00:00" };

async function typeAnswer(text = "Yes, in black.") {
  renderRoute("/inquiries/7");
  await userEvent.type(await screen.findByLabelText("Your answer"), text);
}

async function openSendDialog() {
  await userEvent.click(screen.getByRole("button", { name: "Send…" }));
  return screen.getByRole("alertdialog", { name: "Send this answer?" });
}

describe("answer form: save to the knowledge base", () => {
  it("is unticked by default, explains itself, and the request is unchanged when unticked", async () => {
    const s = server({ [DETAIL]: [json(200, QUESTION)], [ANSWER]: [json(200, { ...RESULT, saved_to_knowledge: false })] });
    await typeAnswer();
    const box = screen.getByRole("checkbox", { name: SAVE_LABEL });
    expect(box).not.toBeChecked();
    expect(box).toHaveAccessibleDescription(/ALL future customers who ask something similar/);
    expect(box).toHaveAccessibleDescription(/free of personal data/);
    expect(box).toHaveAccessibleDescription(/facts that expire/);

    const dialog = await openSendDialog();
    expect(dialog).toHaveTextContent("It will not be saved to the knowledge base");
    await userEvent.click(within(dialog).getByRole("button", { name: "Send to 1 customer" }));

    expect(await screen.findByText("Delivered to 1 of 1 waiting customer.")).toBeInTheDocument();
    expect(s.body(ANSWER)).toEqual({ text: "Yes, in black." });
    expect(screen.queryByText(/^Saved to the knowledge base/)).not.toBeInTheDocument();
  });

  it("when ticked: the dialog says so, the request asks for it, and the result says it was saved", async () => {
    const s = server({
      [DETAIL]: [json(200, QUESTION), json(200, RESOLVED)],
      [ANSWER]: [json(200, { ...RESULT, saved_to_knowledge: true })],
    });
    await typeAnswer();
    await userEvent.click(screen.getByRole("checkbox", { name: SAVE_LABEL }));
    expect(screen.getByText("14 / 600")).toBeInTheDocument();

    const dialog = await openSendDialog();
    expect(dialog).toHaveTextContent(
      "It will also be saved to the knowledge base: the bot will use it for all future customers who ask something similar.",
    );
    await userEvent.click(within(dialog).getByRole("button", { name: "Send to 1 customer" }));

    expect(await screen.findByText(/^Saved to the knowledge base: the bot will use this answer/)).toBeInTheDocument();
    expect(s.body(ANSWER)).toEqual({ text: "Yes, in black.", save_to_knowledge: true });
    // reloaded: the question is resolved and shows the saved text
    await waitFor(() => expect(s.count(DETAIL)).toBe(2));
    expect(await screen.findByText(SAVED_TEXT)).toBeInTheDocument();
  });

  it("when saving was skipped, the result says so and why, and never claims it was saved", async () => {
    const reason = "the admin answer does not cover the question (no customer's reply could use it)";
    server({
      [DETAIL]: [json(200, QUESTION)],
      [ANSWER]: [json(200, {
        ...RESULT, delivered: 0, saved_to_knowledge: false, save_skipped_reason: reason,
        results: [{ ...RESULT.results[0], status: "not_covered", delivered: false, reply: null,
                    reason: "the admin answer does not cover the question" }],
      })],
    });
    await typeAnswer();
    await userEvent.click(screen.getByRole("checkbox", { name: SAVE_LABEL }));
    await userEvent.click(within(await openSendDialog()).getByRole("button", { name: "Send to 1 customer" }));

    const notice = await screen.findByText(`Not saved to the knowledge base: ${reason}.`);
    expect(notice.closest(".notice")).toHaveClass("notice--info");
    expect(screen.queryByText(/^Saved to the knowledge base/)).not.toBeInTheDocument();
    expect(screen.getByText("Not covered")).toBeInTheDocument();
  });

  it("an older server without save_skipped_reason shows no skipped notice", async () => {
    server({ [DETAIL]: [json(200, QUESTION)], [ANSWER]: [json(200, { ...RESULT, saved_to_knowledge: false })] });
    await typeAnswer();
    await userEvent.click(within(await openSendDialog()).getByRole("button", { name: "Send to 1 customer" }));
    expect(await screen.findByText("Delivered to 1 of 1 waiting customer.")).toBeInTheDocument();
    expect(screen.queryByText(/Not saved to the knowledge base/)).not.toBeInTheDocument();
  });

  it("is disabled while sending", async () => {
    let finish;
    server({
      [DETAIL]: [json(200, QUESTION)],
      [ANSWER]: [() => new Promise((resolve) => (finish = resolve))],
    });
    await typeAnswer();
    await userEvent.click(screen.getByRole("checkbox", { name: SAVE_LABEL }));
    await userEvent.click(within(await openSendDialog()).getByRole("button", { name: "Send to 1 customer" }));
    expect(screen.getByRole("checkbox", { name: SAVE_LABEL })).toBeDisabled();
    finish(json(200, { ...RESULT, saved_to_knowledge: true }));
    expect(await screen.findByText(/^Saved to the knowledge base/)).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: SAVE_LABEL })).not.toBeChecked();
  });

  it("shows the server's refusal as is, never claims it was saved, and keeps the text and the tick", async () => {
    const long = "x".repeat(601);
    server({
      [DETAIL]: [json(200, QUESTION)],
      [ANSWER]: [json(400, { detail: "the answer is 601 characters: the limit for a saved answer is 600" })],
    });
    renderRoute("/inquiries/7");
    const field = await screen.findByLabelText("Your answer");
    await userEvent.click(field);
    await userEvent.paste(long);
    await userEvent.click(screen.getByRole("checkbox", { name: SAVE_LABEL }));
    expect(screen.getByText("601 / 600 (over the limit)")).toBeInTheDocument();

    await userEvent.click(within(await openSendDialog()).getByRole("button", { name: "Send to 1 customer" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The answer was not sent: the answer is 601 characters: the limit for a saved answer is 600",
    );
    expect(screen.queryByText(/^Saved to the knowledge base/)).not.toBeInTheDocument();
    expect(screen.getByLabelText("Your answer")).toHaveValue(long);
    expect(screen.getByRole("checkbox", { name: SAVE_LABEL })).toBeChecked();
  });
});

describe("approved answer on the question page", () => {
  it("shows the saved text with Edit and Remove, and None yet without one", async () => {
    server({ [DETAIL]: [json(200, RESOLVED)] });
    renderRoute("/inquiries/7");
    expect(await screen.findByText(SAVED_TEXT)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Edit" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Remove" })).toBeInTheDocument();
  });

  it("has no Edit or Remove without a saved answer", async () => {
    server({ [DETAIL]: [json(200, QUESTION)] });
    renderRoute("/inquiries/7");
    expect(await screen.findByText("None yet")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Edit" })).not.toBeInTheDocument();
  });

  it("edits after its own confirmation, then reloads", async () => {
    const s = server({
      [DETAIL]: [json(200, RESOLVED), json(200, { ...RESOLVED, approved_answer: "Yes, in black and white." })],
      [PUT]: [json(200, { ...PS5, answer: "Yes, in black and white." })],
    });
    renderRoute("/inquiries/7");
    await userEvent.click(await screen.findByRole("button", { name: "Edit" }));
    const dialog = screen.getByRole("alertdialog", { name: "Edit the saved answer?" });
    expect(dialog).toHaveTextContent("Question: do you sell ps5");
    expect(dialog).toHaveTextContent("all future customers who ask something similar");
    const field = within(dialog).getByLabelText("Saved answer");
    expect(field).toHaveValue(SAVED_TEXT);

    await userEvent.clear(field);
    expect(within(dialog).getByRole("button", { name: "Save the new text" })).toBeDisabled();
    await userEvent.type(field, "Yes, in black and white.");
    expect(s.count(PUT)).toBe(0);
    await userEvent.click(within(dialog).getByRole("button", { name: "Save the new text" }));

    expect(await screen.findByText("The saved answer was updated.")).toBeInTheDocument();
    expect(s.body(PUT)).toEqual({ text: "Yes, in black and white." });
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(await screen.findByText("Yes, in black and white.")).toBeInTheDocument();
    expect(s.count(DETAIL)).toBe(2);
  });

  it("shows the server's error inside the edit dialog and keeps it open", async () => {
    server({
      [DETAIL]: [json(200, RESOLVED)],
      [PUT]: [json(404, { detail: "ledger question 7 has no saved answer" })],
    });
    renderRoute("/inquiries/7");
    await userEvent.click(await screen.findByRole("button", { name: "Edit" }));
    const dialog = screen.getByRole("alertdialog", { name: "Edit the saved answer?" });
    await userEvent.type(within(dialog).getByLabelText("Saved answer"), "!");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save the new text" }));

    expect(await within(dialog).findByRole("alert")).toHaveTextContent("Not saved: ledger question 7 has no saved answer");
    expect(screen.getByRole("alertdialog", { name: "Edit the saved answer?" })).toBeInTheDocument();
  });

  it("removes after its own confirmation; Cancel removes nothing", async () => {
    const s = server({
      [DETAIL]: [json(200, RESOLVED), json(200, { ...RESOLVED, status: "reviewed", approved_answer: null })],
      [DELETE]: [json(204)],
    });
    renderRoute("/inquiries/7");
    await userEvent.click(await screen.findByRole("button", { name: "Remove" }));
    let dialog = screen.getByRole("alertdialog", { name: "Remove this saved answer?" });
    expect(dialog).toHaveTextContent("The bot will stop using the answer to “do you sell ps5”");
    await userEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(s.count(DELETE)).toBe(0);

    await userEvent.click(screen.getByRole("button", { name: "Remove" }));
    dialog = screen.getByRole("alertdialog", { name: "Remove this saved answer?" });
    await userEvent.click(within(dialog).getByRole("button", { name: "Remove" }));

    expect(await screen.findByText("The saved answer was removed.")).toBeInTheDocument();
    expect(s.count(DELETE)).toBe(1);
    expect(await screen.findByText("None yet")).toBeInTheDocument();
  });

  it("shows the server's error inside the remove dialog", async () => {
    server({
      [DETAIL]: [json(200, RESOLVED)],
      [DELETE]: [json(500, { detail: "could not remove the saved answer: OperationalError: db down" })],
    });
    renderRoute("/inquiries/7");
    await userEvent.click(await screen.findByRole("button", { name: "Remove" }));
    const dialog = screen.getByRole("alertdialog", { name: "Remove this saved answer?" });
    await userEvent.click(within(dialog).getByRole("button", { name: "Remove" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      "Not removed: could not remove the saved answer: OperationalError: db down",
    );
  });
});

describe("saved answers on the Documents page", () => {
  const documents = { "GET /admin/documents": [json(200, { documents: [] })] };

  it("shows both knowledge sources at the same level with matching date and action columns", async () => {
    server({
      "GET /admin/documents": [json(200, { documents: [
        { id: 1, name: "faq.md", chunks: 2, updated_at: PS5.updated_at },
      ] })],
      [LIST]: [json(200, { answers: [PS5, WRAP] })],
    });
    renderRoute("/documents");
    const table = await screen.findByRole("table", { name: "Saved answers" });
    const files = await screen.findByRole("table", { name: "Knowledge base documents" });
    for (const list of [files, table]) {
      expect(list.closest("section").querySelector("h2")).toHaveTextContent(list.getAttribute("aria-label"));
      expect(within(list).getAllByRole("columnheader").slice(-2).map((h) => h.textContent))
        .toEqual(["Last updated", "Actions"]);
    }
    expect(files.querySelector("time").title).toBe(table.querySelector("time").title);
    const rows = within(table).getAllByRole("row");
    expect(rows).toHaveLength(3);
    expect(within(rows[1]).getByRole("link", { name: "do you sell ps5" })).toHaveAttribute("href", "/inquiries/7");
    expect(within(rows[1]).getByText(SAVED_TEXT)).toBeInTheDocument();
    expect(within(rows[1]).getByText(formatDate("2026-12-09T10:00:00Z"))).toBeInTheDocument();
    expect(within(rows[2]).getByText("gift wrapping")).toBeInTheDocument();
    expect(screen.getByText("2 saved answers")).toBeInTheDocument();
    expect(screen.getByText(/The bot finds them like the documents/)).toBeInTheDocument();
  });

  it("explains what it is when there is none", async () => {
    server({ ...documents, [LIST]: [json(200, { answers: [] })] });
    renderRoute("/documents");
    expect(await screen.findByRole("heading", { name: "No saved answers yet" })).toBeInTheDocument();
    expect(screen.getByText(/tick “Also save this answer to the knowledge base”/)).toBeInTheDocument();
    expect(screen.queryByRole("table", { name: "Saved answers" })).not.toBeInTheDocument();
  });

  it("edits and removes from the table, then reloads the list", async () => {
    const s = server({
      ...documents,
      [LIST]: [
        json(200, { answers: [PS5, WRAP] }),
        json(200, { answers: [{ ...PS5, answer: "Sold out." }, WRAP] }),
        json(200, { answers: [WRAP] }),
      ],
      [PUT]: [json(200, { ...PS5, answer: "Sold out." })],
      [DELETE]: [json(204)],
    });
    renderRoute("/documents");
    await userEvent.click(await screen.findByRole("button", { name: "Edit the saved answer to “do you sell ps5”" }));
    let dialog = screen.getByRole("alertdialog", { name: "Edit the saved answer?" });
    const field = within(dialog).getByLabelText("Saved answer");
    await userEvent.clear(field);
    await userEvent.type(field, "Sold out.");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save the new text" }));
    expect(await screen.findByText("Sold out.")).toBeInTheDocument();
    expect(s.body(PUT)).toEqual({ text: "Sold out." });

    await userEvent.click(screen.getByRole("button", { name: "Remove the saved answer to “do you sell ps5”" }));
    dialog = screen.getByRole("alertdialog", { name: "Remove this saved answer?" });
    await userEvent.click(within(dialog).getByRole("button", { name: "Remove" }));
    expect(await screen.findByText("The saved answer was removed.")).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByText("do you sell ps5")).not.toBeInTheDocument());
    expect(screen.getByText("1 saved answer")).toBeInTheDocument();
    expect(s.count(LIST)).toBe(3);
  });

  it("shows the load error as the server sent it, with Retry", async () => {
    server({
      ...documents,
      [LIST]: [
        json(500, { detail: "could not list the saved answers: OperationalError: db down" }),
        json(200, { answers: [WRAP] }),
      ],
    });
    renderRoute("/documents");
    expect(await screen.findByText(
      "Could not load the saved answers: could not list the saved answers: OperationalError: db down",
    )).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("gift wrapping")).toBeInTheDocument();
  });
});
