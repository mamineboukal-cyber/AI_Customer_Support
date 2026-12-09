import { createContext } from "react";
import STRINGS from "../strings";

// Where PageTitle puts the page's <h1>: a slot on the left of the top bar.
export const TitleSlot = createContext(null);

// The bar above every page: the page title (placed by PageTitle) on the left, and a
// placeholder for the signed-in admin on the right. There is no sign-in yet: the
// name and photo will come with Google sign-in.
export default function TopBar({ slotRef }) {
  return (
    <header className="topbar">
      <div className="topbar__title" ref={slotRef} />
      <div className="topbar__user">
        <span className="avatar" role="img" aria-label={STRINGS.topbar.accountLabel} title={STRINGS.topbar.accountLabel}>
          {STRINGS.topbar.initial}
        </span>
      </div>
    </header>
  );
}
