// The admin's sign-in token (POST /admin/login), kept in sessionStorage: it lasts
// while the tab is open and is gone when the browser is closed. api.js sends it with
// every request; a 401 from the server clears it and tells the AuthGate to show the
// sign-in page again.
// Keep sessions opened before the rebrand signed in.
const OLD_KEY = "moroccotech-admin-token";
const KEY = "polychat-ai-admin-token";
export const SIGNED_OUT = "polychat-ai-admin-signed-out";

export function getToken() {
  try {
    return sessionStorage.getItem(KEY) ?? sessionStorage.getItem(OLD_KEY);
  } catch {
    return null;
  }
}

export function setToken(token) {
  try {
    sessionStorage.setItem(KEY, token);
  } catch {
    // storage refused (private mode): the token lives until the next 401
  }
}

export function signOut() {
  try {
    sessionStorage.removeItem(KEY);
    sessionStorage.removeItem(OLD_KEY);
  } catch {
    // nothing stored
  }
  window.dispatchEvent(new Event(SIGNED_OUT));
}
