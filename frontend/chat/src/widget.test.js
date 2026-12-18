import { afterEach, describe, expect, test, vi } from "vitest";
import SOURCE from "../public/widget.js?raw";

// public/widget.js is plain JavaScript that runs on store pages; here it runs in
// jsdom as if loaded by <script src="https://chat.example.com/widget.js">.
const CHAT = "https://chat.example.com";

function loadWidget(attributes = {}, src = `${CHAT}/widget.js`) {
  const script = document.createElement("script");
  script.src = src;
  for (const [name, value] of Object.entries(attributes)) script.setAttribute(name, value);
  document.head.appendChild(script);
  Object.defineProperty(document, "currentScript", { configurable: true, get: () => script });
  try {
    new Function(SOURCE)();
  } finally {
    delete document.currentScript;
  }
  return widget();
}

function widget() {
  const host = document.getElementById("polychat-widget");
  if (!host) return null;
  const root = host.shadowRoot;
  return {
    host,
    root,
    button: root.querySelector("button.toggle"),
    panel: root.querySelector(".panel"),
    dot: root.querySelector(".dot"),
    iframes: () => root.querySelectorAll("iframe"),
    style: () => root.querySelector("style").textContent,
  };
}

function post(data, origin = CHAT) {
  window.dispatchEvent(new MessageEvent("message", { data, origin }));
}

afterEach(() => {
  document.getElementById("polychat-widget")?.remove();
  document.head.querySelectorAll("script").forEach((s) => s.remove());
  delete window.__polychatWidget;
  sessionStorage.clear();
  vi.restoreAllMocks();
});

describe("widget.js", () => {
  test("injects one shadow-DOM button, even when loaded twice", () => {
    loadWidget();
    loadWidget();

    expect(document.querySelectorAll("#polychat-widget")).toHaveLength(1);
    const w = widget();
    expect(w.root).not.toBeNull();
    expect(w.button).toHaveAttribute("aria-label", "Open chat");
    expect(w.panel.hidden).toBe(true);
  });

  test("the button toggles the panel", async () => {
    const w = loadWidget();

    w.button.click();
    expect(w.panel.hidden).toBe(false);
    expect(w.button.querySelector("img").src).toMatch(/\/brand\/polychat-icon.svg$/);
    expect(w.button).toHaveAttribute("aria-label", "Minimize chat");
    expect(w.button).toHaveAttribute("aria-expanded", "true");

    w.button.click();
    expect(w.panel.hidden).toBe(true);
    expect(w.button).toHaveAttribute("aria-expanded", "false");
  });

  test("the iframe is created on the first open only, once", () => {
    const w = loadWidget();
    expect(w.iframes()).toHaveLength(0);

    w.button.click();
    w.button.click();
    w.button.click();

    expect(w.iframes()).toHaveLength(1);
  });

  test("the iframe src comes from the script's origin, with sandbox and title", () => {
    const w = loadWidget({}, "https://support.other-host.test:8443/static/widget.js?v=2");
    w.button.click();

    const iframe = w.iframes()[0];
    expect(iframe.getAttribute("src")).toBe("https://support.other-host.test:8443/?embed=1");
    expect(iframe.getAttribute("sandbox")).toBe("allow-scripts allow-same-origin allow-forms allow-popups");
    expect(iframe.title).not.toBe("");
  });

  test("a close message from the chat origin closes the panel", () => {
    const w = loadWidget();
    w.button.click();

    post({ source: "polychat", type: "close" });

    expect(w.panel.hidden).toBe(true);
  });

  test("messages from other origins or with another shape are ignored", () => {
    const w = loadWidget();
    w.button.click();

    post({ source: "polychat", type: "close" }, "https://evil.example.com");
    post({ source: "polychat", type: "close" }, "http://chat.example.com");
    post({ source: "other", type: "close" });
    post("close");
    post(null);

    expect(w.panel.hidden).toBe(false);
  });

  test("a reply while closed shows the unread dot; opening clears it", () => {
    const w = loadWidget();
    w.button.click();
    post({ source: "polychat", type: "message" });
    expect(w.dot.hidden).toBe(true); // open: nothing to flag

    w.button.click();
    post({ source: "polychat", type: "message" }, "https://evil.example.com");
    expect(w.dot.hidden).toBe(true);
    post({ source: "polychat", type: "message" });
    expect(w.dot.hidden).toBe(false);

    w.button.click();
    expect(w.dot.hidden).toBe(true);
  });

  test("Esc closes the panel and focus goes back to the button", () => {
    const w = loadWidget();
    w.button.click();
    expect(w.root.activeElement).toBe(w.iframes()[0]);

    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));

    expect(w.panel.hidden).toBe(true);
    expect(w.root.activeElement).toBe(w.button);
  });

  test("bottom-right by default, data-position=left moves it left", () => {
    expect(loadWidget().style()).toMatch(/\.toggle\{position:fixed;bottom:20px;right:20px/);
    document.getElementById("polychat-widget").remove();
    delete window.__polychatWidget;

    expect(loadWidget({ "data-position": "left" }).style()).toMatch(/\.toggle\{position:fixed;bottom:20px;left:20px/);
    document.getElementById("polychat-widget").remove();
    delete window.__polychatWidget;

    expect(loadWidget({ "data-position": "top" }).style()).toMatch(/right:20px/);
  });

  test("a valid data-color is used; an invalid one falls back to the white launcher", () => {
    expect(loadWidget({ "data-color": "#0F3D3E" }).style()).toContain("background:#0F3D3E");
    document.getElementById("polychat-widget").remove();
    delete window.__polychatWidget;

    const css = loadWidget({ "data-color": "red;}body{display:none" }).style();
    expect(css).toContain("background:#fff");
    expect(css).not.toContain("display:none}");
  });

  test("data-label names the button and the panel", () => {
    const w = loadWidget({ "data-label": "Chat with MoroccoTech" });

    expect(w.button).toHaveAttribute("aria-label", "Chat with MoroccoTech");
    expect(w.panel).toHaveAttribute("aria-label", "Chat with MoroccoTech");
  });

  test("the open state is kept in sessionStorage across page loads", () => {
    const w = loadWidget();
    w.button.click();
    expect(sessionStorage.getItem("polychat-widget-open")).toBe("1");

    w.host.remove();
    delete window.__polychatWidget;
    const again = loadWidget();
    expect(again.panel.hidden).toBe(false);
    expect(again.iframes()).toHaveLength(1);
  });

  test("a sessionStorage that throws does not break the widget", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("blocked");
    });

    const w = loadWidget();
    w.button.click();

    expect(w.panel.hidden).toBe(false);
  });
});
