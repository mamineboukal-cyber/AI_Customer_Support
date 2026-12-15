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
    expect(screen.getByRole("img", { name: "PolyChat AI" })).toBeVisible();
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
    // the menu button (shown on narrow screens only, by CSS), then Sign out
    expect(bar.getAllByRole("button").map((b) => b.getAttribute("aria-label") ?? b.textContent))
      .toEqual(["Open menu", "Sign out"]);
  });

  it("opens the menu from the top bar and closes it on navigation", async () => {
    renderAt("/");
    const menu = screen.getByRole("button", { name: "Open menu" });
    expect(menu).toHaveAttribute("aria-expanded", "false");
    expect(menu).toHaveAttribute("aria-controls", "sidebar");
    await userEvent.click(menu);
    expect(menu).toHaveAttribute("aria-expanded", "true");
    expect(document.querySelector("#sidebar")).toHaveClass("sidebar--open");
    await userEvent.click(nav().getByRole("link", { name: "Settings" }));
    expect(screen.getByRole("heading", { level: 1, name: "Settings" })).toBeInTheDocument();
    expect(document.querySelector("#sidebar")).not.toHaveClass("sidebar--open");
    expect(menu).toHaveAttribute("aria-expanded", "false");
  });

  it("closes the menu on Escape and on a click outside it", async () => {
    renderAt("/");
    const menu = screen.getByRole("button", { name: "Open menu" });
    await userEvent.click(menu);
    await userEvent.keyboard("{Escape}");
    expect(document.querySelector("#sidebar")).not.toHaveClass("sidebar--open");
    await userEvent.click(menu);
    await userEvent.click(document.querySelector(".sidebar-backdrop"));
    expect(document.querySelector("#sidebar")).not.toHaveClass("sidebar--open");
    expect(document.querySelector(".sidebar-backdrop")).not.toBeInTheDocument();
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
