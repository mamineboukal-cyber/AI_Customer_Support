import { useState } from "react";
import { Outlet } from "react-router";
import STRINGS from "./strings";
import Sidebar from "./components/Sidebar";

// The layout around every page: sidebar on the side, the current page in <main>.
export default function App() {
  const [collapsed, setCollapsed] = useState(false);
  return (
    <div className="layout" dir={STRINGS.dir} lang={STRINGS.locale}>
      <Sidebar collapsed={collapsed} onToggle={() => setCollapsed((c) => !c)} />
      <main className="page">
        <Outlet />
      </main>
    </div>
  );
}
