import { Navigate } from "react-router";
import App from "./App";
import DocumentsPage from "./pages/DocumentsPage";
import InquiriesPage from "./pages/InquiriesPage";
import InquiryPage from "./pages/InquiryPage";
import VisitorsPage from "./pages/VisitorsPage";
import VisitorPage from "./pages/VisitorPage";
import ConversationPage from "./pages/ConversationPage";
import SettingsPage from "./pages/SettingsPage";
import ReportsPage from "./pages/ReportsPage";
import ReportPage from "./pages/ReportPage";
import HomePage from "./pages/HomePage";

// Every page of the dashboard. A data router (createBrowserRouter) is used so a page
// can block navigation while it has unsaved changes (useBlocker).
export const routes = [
  {
    path: "/",
    element: <App />,
    children: [
      { index: true, element: <HomePage /> },
      { path: "inquiries", element: <InquiriesPage /> },
      { path: "inquiries/:id", element: <InquiryPage /> },
      { path: "conversations", element: <VisitorsPage /> },
      { path: "conversations/visitors/:visitorId", element: <VisitorPage /> },
      { path: "conversations/:id", element: <ConversationPage /> },
      { path: "documents", element: <DocumentsPage /> },
      { path: "settings", element: <SettingsPage /> },
      { path: "reports", element: <ReportsPage /> },
      { path: "reports/:id", element: <ReportPage /> },
      { path: "*", element: <Navigate to="/" replace /> },
    ],
  },
];
