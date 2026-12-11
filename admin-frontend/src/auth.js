// The admin's sign-in token (POST /admin/login), kept in sessionStorage: it lasts
// while the tab is open and is gone when the browser is closed. api.js sends it with
// every request; a 401 from the server clears it and tells the AuthGate to show the
// sign-in page again.
const KEY = "moroccotech-admin-token";
export const SIGNED_OUT = "moroccotech-admin-signed-out";

export function getToken() {
  try {
    return sessionStorage.getItem(KEY);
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
  } catch {
    // nothing stored
  }
  window.dispatchEvent(new Event(SIGNED_OUT));
}
