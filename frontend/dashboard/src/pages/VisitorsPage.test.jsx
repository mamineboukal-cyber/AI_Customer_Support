import { describe, expect, it } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { json, renderRoute, server } from "../test-utils";

const V1 = { id: "6f1c2a3b-0000-4000-8000-000000000001", conversations: 2, messages: 9, first_activity: "2026-12-01T09:00:00+00:00", last_activity: "2026-12-03T09:00:00+00:00", handoffs: 1, inquiries: 1 };
const ANON = { id: null, conversations: 5, messages: 30, first_activity: "2026-10-01T09:00:00+00:00", last_activity: "2026-11-01T09:00:00+00:00", handoffs: 0, inquiries: 0 };

const PAGE1 = "GET /admin/visitors?limit=20&offset=0";
const PAGE2 = "GET /admin/visitors?limit=20&offset=20";

describe("visitors list", () => {
  it("lists visitors with their counts, and the group without a visitor", async () => {
    server({ [PAGE1]: [json(200, { total: 2, limit: 20, offset: 0, visitors: [V1, ANON] })] });
    renderRoute("/conversations/visitors");
    expect(screen.getByText("Loading visitors…")).toBeInTheDocument();
    const table = await screen.findByRole("table", { name: "Visitors" });
    const [, first, second] = within(table).getAllByRole("row");
    expect(within(first).getByRole("link", { name: "6f1c2a3b" })).toHaveAttribute("href", `/conversations/visitors/${V1.id}`);
    expect(within(first).getByText("9")).toBeInTheDocument();
    expect(within(second).getByRole("link", { name: "No visitor (older conversations)" })).toHaveAttribute(
      "href",
      "/conversations/visitors/null",
    );
    expect(screen.getByText(/listed together/)).toBeInTheDocument();
    expect(screen.getByText("Every conversation with the bot, grouped by visitor (one browser).")).toBeInTheDocument();
    expect(screen.queryByText(/Read only/)).not.toBeInTheDocument();
    expect(screen.getByText("1–2 of 2")).toBeInTheDocument();
    expect(screen.queryByRole("navigation", { name: "Pages" })).not.toBeInTheDocument();
  });

  it("pages with the API's limit and offset", async () => {
    const many = Array.from({ length: 20 }, (_, i) => ({ ...V1, id: `6f1c2a3b-0000-4000-8000-0000000000${String(i).padStart(2, "0")}` }));
    const s = server({
      [PAGE1]: [json(200, { total: 21, limit: 20, offset: 0, visitors: many })],
      [PAGE2]: [json(200, { total: 21, limit: 20, offset: 20, visitors: [ANON] })],
    });
    const { router } = renderRoute("/conversations/visitors");
    expect(await screen.findByText("1–20 of 21")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Previous" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("link", { name: "Next" }));
    expect(await screen.findByText("21–21 of 21")).toBeInTheDocument();
    expect(router.state.location.search).toBe("?page=2");
    expect(screen.queryByRole("link", { name: "Next" })).not.toBeInTheDocument();
    await router.navigate(-1);
    expect(await screen.findByText("1–20 of 21")).toBeInTheDocument();
    expect(s.count(PAGE2)).toBe(1);
  });

  it("shows an empty state", async () => {
    server({ [PAGE1]: [json(200, { total: 0, limit: 20, offset: 0, visitors: [] })] });
    renderRoute("/conversations/visitors");
    expect(await screen.findByText("No visitors yet: nobody has used the chat.")).toBeInTheDocument();
  });

  it("shows the server's error and retries", async () => {
    server({
      [PAGE1]: [
        json(500, { detail: "could not list the visitors: OperationalError: down" }),
        json(200, { total: 1, limit: 20, offset: 0, visitors: [V1] }),
      ],
    });
    renderRoute("/conversations/visitors");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Could not load the visitors: could not list the visitors: OperationalError: down",
    );
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByRole("link", { name: "6f1c2a3b" })).toBeInTheDocument();
  });
});
