import { NavLink } from "react-router";
import STRINGS from "../strings";
import { SECTIONS } from "../sections";
import Icon from "./Icon";

export default function Sidebar({ collapsed, onToggle }) {
  return (
    <aside className={`sidebar${collapsed ? " sidebar--collapsed" : ""}`}>
      <div className="sidebar__brand">
        <span className="sidebar__logo" aria-hidden="true">M</span>
        <span className="sidebar__brand-text">
          {STRINGS.appName} <small>{STRINGS.appSubtitle}</small>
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
