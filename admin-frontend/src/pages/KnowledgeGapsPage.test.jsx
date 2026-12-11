import { describe, expect, it } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { json, renderRoute, server } from "../test-utils";

const GAPS = {
  days: 30,
  grouping: "meaning",
  total: 4,
  truncated: false,
  groups: [
    {
      topic: "delivery to Agadir",
      count: 3,
      reasons: { inquiry: 1, handoff: 2, thumbs_down: 1 },
      conversations: 3,
      last_asked_at: "2026-12-08T10:00:00+00:00",
      ledger_ids: [7],
      questions: [
        { text: "delivery to Agadir?", reasons: ["inquiry", "thumbs_down"], conversation_id: 40, message_id: 1, asked_at: "2026-12-08T10:00:00+00:00" },
        { text: "shipping to Agadir, how long?", reasons: ["handoff"], conversation_id: 41, message_id: 5, asked_at: "2026-12-07T10:00:00+00:00" },
      ],
    },
    {
      topic: "refund on a gift",
      count: 1,
      reasons: { inquiry: 0, handoff: 1, thumbs_down: 0 },
      conversations: 1,
      last_asked_at: "2026-12-06T10:00:00+00:00",
      ledger_ids: [],
      questions: [{ text: "refund on a gift?", reasons: ["handoff"], conversation_id: 42, message_id: 9, asked_at: "2026-12-06T10:00:00+00:00" }],
    },
  ],
};

const URL30 = "GET /admin/knowledge-gaps?days=30";

describe("knowledge gaps", () => {
  it("is a section of the sidebar", async () => {
    server({ [URL30]: [json(200, GAPS)] });
    renderRoute("/knowledge-gaps");
    const nav = within(screen.getByRole("navigation", { name: "Sections" }));
    expect(nav.getByRole("link", { name: "Knowledge gaps" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("heading", { level: 1, name: "Knowledge gaps" })).toBeInTheDocument();
  });

  it("lists the topics, most frequent first, with why and how often", async () => {
    server({ [URL30]: [json(200, GAPS)] });
    renderRoute("/knowledge-gaps");
    const list = await screen.findByRole("list", { name: "Knowledge gaps" });
    const [first, second] = within(list).getAllByRole("listitem").filter((li) => li.parentElement === list);
    expect(screen.getByText("2 topics, 4 questions")).toBeInTheDocument();
    expect(within(first).getByRole("heading", { level: 3, name: "delivery to Agadir" })).toBeInTheDocument();
    expect(within(first).getByText("Asked 3 times")).toBeInTheDocument();
    const facts = first.querySelector(".gap__facts");
    expect(within(facts).getByText("Handed to the team ×2")).toBeInTheDocument();
    expect(within(facts).getByText("Follow-up promised")).toBeInTheDocument();
    expect(within(facts).getByText("Rated 👎")).toBeInTheDocument();
    expect(within(first).getByRole("link", { name: "Open the inquiry" })).toHaveAttribute("href", "/inquiries/7");
    expect(within(second).getByText("Asked once")).toBeInTheDocument();
    expect(within(second).queryByRole("link", { name: "Open the inquiry" })).not.toBeInTheDocument();
  });

  it("links each question to its conversation and says how many are not listed", async () => {
    server({ [URL30]: [json(200, GAPS)] });
    renderRoute("/knowledge-gaps");
    const list = await screen.findByRole("list", { name: "Knowledge gaps" });
    const first = list.firstElementChild;
    await userEvent.click(within(first).getByText("Questions"));
    const links = within(first).getAllByRole("link", { name: "Open the conversation" });
    expect(links.map((a) => a.getAttribute("href"))).toEqual(["/conversations/40", "/conversations/41"]);
    expect(within(first).getByText("shipping to Agadir, how long?")).toBeInTheDocument();
    expect(within(first).getByText("1 older question not listed.")).toBeInTheDocument();
  });

  it("changes the period", async () => {
    const api = server({ [URL30]: [json(200, GAPS)], "GET /admin/knowledge-gaps?days=7": [json(200, { ...GAPS, days: 7, total: 0, groups: [] })] });
    renderRoute("/knowledge-gaps");
    await screen.findByRole("list", { name: "Knowledge gaps" });
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Period" }), "7");
    expect(await screen.findByText("No gap in this period. The bot answered every question without help.")).toBeInTheDocument();
    expect(api.count("GET /admin/knowledge-gaps?days=7")).toBe(1);
  });

  it("says when only exact wording could be grouped, and shows a load error", async () => {
    server({ [URL30]: [json(500, { detail: "could not load the knowledge gaps" }), json(200, { ...GAPS, grouping: "exact" })] });
    renderRoute("/knowledge-gaps");
    expect(await screen.findByText(/Could not load the knowledge gaps/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText(/only questions written the same way are grouped/)).toBeInTheDocument();
  });
});
