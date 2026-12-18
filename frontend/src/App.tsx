import { useEffect } from "react";
import { QueryClientProvider } from "@tanstack/react-query";
import {
  createBrowserRouter,
  Navigate,
  Outlet,
  RouterProvider,
  useLocation,
} from "react-router-dom";
import { ApplicationDetail } from "./pages/ApplicationDetail";
import { Applications } from "./pages/Applications";
import { BlockedAgents } from "./pages/BlockedAgents";
import { BlockingRules } from "./pages/BlockingRules";
import { InvestigationDetail } from "./pages/InvestigationDetail";
import { Investigations } from "./pages/Investigations";
import { queryClient } from "./query/client";

// React Router keeps the window offset across navigations and browsers restore
// it on reload, so a page opened from a scrolled list starts part way down.
function ScrollToTop() {
  const { hash, pathname } = useLocation();

  useEffect(() => {
    if ("scrollRestoration" in window.history) {
      window.history.scrollRestoration = "manual";
    }
  }, []);

  useEffect(() => {
    // A hash is an explicit request for a spot on the page; leave it alone.
    if (hash) {
      return;
    }
    window.scrollTo({ top: 0, left: 0, behavior: "auto" });
  }, [hash, pathname]);

  return null;
}

function Root() {
  return (
    <>
      <ScrollToTop />
      <Outlet />
    </>
  );
}

// A data router: the blocking rules page needs it to hold a navigation away
// from unsaved changes (useBlocker).
const router = createBrowserRouter([
  {
    element: <Root />,
    children: [
      { path: "/applications", element: <Applications /> },
      { path: "/applications/:id", element: <ApplicationDetail /> },
      { path: "/investigations", element: <Investigations /> },
      { path: "/investigations/:traceId", element: <InvestigationDetail /> },
      { path: "/blocked-agents", element: <BlockedAgents /> },
      { path: "/blocking-rules", element: <BlockingRules /> },
      { path: "*", element: <Navigate to="/applications" replace /> },
    ],
  },
]);

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  );
}
