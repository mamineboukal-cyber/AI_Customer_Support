import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { json, renderRoute, server } from "../test-utils";
import { STATS } from "./homeFixtures";

const SOURCES = [
  { kind: "document", name: "Shipping policy", content: "Delivery to Tangier takes 2 to 3 business days.", query: "delivery Tangier", score: 0.0325, similarity: 0.741 },
  { kind: "product", name: "Mechanical Keyboard K1 (K1)", content: "K1: 699 MAD, 8 in stock", query: "K1", score: null, similarity: null },
];

const DETAIL = {
  id: 40,
  session_id: "a1b2c3d4-0000-4000-8000-0000000000aa",
  visitor_id: null,
  started_at: "2026-12-01T08:59:00+00:00",
  messages: [
    { id: 1, role: "user", text: "Delivery to Tangier?", created_at: "2026-12-01T09:00:00+00:00", reply_kind: null, by_admin: false, rating: null, sources: [] },
    { id: 2, role: "assistant", text: "2 to 3 business days.", created_at: "2026-12-01T09:00:02+00:00", reply_kind: "normal", by_admin: false, rating: "up", sources: SOURCES },
    { id: 3, role: "user", text: "and Agadir?", created_at: "2026-12-01T09:01:00+00:00", reply_kind: null, by_admin: false, rating: null, sources: [] },
    { id: 4, role: "assistant", text: "Sorry, I could not answer that.", created_at: "2026-12-01T09:01:02+00:00", reply_kind: "handoff", by_admin: false, rating: "down", sources: [] },
  ],
  inquiries: [],
};

function items() {
  const heading = screen.getByRole("heading", { name: "Messages (4)" });
  return [...heading.closest("section").querySelectorAll(".messages > li")];
}

describe("a bot reply's sources and rating", () => {
  it("shows the customer's rating on each rated reply", async () => {
    server({ "GET /admin/conversations/40": [json(200, DETAIL)] });
    renderRoute("/conversations/40");
    await screen.findByRole("heading", { name: "Messages (4)" });
    const [first, liked, , disliked] = items();
    expect(within(liked).getByText("Liked")).toHaveAttribute("title", "The customer rated this reply useful.");
    expect(within(disliked).getByText("Disliked")).toBeInTheDocument();
    expect(within(first).queryByText(/Liked|Disliked/)).not.toBeInTheDocument();
  });

  it("folds the sources under the reply, with their kind, search and scores", async () => {
    server({ "GET /admin/conversations/40": [json(200, DETAIL)] });
    renderRoute("/conversations/40");
    await screen.findByRole("heading", { name: "Messages (4)" });
    await userEvent.click(await screen.findByRole("button", { name: "Context" }));
    const context = screen.getByRole("dialog", { name: "Conversation context" });
    expect(within(context).getByText("2 sources")).toBeInTheDocument();
    expect(within(context).getByText("No sources recorded")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Close context" }));
    const [, liked, , disliked] = items();
    const summary = within(liked).getByText("2 sources");
    const details = summary.closest("details");
    expect(details.open).toBe(false);
    await userEvent.click(summary);
    expect(details.open).toBe(true);

    const [doc, product] = within(within(liked).getByRole("list", { name: "What the bot found before replying" })).getAllByRole("listitem");
    expect(within(doc).getByText("Document")).toBeInTheDocument();
    expect(within(doc).getByText("Shipping policy")).toBeInTheDocument();
    expect(within(doc).getByText("Similarity 0.74")).toBeInTheDocument();
    expect(within(doc).getByText("Rank score 0.0325")).toBeInTheDocument();
    expect(within(doc).getByText("Searched for: delivery Tangier")).toBeInTheDocument();
    expect(within(doc).getByText(/takes 2 to 3 business days/)).toBeInTheDocument();
    expect(within(product).getByText("Product")).toBeInTheDocument();
    expect(within(product).queryByText(/Similarity|Rank score/)).not.toBeInTheDocument();
    // a reply without sources shows no fold
    expect(disliked.querySelector("details")).toBeNull();
  });

  it("shows nothing new for an older server's messages", async () => {
    const old = { ...DETAIL, messages: DETAIL.messages.map(({ rating, sources, ...m }) => m) };
    server({ "GET /admin/conversations/40": [json(200, old)] });
    renderRoute("/conversations/40");
    await screen.findByRole("heading", { name: "Messages (4)" });
    expect(document.querySelector(".sources")).toBeNull();
    expect(screen.queryByText(/Liked|Disliked/)).not.toBeInTheDocument();
  });
});

describe("the satisfaction card on Home", () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-12-09T18:00:00Z"));
  });
  afterEach(() => vi.useRealTimers());

  function home(stats) {
    server({
      "GET /admin/stats": [json(200, stats)],
      "GET /admin/inquiries?status=waiting": [json(200, { status: "waiting", questions: [] })],
      "GET /admin/reports": [json(200, { reports: [] })],
      "GET /admin/conversations?mode=waiting_human&limit=1": [json(404, { detail: "Not Found" })],
    });
    renderRoute("/");
  }

  function card(label) {
    return screen.getByText(label).closest(".stat");
  }

  it("shows the share of thumbs up over the last 30 days", async () => {
    home({ ...STATS, satisfaction_days: 30, ratings_up: 3, ratings_down: 1, satisfaction_rate: 75 });
    await screen.findByText("Customer satisfaction");
    expect(card("Customer satisfaction").querySelector(".stat__value").textContent).toBe("75%");
    expect(within(card("Customer satisfaction")).getByText("3 helpful and 1 unhelpful in the last 30 days")).toBeInTheDocument();
  });

  it("shows a dash when nobody rated", async () => {
    home({ ...STATS, satisfaction_days: 30, ratings_up: 0, ratings_down: 0, satisfaction_rate: null });
    await screen.findByText("Customer satisfaction");
    expect(card("Customer satisfaction").querySelector(".stat__value").textContent).toBe("—");
    expect(screen.getByText("no rating in the last 30 days")).toBeInTheDocument();
  });

  it("is hidden on an older server", async () => {
    home(STATS);
    await screen.findByText("Conversations today");
    expect(screen.queryByText("Customer satisfaction")).not.toBeInTheDocument();
  });
});
