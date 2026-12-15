import { useEffect, useState } from "react";
import { NavLink, useLocation } from "react-router";
import { getWaitingCount } from "../api";
import STRINGS from "../strings";
import { SECTIONS } from "../sections";
import Icon from "./Icon";

const REFRESH_MS = 30000;

// The number of conversations waiting for a human: loaded when the route changes and
// every 30 s while the tab is visible. null (nothing shown) while loading, on error
// and on an older server.
function useWaitingCount() {
  const { pathname } = useLocation();
  const [count, setCount] = useState(null);
  useEffect(() => {
    let live = true;
    const load = () => {
      getWaitingCount().then(
        (n) => live && setCount(n),
        () => live && setCount(null),
      );
    };
    load();
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") load();
    }, REFRESH_MS);
    return () => {
      live = false;
      clearInterval(timer);
    };
  }, [pathname]);
  return count;
}

// `open`: the menu is shown on a narrow screen (styles.css); ignored on wide ones.
export default function Sidebar({ collapsed, onToggle, open = false }) {
  const waiting = useWaitingCount();
  return (
    <aside
      id="sidebar"
      className={`sidebar${collapsed ? " sidebar--collapsed" : ""}${open ? " sidebar--open" : ""}`}
    >
      <div className="sidebar__brand">
        <img className="sidebar__logo" src="/brand/polychat-icon.svg" alt={STRINGS.appName} />
        <span className="sidebar__brand-text" aria-hidden="true">
          {STRINGS.appName}
        </span>
      </div>

      <nav className="sidebar__nav" aria-label={STRINGS.nav.label}>
        <ul>
          {SECTIONS.map(({ key, path }) => (
            <li key={key}>
              {/* `end` on "/" so Home is not highlighted on every page */}
              <NavLink
                to={path}
                end={path === "/"}
                className="sidebar__link"
                title={collapsed ? STRINGS.nav[key] : undefined}
              >
                <Icon name={key} />
                <span className="sidebar__label">{STRINGS.nav[key]}</span>
                {key === "conversations" && waiting > 0 && (
                  <span
                    className="sidebar__count"
                    title={STRINGS.conversations.waitingBadge(waiting)}
                    aria-label={STRINGS.conversations.waitingBadge(waiting)}
                  >
                    {waiting}
                  </span>
                )}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>

      <button
        type="button"
        className="sidebar__link sidebar__toggle"
        onClick={onToggle}
        aria-expanded={!collapsed}
        title={collapsed ? STRINGS.expand : undefined}
      >
        <Icon name={collapsed ? "expand" : "collapse"} />
        <span className="sidebar__label">{collapsed ? STRINGS.expand : STRINGS.collapse}</span>
      </button>
    </aside>
  );
}
