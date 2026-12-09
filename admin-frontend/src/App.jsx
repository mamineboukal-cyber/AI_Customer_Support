import { useState } from "react";
import { Outlet } from "react-router";
import STRINGS from "./strings";
import Sidebar from "./components/Sidebar";
import TopBar, { TitleSlot } from "./components/TopBar";

// The layout around every page: sidebar on the side, then the top bar and the
// current page in <main>.
export default function App() {
  const [collapsed, setCollapsed] = useState(false);
  const [titleSlot, setTitleSlot] = useState(null);
  return (
    <div className="layout" dir={STRINGS.dir} lang={STRINGS.locale}>
      <Sidebar collapsed={collapsed} onToggle={() => setCollapsed((c) => !c)} />
      <div className="layout__main">
        <TopBar slotRef={setTitleSlot} />
        <main className="page">
          <TitleSlot.Provider value={titleSlot}>
            <Outlet />
          </TitleSlot.Provider>
        </main>
      </div>
    </div>
  );
}
