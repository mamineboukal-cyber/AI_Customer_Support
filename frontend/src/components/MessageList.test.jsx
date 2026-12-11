import { describe, expect, test, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import MessageList from "./MessageList";
import STRINGS from "../strings";

const time = "2026-11-27T10:05:00.000Z";
// Message times show in the reader's own time zone, so the expected text is formatted
// the same way ("10:05" in UTC) and the tests pass on a machine in any zone.
const shown = new Intl.DateTimeFormat(STRINGS.locale, { hour: "2-digit", minute: "2-digit", hour12: false }).format(new Date(time));

describe("MessageList", () => {
  test("shows customer and bot messages with sender and time", () => {
    render(
      <MessageList
        messages={[
          { id: "1", role: "user", text: "Hi", time },
          { id: "2", role: "bot", text: "Hello", time },
        ]}
        waiting={false}
        onRetry={() => {}}
      />,
    );

    expect(screen.getByText("Hi")).toBeInTheDocument();
    expect(screen.getByText("Hello")).toBeInTheDocument();
    expect(screen.getByText(`${STRINGS.you} · ${shown}`, { exact: false })).toBeInTheDocument();
    expect(screen.getByText(`${STRINGS.botName} · ${shown}`, { exact: false })).toBeInTheDocument();
  });

  test("bot text is shown as plain text, never as HTML", () => {
    const { container } = render(
      <MessageList
        messages={[{ id: "1", role: "bot", text: "<b>bold</b>", time }]}
        waiting={false}
        onRetry={() => {}}
      />,
    );

    expect(screen.getByText("<b>bold</b>")).toBeInTheDocument();
    expect(container.querySelector("b")).toBeNull();
  });

  test("message text has dir=auto so Arabic shows right to left", () => {
    render(
      <MessageList
        messages={[{ id: "1", role: "user", text: "واش كاين K1؟", time }]}
        waiting={false}
        onRetry={() => {}}
      />,
    );

    expect(screen.getByText("واش كاين K1؟")).toHaveAttribute("dir", "auto");
  });

  test("an old saved handoff card item draws nothing", () => {
    const { container } = render(
      <MessageList messages={[{ id: "1", role: "handoff", text: "", time }]} waiting={false} onRetry={() => {}} />,
    );

    expect(container.querySelectorAll("li")).toHaveLength(0);
    expect(screen.queryByText("No live agent in this chat")).toBeNull();
  });

  test("handoff and error replies are marked by kind, with no extra text", () => {
    const { container } = render(
      <MessageList
        messages={[
          { id: "1", role: "bot", text: "Sorry, I could not answer that.", time, kind: "handoff" },
          { id: "2", role: "bot", text: "Something went wrong.", time, kind: "error" },
          { id: "3", role: "bot", text: "Yes, 8 in stock.", time, kind: "normal" },
        ]}
        waiting={false}
        onRetry={() => {}}
      />,
    );

    const items = container.querySelectorAll("li");
    expect([...items].map((li) => li.dataset.kind ?? null)).toEqual(["handoff", "error", null]);
    expect([...items].map((li) => li.querySelector(".bubble").textContent)).toEqual([
      "Sorry, I could not answer that.",
      "Something went wrong.",
      "Yes, 8 in stock.",
    ]);
    expect(items).toHaveLength(3); // one item per reply: nothing added under a handoff
  });

  test("the greeting bubble shows the welcome text it is given", () => {
    render(
      <MessageList
        messages={[{ id: "1", role: "bot", text: "", time, greeting: true }]}
        waiting={false}
        onRetry={() => {}}
        texts={{ botName: "Nour", welcome: "Salam! Ana Nour.", errorText: "e" }}
      />,
    );

    expect(screen.getByText("Salam! Ana Nour.")).toBeInTheDocument();
    expect(screen.getByText(`Nour · ${shown}`, { exact: false })).toBeInTheDocument();
  });

  test("an error item shows a friendly text and Retry calls onRetry with its id", async () => {
    const onRetry = vi.fn();
    render(
      <MessageList
        messages={[{ id: "e1", role: "error", text: "", retryText: "hi", time }]}
        waiting={false}
        onRetry={onRetry}
      />,
    );

    expect(screen.getByText(STRINGS.errorText)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: STRINGS.retry }));
    expect(onRetry).toHaveBeenCalledWith("e1");
  });

  test("a message refused by the rate limit asks the customer to wait", () => {
    render(
      <MessageList
        messages={[{ id: "e1", role: "error", text: "", retryText: "hi", time, tooFast: true }]}
        waiting={false}
        onRetry={vi.fn()}
      />,
    );

    expect(screen.getByText(STRINGS.tooFastText)).toBeInTheDocument();
    expect(screen.queryByText(STRINGS.errorText)).not.toBeInTheDocument();
  });

  test("no typing indicator when not waiting", () => {
    render(<MessageList messages={[]} waiting={false} onRetry={() => {}} />);

    expect(screen.queryByRole("status")).toBeNull();
  });

  test("typing indicator while waiting", () => {
    render(<MessageList messages={[]} waiting={true} onRetry={() => {}} />);

    expect(screen.getByRole("status")).toHaveTextContent(STRINGS.typing);
  });
});
