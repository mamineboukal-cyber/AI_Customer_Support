import { describe, expect, it, vi } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderRoute } from "./test-utils";

function renderAt(path) {
  // Pages load their data on mount: answer every request with an empty body.
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ documents: [] }), { status: 200 })));
  return renderRoute(path);
}

function nav() {
  return within(screen.getByRole("navigation", { name: "Sections" }));
}

describe("App shell", () => {
  it("lists the seven sections in order", () => {
    renderAt("/");
    const links = nav().getAllByRole("link").map((a) => a.textContent);
    expect(links).toEqual(["Home", "Inquiries", "Knowledge gaps", "Conversations", "Documents", "Settings", "Reports"]);
  });

  it("highlights only the current section", () => {
    renderAt("/inquiries");
    expect(nav().getByRole("link", { name: "Inquiries" })).toHaveAttribute("aria-current", "page");
    expect(nav().getByRole("link", { name: "Home" })).not.toHaveAttribute("aria-current");
  });

  it("opens Home at / with its title, and no section is Coming soon", () => {
    renderAt("/");
    expect(screen.getByRole("heading", { level: 1, name: "Home" })).toBeInTheDocument();
    expect(document.title).toBe("Home · MoroccoTech Admin");
    expect(screen.queryByText("Coming soon")).not.toBeInTheDocument();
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

  it("shows the page title, the signed-in admin and Sign out in the top bar", () => {
    renderAt("/documents");
    const bar = within(screen.getByRole("banner"));
    expect(bar.getByRole("heading", { level: 1, name: "Documents" })).toBeInTheDocument();
    expect(bar.getByRole("img", { name: "Signed-in admin" })).toHaveTextContent("A");
    expect(bar.queryByRole("searchbox")).not.toBeInTheDocument();
    expect(bar.getAllByRole("button").map((b) => b.textContent)).toEqual(["Sign out"]);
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
