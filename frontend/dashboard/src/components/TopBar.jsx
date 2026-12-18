import { createContext } from "react";
import STRINGS from "../strings";
import Icon from "./Icon";

// Where PageTitle puts the page's <h1>: a slot on the left of the top bar.
export const TitleSlot = createContext(null);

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
        <Icon name="menu" size={18} />
      </button>
      <div className="topbar__title" ref={slotRef} />

    </header>
  );
}
