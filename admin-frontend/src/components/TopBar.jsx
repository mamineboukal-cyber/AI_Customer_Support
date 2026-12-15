import { createContext } from "react";
import STRINGS from "../strings";
import { signOut } from "../auth";
import Icon from "./Icon";

// Where PageTitle puts the page's <h1>: a slot on the left of the top bar.
export const TitleSlot = createContext(null);

// The bar above every page: the page title (placed by PageTitle) on the left, and the
// signed-in admin with a Sign out button on the right. The menu button opens the
// sidebar on narrow screens; styles.css hides it on wide ones.
export default function TopBar({ slotRef, menuOpen = false, onMenu }) {
  return (
    <header className="topbar">
      <button
        type="button"
        className="topbar__menu"
        aria-label={STRINGS.topbar.menu}
        aria-controls="sidebar"
        aria-expanded={menuOpen}
        onClick={onMenu}
      >
        <Icon name="menu" size={22} />
      </button>
      <img className="topbar__logo" src="/brand/polychat-logo.svg" alt={STRINGS.appName} />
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
