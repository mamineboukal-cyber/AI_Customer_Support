/*
 * PolyChat AI chat widget.
 *
 * A store page adds one line:
 *   <script src="https://CHAT_HOST/widget.js" defer></script>
 * and gets a floating chat button. The button opens a small panel with the chat page
 * (CHAT_HOST/?embed=1) in an iframe.
 *
 * Optional attributes on the script tag:
 *   data-position="right" | "left"   corner of the button (default right)
 *   data-color="#6934ce"             button colour, a hex colour (default PolyChat violet)
 *   data-label="Chat with us"        the button's accessible name
 *
 * Plain JavaScript, no dependencies, no build step. Everything it draws lives in a
 * Shadow DOM, so the store's CSS and the widget's CSS never touch each other.
 */
(function () {
  "use strict";

  var HOST_ID = "polychat-widget";
  var STATE_KEY = "polychat-widget-open";
  var DEFAULT_COLOR = "#6934ce";
  var DEFAULT_LABEL = "Open chat";

  // Loaded twice (two script tags, or a page that re-runs its scripts): draw once.
  if (window.__polychatWidget || document.getElementById(HOST_ID)) return;

  // The chat lives where this file comes from: never a hard-coded address.
  var script = document.currentScript;
  if (!script || !script.src) return;
  var chatOrigin;
  try {
    chatOrigin = new URL(script.src, window.location.href).origin;
  } catch (e) {
    return;
  }
  if (chatOrigin === "null") return;
  window.__polychatWidget = true;

  var side = script.getAttribute("data-position") === "left" ? "left" : "right";
  var color = script.getAttribute("data-color");
  if (!/^#(?:[0-9a-f]{3}|[0-9a-f]{6})$/i.test(color || "")) color = DEFAULT_COLOR;
  var label = (script.getAttribute("data-label") || "").trim() || DEFAULT_LABEL;

  var CSS =
    ":host{all:initial}" +
    "*{box-sizing:border-box}" +
    ".toggle{position:fixed;bottom:20px;" + side + ":20px;z-index:2147483000;" +
    "width:56px;height:56px;border:0;border-radius:50%;padding:0;cursor:pointer;" +
    "display:grid;place-items:center;color:#fff;background:" + color + ";" +
    "box-shadow:0 4px 14px rgba(20,20,30,.25);transition:transform .14s ease-out}" +
    ".toggle:hover{transform:scale(1.05)}" +
    ".toggle:focus-visible{outline:2px solid " + color + ";outline-offset:3px}" +
    ".toggle svg{width:26px;height:26px}" +
    ".dot{position:absolute;top:2px;right:2px;width:14px;height:14px;border-radius:50%;" +
    "background:#e11d48;border:2px solid #fff}" +
    ".panel{position:fixed;bottom:88px;" + side + ":20px;z-index:2147483000;" +
    "width:380px;height:600px;max-width:calc(100vw - 40px);max-height:calc(100vh - 108px);" +
    "border-radius:16px;overflow:hidden;background:#fff;" +
    "box-shadow:0 12px 40px rgba(20,20,30,.28)}" +
    ".panel iframe{display:block;width:100%;height:100%;border:0}" +
    "[hidden]{display:none!important}" +
    "@media (max-width:480px){.panel{inset:0;width:100%;height:100%;" +
    "max-width:none;max-height:none;border-radius:0}}" +
    "@media (prefers-reduced-motion:reduce){.toggle{transition:none}}";

  var CHAT_ICON =
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" ' +
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">' +
    '<path d="M4 5h16v11H9l-5 4z"/></svg>';
  var CLOSE_ICON =
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" ' +
    'stroke-linecap="round" aria-hidden="true" focusable="false">' +
    '<path d="M6 6l12 12M18 6L6 18"/></svg>';

  var host = document.createElement("div");
  host.id = HOST_ID;
  var root = host.attachShadow({ mode: "open" });

  var style = document.createElement("style");
  style.textContent = CSS;

  var panel = document.createElement("div");
  panel.className = "panel";
  panel.id = "polychat-panel";
  panel.setAttribute("role", "dialog");
  panel.setAttribute("aria-label", label);
  panel.hidden = true;

  var button = document.createElement("button");
  button.type = "button";
  button.className = "toggle";
  button.setAttribute("aria-label", label);
  button.setAttribute("aria-controls", panel.id);
  button.setAttribute("aria-expanded", "false");

  var icon = document.createElement("span");
  icon.innerHTML = CHAT_ICON;
  icon.style.display = "contents";
  var dot = document.createElement("span");
  dot.className = "dot";
  dot.hidden = true;
  button.appendChild(icon);
  button.appendChild(dot);

  root.appendChild(style);
  root.appendChild(panel);
  root.appendChild(button);

  var iframe = null;
  var open = false;

  // Created on the first open only: a store page that never opens the chat never
  // loads it.
  function ensureIframe() {
    if (iframe) return;
    iframe = document.createElement("iframe");
    iframe.src = chatOrigin + "/?embed=1";
    iframe.title = "PolyChat AI chat";
    iframe.setAttribute("sandbox", "allow-scripts allow-same-origin allow-forms allow-popups");
    panel.appendChild(iframe);
  }

  function remember(value) {
    try {
      window.sessionStorage.setItem(STATE_KEY, value ? "1" : "0");
    } catch (e) {
      // storage refused: the panel just starts closed on the next page
    }
  }

  function wasOpen() {
    try {
      return window.sessionStorage.getItem(STATE_KEY) === "1";
    } catch (e) {
      return false;
    }
  }

  // moveFocus is false when the state is only restored on page load: the visitor did
  // not ask for anything, so focus stays where the store page put it.
  function setOpen(value, moveFocus) {
    if (value === open) return;
    open = value;
    if (open) {
      ensureIframe();
      dot.hidden = true;
    }
    panel.hidden = !open;
    icon.innerHTML = open ? CLOSE_ICON : CHAT_ICON;
    button.setAttribute("aria-expanded", open ? "true" : "false");
    remember(open);
    if (!moveFocus) return;
    if (open) iframe.focus();
    else button.focus();
  }

  button.addEventListener("click", function () {
    setOpen(!open, true);
  });

  document.addEventListener("keydown", function (event) {
    if (open && event.key === "Escape") setOpen(false, true);
  });

  // Only the chat page may drive the widget: its origin, and our own message shape.
  window.addEventListener("message", function (event) {
    if (event.origin !== chatOrigin) return;
    var data = event.data;
    if (!data || typeof data !== "object" || data.source !== "polychat") return;
    if (data.type === "close") setOpen(false, true);
    else if (data.type === "message" && !open) dot.hidden = false;
  });

  function mount() {
    document.body.appendChild(host);
    if (wasOpen()) setOpen(true, false);
  }

  if (document.body) mount();
  else document.addEventListener("DOMContentLoaded", mount);
})();
