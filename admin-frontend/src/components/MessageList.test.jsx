import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import MessageList from "./MessageList";

const AT = "2026-12-01T09:00:00+00:00";

describe("MessageList", () => {
  it("lets the browser pick the direction of each message (Arabic right to left)", () => {
    render(
      <MessageList
        messages={[
          { id: 1, role: "user", text: "واش كاين K1؟", created_at: AT, by_admin: false },
          { id: 2, role: "assistant", text: "Yes, 8 in stock.", created_at: AT, reply_kind: "normal", by_admin: false },
        ]}
      />,
    );
    expect(screen.getByText("واش كاين K1؟")).toHaveAttribute("dir", "auto");
    expect(screen.getByText("Yes, 8 in stock.")).toHaveAttribute("dir", "auto");
  });
});
