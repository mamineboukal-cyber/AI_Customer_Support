// Embed mode: the page runs inside the floating widget's iframe (public/widget.js),
// opened as /?embed=1. The page then fills the iframe, shows a close button, and
// tells the store page about closes and new replies with postMessage.

export function isEmbedded(search = window.location.search) {
  return new URLSearchParams(search).get("embed") === "1";
}

// The store page's origin is not known here (any site may embed the widget), hence "*".
// The messages carry no data: the widget only learns "close" or "a reply arrived".
export function notifyParent(type) {
  try {
    window.parent.postMessage({ source: "polychat", type }, "*");
  } catch {
    // no parent to tell: nothing to do
  }
}
