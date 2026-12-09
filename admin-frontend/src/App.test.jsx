import { describe, expect, it, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import App from "./App";

function renderAt(path) {
  // Documents loads its list on mount: answer with an empty list.
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ documents: [] }), { status: 200 })));
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

function nav() {
  return within(screen.getByRole("navigation", { name: "Sections" }));
}

describe("App shell", () => {
  it("lists the six sections in order", () => {
    renderAt("/");
    const links = nav().getAllByRole("link").map((a) => a.textContent);
    expect(links).toEqual(["Home", "Inquiries", "Conversations", "Documents", "Settings", "Reports"]);
  });

  it("highlights only the current section", () => {
    renderAt("/inquiries");
    expect(nav().getByRole("link", { name: "Inquiries" })).toHaveAttribute("aria-current", "page");
    expect(nav().getByRole("link", { name: "Home" })).not.toHaveAttribute("aria-current");
  });

  it("shows Coming soon with the section title for unbuilt sections", () => {
    renderAt("/reports");
    expect(screen.getByRole("heading", { level: 1, name: "Reports" })).toBeInTheDocument();
    expect(screen.getByText("Coming soon")).toBeInTheDocument();
    expect(document.title).toBe("Reports · MoroccoTech Admin");
  });

  it("navigates when a section is clicked", async () => {
    renderAt("/");
    await userEvent.click(nav().getByRole("link", { name: "Documents" }));
    expect(screen.getByRole("heading", { level: 1, name: "Documents" })).toBeInTheDocument();
    expect(nav().getByRole("link", { name: "Documents" })).toHaveAttribute("aria-current", "page");
  });

  it("sends unknown paths home", () => {
    renderAt("/nope");
    expect(screen.getByRole("heading", { level: 1, name: "Home" })).toBeInTheDocument();
  });

  it("collapses and expands the sidebar", async () => {
    renderAt("/");
    const toggle = screen.getByRole("button", { name: "Collapse" });
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    await userEvent.click(toggle);
    expect(screen.getByRole("button", { name: "Expand sidebar" })).toHaveAttribute("aria-expanded", "false");
    expect(document.querySelector(".sidebar")).toHaveClass("sidebar--collapsed");
  });
});
