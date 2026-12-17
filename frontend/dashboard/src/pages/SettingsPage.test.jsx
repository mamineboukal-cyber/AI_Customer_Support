import { describe, expect, it } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { json, renderRoute, server } from "../test-utils";

const AT = "2026-12-01T09:00:00+00:00";
// The shape of GET /admin/settings, in the order of app/settings.py.
const SETTINGS = [
  { key: "bot_name", value: "Zelli", kind: "ui", max_length: 40, rule: "single_line", updated_at: AT },
  { key: "welcome_message", value: "Hi! I'm Zelli, how can I help you today?", kind: "ui", max_length: 300, rule: null, updated_at: AT },
  { key: "handoff_notice", value: "Sorry, I could not answer that.", kind: "ui", max_length: 300, rule: null, updated_at: AT },
  { key: "error_message", value: "Sorry, something went wrong.", kind: "ui", max_length: 300, rule: null, updated_at: AT },
  { key: "store_name", value: "MoroccoTech", kind: "store", max_length: 60, rule: "single_line", updated_at: AT },
  { key: "store_about", value: "An online electronics store.", kind: "store", max_length: 600, rule: "single_line", updated_at: AT },
  { key: "support_hours", value: "Monday to Friday, 09:00-18:00", kind: "store", max_length: 120, rule: "single_line", updated_at: AT },
  { key: "support_email", value: "support@moroccotech.example", kind: "store", max_length: 120, rule: "email", updated_at: AT },
];

const GET = "GET /admin/settings";
const PATCH = "PATCH /admin/settings";

function withValue(key, value) {
  return SETTINGS.map((s) => (s.key === key ? { ...s, value, updated_at: "2026-12-09T10:00:00+00:00" } : s));
}

async function openSettings() {
  const result = renderRoute("/settings");
  await screen.findByLabelText("Bot name");
  return result;
}

function counterOf(label) {
  return screen.getByLabelText(label).closest(".field").querySelector(".counter");
}

describe("settings", () => {
  it("shows the settings grouped, with labels, help and the email rule", async () => {
    server({ [GET]: [json(200, { settings: SETTINGS })] });
    renderRoute("/settings");
    expect(screen.getByText("Loading the settings…")).toBeInTheDocument();
    const ui = (await screen.findByRole("heading", { name: "Chat page texts" })).closest("section");
    const store = screen.getByRole("heading", { name: "Store facts" }).closest("section");
    expect(within(ui).getAllByRole("textbox").map((t) => t.id)).toEqual([
      "setting-bot_name",
      "setting-welcome_message",
      "setting-handoff_notice",
      "setting-error_message",
    ]);
    expect(within(store).getByLabelText("Support email")).toHaveValue("support@moroccotech.example");
    expect(within(store).getByText(/An email address\./)).toBeInTheDocument();
    expect(screen.getByLabelText("Bot name")).toHaveAccessibleDescription("Chat page: the name in the header. One line only.");
    expect(screen.getByLabelText("Welcome message")).toHaveAccessibleDescription("Chat page: the first message a customer sees.");
  });

  it("takes limits from the API, also for a key the page does not know, and none from an older server", async () => {
    const settings = [
      { key: "bot_name", value: "Zelli", kind: "ui", max_length: 12, rule: null, updated_at: AT },
      { key: "new_thing", value: "abc", kind: "ui", max_length: 7, rule: null, updated_at: AT },
      { key: "store_name", value: "Shop", kind: "store", updated_at: AT }, // no max_length
    ];
    server({ [GET]: [json(200, { settings })] });
    await openSettings();
    expect(counterOf("Bot name")).toHaveTextContent("5 / 12");
    expect(counterOf("new_thing")).toHaveTextContent("3 / 7");
    expect(screen.getByLabelText("Store name").closest(".field").querySelector(".counter")).toBeNull();
  });

  it("shows only the keys the API returns", async () => {
    server({ [GET]: [json(200, { settings: SETTINGS.filter((s) => s.kind === "ui") })] });
    await openSettings();
    expect(screen.queryByRole("heading", { name: "Store facts" })).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Store name")).not.toBeInTheDocument();
  });

  it("counts characters live against each maximum, without blocking", async () => {
    server({ [GET]: [json(200, { settings: SETTINGS })] });
    await openSettings();
    expect(counterOf("Bot name")).toHaveTextContent("5 / 40");
    expect(counterOf("About the store")).toHaveTextContent("28 / 600");
    const name = screen.getByLabelText("Bot name");
    await userEvent.clear(name);
    await userEvent.type(name, "x".repeat(41));
    expect(name).toHaveValue("x".repeat(41)); // nothing cut: the server decides
    expect(counterOf("Bot name")).toHaveTextContent("41 / 40 (over the limit)");
    expect(screen.getByRole("button", { name: "Save changes" })).toBeEnabled();
  });

  it("warns in words near the limit, and shows the latest change once per card", async () => {
    const settings = SETTINGS.map((s) =>
      s.key === "welcome_message" ? { ...s, updated_at: "2026-12-05T09:00:00+00:00" } : s,
    );
    server({ [GET]: [json(200, { settings })] });
    await openSettings();
    const name = screen.getByLabelText("Bot name");
    await userEvent.clear(name);
    await userEvent.type(name, "x".repeat(36));
    expect(counterOf("Bot name")).toHaveTextContent("36 / 40 (near the limit)");
    expect(counterOf("Bot name")).toHaveClass("counter--near");

    const ui = screen.getByRole("heading", { name: "Chat page texts" }).closest("section");
    const store = screen.getByRole("heading", { name: "Store facts" }).closest("section");
    expect(within(ui).getAllByText(/^Last changed/)).toHaveLength(1);
    expect(within(ui).getByText(/^Last changed/)).toHaveAttribute("title", expect.stringContaining("Dec 5, 2026"));
    expect(within(store).getAllByText(/^Last changed/)).toHaveLength(1);
  });

  it("previews the chat page texts as they are typed, before saving", async () => {
    const s = server({ [GET]: [json(200, { settings: SETTINGS })] });
    await openSettings();
    const preview = within(screen.getByRole("region", { name: "Preview (not saved yet)" }));
    expect(preview.getByText("Zelli")).toBeInTheDocument();
    expect(preview.getByText("Hi! I'm Zelli, how can I help you today?")).toBeInTheDocument();
    expect(preview.getByText("Handoff reply")).toBeInTheDocument();
    expect(preview.getByText("Sorry, I could not answer that.")).toBeInTheDocument();
    expect(preview.getByText("Error reply")).toBeInTheDocument();
    expect(preview.getByText("Sorry, something went wrong.")).toBeInTheDocument();
    expect(preview.queryAllByRole("textbox")).toHaveLength(0);

    await userEvent.type(screen.getByLabelText("Bot name"), " Bot");
    const welcome = screen.getByLabelText("Welcome message");
    await userEvent.clear(welcome);
    await userEvent.type(welcome, "Welcome to the shop!");
    fireEvent.change(screen.getByLabelText("Handoff notice"), { target: { value: "A person will reply soon." } });
    expect(preview.getByText("Zelli Bot")).toBeInTheDocument();
    expect(preview.getByText("Welcome to the shop!")).toBeInTheDocument();
    expect(preview.getByText("A person will reply soon.")).toBeInTheDocument();
    expect(s.count(PATCH)).toBe(0); // nothing is sent by previewing
  });

  it("enables Save only when something changed", async () => {
    server({ [GET]: [json(200, { settings: SETTINGS })] });
    await openSettings();
    const save = screen.getByRole("button", { name: "Save changes" });
    expect(save).toBeDisabled();
    expect(screen.getByText("No changes to save.")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Bot name"), "!");
    expect(save).toBeEnabled();
    expect(screen.getByText("1 setting changed, not saved yet.")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Bot name"), "{Backspace}");
    expect(save).toBeDisabled();
  });

  it("marks each changed field and counts them in the save bar", async () => {
    server({ [GET]: [json(200, { settings: SETTINGS })] });
    await openSettings();
    const row = (label) => screen.getByLabelText(label).closest(".field");
    expect(screen.queryByText("Changed")).not.toBeInTheDocument();

    await userEvent.type(screen.getByLabelText("Bot name"), "!");
    await userEvent.type(screen.getByLabelText("Support hours"), "!");
    expect(screen.getByText("2 settings changed, not saved yet.")).toBeInTheDocument();
    expect(within(row("Bot name")).getByText("Changed")).toBeInTheDocument();
    expect(within(row("Support hours")).getByText("Changed")).toBeInTheDocument();
    expect(row("Bot name")).toHaveClass("field--changed");
    expect(within(row("Store name")).queryByText("Changed")).not.toBeInTheDocument();
    expect(screen.getAllByText("Changed")).toHaveLength(2);

    // typing the saved value back is not a change
    await userEvent.type(screen.getByLabelText("Support hours"), "{Backspace}");
    expect(screen.getByText("1 setting changed, not saved yet.")).toBeInTheDocument();
    expect(row("Support hours")).not.toHaveClass("field--changed");
  });

  it("discards the changes without a request", async () => {
    const s = server({ [GET]: [json(200, { settings: SETTINGS })] });
    await openSettings();
    const discard = screen.getByRole("button", { name: "Discard changes" });
    expect(discard).toBeDisabled();

    await userEvent.type(screen.getByLabelText("Bot name"), " 2");
    const email = screen.getByLabelText("Support email");
    await userEvent.clear(email);
    await userEvent.type(email, "help@example.com");
    expect(discard).toBeEnabled();
    expect(within(screen.getByRole("region", { name: "Preview (not saved yet)" })).getByText("Zelli 2")).toBeInTheDocument();

    await userEvent.click(discard);
    expect(screen.getByLabelText("Bot name")).toHaveValue("Zelli");
    expect(email).toHaveValue("support@moroccotech.example");
    expect(screen.getByText("No changes to save.")).toBeInTheDocument();
    expect(screen.queryByText("Changed")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save changes" })).toBeDisabled();
    expect(discard).toBeDisabled();
    expect(within(screen.getByRole("region", { name: "Preview (not saved yet)" })).getByText("Zelli")).toBeInTheDocument();
    expect(s.count(PATCH)).toBe(0);
    expect(s.count(GET)).toBe(1);

    // nothing left to lose: leaving does not warn
    const unload = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(unload);
    expect(unload.defaultPrevented).toBe(false);
  });

  it("disables Discard while saving", async () => {
    let finish;
    server({
      [GET]: [json(200, { settings: SETTINGS })],
      [PATCH]: [() => new Promise((resolve) => (finish = resolve))],
    });
    await openSettings();
    await userEvent.type(screen.getByLabelText("Bot name"), "!");
    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
    expect(screen.getByRole("button", { name: "Discard changes" })).toBeDisabled();
    finish(json(200, { settings: withValue("bot_name", "Zelli!") }));
    expect(await screen.findByText("Saved: Bot name.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Discard changes" })).toBeDisabled();
  });

  it("saves only the changed keys and shows success", async () => {
    let finish;
    const s = server({
      [GET]: [json(200, { settings: SETTINGS })],
      [PATCH]: [() => new Promise((resolve) => (finish = resolve))],
    });
    await openSettings();
    const hours = screen.getByLabelText("Support hours");
    await userEvent.clear(hours);
    await userEvent.type(hours, "Every day, 10:00-20:00 ");
    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
    expect(screen.getByRole("button", { name: "Saving…" })).toBeDisabled();
    expect(hours).toBeDisabled();
    expect(s.body(PATCH)).toEqual({ support_hours: "Every day, 10:00-20:00 " });

    finish(json(200, { settings: withValue("support_hours", "Every day, 10:00-20:00") }));
    expect(await screen.findByText("Saved: Support hours.")).toBeInTheDocument();
    expect(hours).toHaveValue("Every day, 10:00-20:00"); // the server's trimmed value
    expect(screen.getByRole("button", { name: "Save changes" })).toBeDisabled();
    expect(s.count(PATCH)).toBe(1);
  });

  it("shows the server's refusal and says nothing was saved", async () => {
    server({
      [GET]: [json(200, { settings: SETTINGS })],
      [PATCH]: [json(422, { detail: "support_email: must be an email address such as support@example.com" })],
    });
    await openSettings();
    const email = screen.getByLabelText("Support email");
    await userEvent.clear(email);
    await userEvent.type(email, "not-an-email");
    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Nothing was saved: the server accepts all the changes together or none of them. support_email: must be an email address such as support@example.com",
    );
    expect(email).toHaveValue("not-an-email");
    expect(screen.getByRole("button", { name: "Save changes" })).toBeEnabled();
  });

  it("shows each refused key's reason beside its field, and clears it on edit", async () => {
    server({
      [GET]: [json(200, { settings: SETTINGS })],
      [PATCH]: [
        json(422, {
          detail: "support_email: invalid; bot_name: empty",
          errors: [
            { key: "support_email", reason: "invalid_email" },
            { key: "bot_name", reason: "something_new" },
          ],
        }),
      ],
    });
    await openSettings();
    await userEvent.type(screen.getByLabelText("Bot name"), "!");
    await userEvent.type(screen.getByLabelText("Support email"), "x");
    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("support_email: invalid; bot_name: empty");
    const email = screen.getByLabelText("Support email");
    expect(email.closest(".field")).toHaveTextContent("This is not a valid email address");
    expect(email).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByLabelText("Bot name").closest(".field")).toHaveTextContent("This value was refused.");
    expect(screen.getByLabelText("Store name").closest(".field")).not.toHaveTextContent("refused");

    await userEvent.type(email, "y");
    expect(email.closest(".field")).not.toHaveTextContent("This is not a valid email address");
    expect(screen.getByLabelText("Bot name").closest(".field")).toHaveTextContent("This value was refused.");
  });

  it("shows the load error and retries", async () => {
    server({
      [GET]: [json(500, { detail: "could not read the settings: OperationalError: down" }), json(200, { settings: SETTINGS })],
    });
    renderRoute("/settings");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Could not load the settings: could not read the settings: OperationalError: down",
    );
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByLabelText("Bot name")).toHaveValue("Zelli");
  });

  it("warns before leaving with unsaved changes", async () => {
    server({ [GET]: [json(200, { settings: SETTINGS })], "GET /admin/documents": [json(200, { documents: [] })] });
    const { router } = await openSettings();
    await userEvent.type(screen.getByLabelText("Bot name"), "!");

    const nav = within(screen.getByRole("navigation", { name: "Sections" }));
    await userEvent.click(nav.getByRole("link", { name: "Documents" }));
    const dialog = await screen.findByRole("alertdialog", { name: "Leave without saving?" });
    expect(dialog).toHaveTextContent("Your change to 1 setting will be lost.");
    await userEvent.click(within(dialog).getByRole("button", { name: "Stay" }));
    expect(router.state.location.pathname).toBe("/settings");
    expect(screen.getByLabelText("Bot name")).toHaveValue("Zelli!");

    await userEvent.click(nav.getByRole("link", { name: "Documents" }));
    await userEvent.click(within(await screen.findByRole("alertdialog")).getByRole("button", { name: "Leave" }));
    await waitFor(() => expect(router.state.location.pathname).toBe("/documents"));
  });

  it("does not warn without changes, and warns on tab close only while changed", async () => {
    server({ [GET]: [json(200, { settings: SETTINGS })], "GET /admin/documents": [json(200, { documents: [] })] });
    const { router } = await openSettings();
    const unload = () => {
      const event = new Event("beforeunload", { cancelable: true });
      window.dispatchEvent(event);
      return event.defaultPrevented;
    };
    expect(unload()).toBe(false);
    fireEvent.change(screen.getByLabelText("Bot name"), { target: { value: "Zelli 2" } });
    expect(unload()).toBe(true);
    fireEvent.change(screen.getByLabelText("Bot name"), { target: { value: "Zelli" } });
    expect(unload()).toBe(false);

    await userEvent.click(within(screen.getByRole("navigation", { name: "Sections" })).getByRole("link", { name: "Documents" }));
    await waitFor(() => expect(router.state.location.pathname).toBe("/documents"));
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
  });
});
