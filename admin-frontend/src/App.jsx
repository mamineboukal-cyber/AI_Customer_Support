import { useState } from "react";
import { Navigate, Route, Routes } from "react-router";
import STRINGS from "./strings";
import { SECTIONS } from "./sections";
import Sidebar from "./components/Sidebar";
import ComingSoonPage from "./pages/ComingSoonPage";
import DocumentsPage from "./pages/DocumentsPage";

// Only Documents is built; every other section shows "Coming soon".
const PAGES = { documents: DocumentsPage };

export default function App() {
  const [collapsed, setCollapsed] = useState(false);
  return (
    <div className="layout" dir={STRINGS.dir} lang={STRINGS.locale}>
      <Sidebar collapsed={collapsed} onToggle={() => setCollapsed((c) => !c)} />
      <main className="page">
        <Routes>
          {SECTIONS.map(({ key, path }) => {
            const Page = PAGES[key];
            return (
              <Route
                key={key}
                path={path}
                element={Page ? <Page /> : <ComingSoonPage title={STRINGS.nav[key]} />}
              />
            );
          })}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
    </div>
  );
}
