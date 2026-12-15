import { useEffect, useState } from "react";
import { Outlet, useLocation } from "react-router";
import STRINGS from "./strings";
import Sidebar from "./components/Sidebar";
import TopBar, { TitleSlot } from "./components/TopBar";

// The layout around every page: sidebar on the side, then the top bar and the
// current page in <main>. On narrow screens (see styles.css) the sidebar is a menu
// that slides in over the page: the top bar's menu button opens it, and going to
// another page, Escape or a click outside it closes it.
export default function App() {
  const [collapsed, setCollapsed] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [titleSlot, setTitleSlot] = useState(null);
  const { pathname } = useLocation();

  useEffect(() => setMenuOpen(false), [pathname]);

  useEffect(() => {
    if (!menuOpen) return undefined;
    const onKey = (e) => {
      if (e.key === "Escape") setMenuOpen(false);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [menuOpen]);

  return (
    <div className="layout" dir={STRINGS.dir} lang={STRINGS.locale}>
      <Sidebar
        collapsed={collapsed}
        onToggle={() => setCollapsed((c) => !c)}
        open={menuOpen}
      />
      {menuOpen && (
        <div className="sidebar-backdrop" aria-hidden="true" onClick={() => setMenuOpen(false)} />
      )}
      <div className="layout__main">
        <TopBar
          slotRef={setTitleSlot}
          menuOpen={menuOpen}
          onMenu={() => setMenuOpen((open) => !open)}
        />
        <main className="page">
          <TitleSlot.Provider value={titleSlot}>
            <Outlet />
          </TitleSlot.Provider>
        </main>
      </div>
    </div>
  );
}
