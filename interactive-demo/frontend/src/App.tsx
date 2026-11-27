import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClientProvider } from "@tanstack/react-query";
import { useEffect } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { queryClient } from "./query/client";
import { ApplicationDetail } from "./pages/ApplicationDetail";
import { Applications } from "./pages/Applications";
import { Settings } from "./pages/Settings";
import { Investigations } from "./pages/Investigations";
import { InvestigationDetail } from "./pages/InvestigationDetail";
import { TraceVisualizer } from "./pages/TraceVisualizer";
import { InteractiveTour } from "./components/InteractiveTour";
import { InvestigationRunStatus } from "./components/InvestigationRunStatus";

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

function PagesRouteRestore() {
  const navigate = useNavigate();
  const location = useLocation();

  useEffect(() => {
    let savedRoute: string | null;
    try {
      savedRoute = sessionStorage.getItem("detective-pages-route");
      if (savedRoute) sessionStorage.removeItem("detective-pages-route");
    } catch {
      return;
    }
    if (!savedRoute) {
      return;
    }

    if (savedRoute !== location.pathname + location.search + location.hash) {
      navigate(savedRoute, { replace: true });
    }
  }, [location.hash, location.pathname, location.search, navigate]);

  return null;
}

export function App() {
  // Served from the domain root, both locally and on GitHub Pages.
  const basename = "/";

  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter basename={basename}>
        <ScrollToTop />
        <PagesRouteRestore />
        <InteractiveTour />
        <InvestigationRunStatus />
        <Routes>
          <Route path="/" element={<Navigate to="/applications" replace />} />
          <Route path="/applications" element={<Applications />} />
          <Route
            path="/applications/:id/traces/:traceFileId"
            element={<TraceVisualizer />}
          />
          <Route path="/applications/:id" element={<ApplicationDetail />} />
          <Route path="/traces" element={<Navigate to="/applications" replace />} />
          <Route path="/investigations" element={<Investigations />} />
          <Route path="/investigations/:id" element={<InvestigationDetail />} />
          {/* Presenter switches; deliberately not in the nav. */}
          <Route path="/settings" element={<Settings />} />
          <Route path="*" element={<Navigate to="/applications" replace />} />
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
