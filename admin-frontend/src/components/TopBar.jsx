import { createContext } from "react";
import STRINGS from "../strings";
import { signOut } from "../auth";

// Where PageTitle puts the page's <h1>: a slot on the left of the top bar.
export const TitleSlot = createContext(null);

// The bar above every page: the page title (placed by PageTitle) on the left, and the
// signed-in admin with a Sign out button on the right.
export default function TopBar({ slotRef }) {
  return (
    <header className="topbar">
      <div className="topbar__title" ref={slotRef} />
      <div className="topbar__user">
        <span className="avatar" role="img" aria-label={STRINGS.topbar.accountLabel} title={STRINGS.topbar.accountLabel}>
          {STRINGS.topbar.initial}
        </span>
        <button type="button" className="btn btn--small" onClick={signOut}>
          {STRINGS.topbar.signOut}
        </button>
      </div>
    </header>
  );
}
