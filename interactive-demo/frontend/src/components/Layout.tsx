import { LuRotateCcw } from "react-icons/lu";
import { Link, NavLink, useMatch } from "react-router-dom";
import { resetInvestigationRuns } from "../cms/investigationRuns";
import { queryClient } from "../query/client";
import { useInvestigations } from "../hooks/useInvestigations";
import { useApplications } from "../hooks/useApplications";
import { useTraceManager } from "../hooks/useTraceManager";
import { Breadcrumbs, type Crumb } from "./Breadcrumbs";
import { PageTitle } from "./PageTitle";
import { ThemeToggle } from "./ThemeToggle";

interface LayoutProps {
  children: React.ReactNode;
  pageTitle?: React.ReactNode;
  breadcrumbs?: Crumb[];
  pageActions?: React.ReactNode;
  isFullWidth?: boolean;
  wideContent?: boolean;
  /** Replaces the default header controls. */
  headerAction?: React.ReactNode;
}

const navLinkClass = ({ isActive }: { isActive: boolean }) =>
  `ioc-nav-link ${isActive ? "ioc-nav-link-active" : ""}`;

export function Layout({
  children,
  pageTitle,
  breadcrumbs,
  pageActions,
  isFullWidth = false,
  wideContent = false,
  headerAction,
}: LayoutProps) {
  const { investigations } = useInvestigations();
  const { applications } = useApplications();
  const { traces } = useTraceManager();
  const traceViewer = useMatch("/applications/:id/traces/:traceFileId");
  const traceList = useMatch("/traces");
  const tracesActive = Boolean(traceViewer || traceList);

  function handleResetDemo() {
    if (!window.confirm("Reset demo? Every trace goes back to Not analyzed.")) {
      return;
    }
    resetInvestigationRuns();
    queryClient.clear();
    window.location.reload();
  }

  return (
    <div className="ioc-shell flex min-h-screen flex-col">
      <div className="ioc-rainbow shrink-0" />

      <header className="ioc-header sticky top-0 z-[60] h-[48px] shrink-0">
        <div className="flex h-full items-center gap-0 px-2 py-0 sm:px-6">
          <NavLink
            to="/"
            className="ioc-fg mr-3 hidden shrink-0 cursor-pointer items-center text-[12px] font-light leading-4 tracking-[0.18em] uppercase opacity-80 sm:flex"
          >
            Rogue Agent Detection Demo
          </NavLink>
          <div className="mx-1 hidden h-5 w-px shrink-0 bg-[color:var(--ioc-glass-border)] sm:block" />
          <nav aria-label="Main navigation" className="ioc-scroll ml-1 flex h-full min-w-0 items-stretch overflow-x-auto whitespace-nowrap">
            <NavLink to="/" end className={navLinkClass}>
              Overview
            </NavLink>
            <NavLink to="/applications" end={Boolean(traceViewer)} className={navLinkClass}>
              Applications
              <span className="ioc-faint ml-1 text-[11px] font-light leading-4">
                {applications.length}
              </span>
            </NavLink>
            <Link
              to="/traces"
              aria-current={tracesActive ? "page" : undefined}
              className={navLinkClass({ isActive: tracesActive })}
            >
              Traces
              <span className="ioc-faint ml-1 text-[11px] font-light leading-4">
                {traces.length}
              </span>
            </Link>
            <NavLink to="/investigations" className={navLinkClass}>
              Investigations
              <span className="ioc-faint ml-1 text-[11px] font-light leading-4">
                {investigations.length}
              </span>
            </NavLink>
          </nav>

          <div className="ml-auto flex shrink-0 items-center gap-2">
            {headerAction ?? (
              <>
                <button
                  type="button"
                  onClick={handleResetDemo}
                  className="ioc-btn-ghost"
                >
                  <LuRotateCcw size={14} />
                  Reset demo
                </button>
                <ThemeToggle />
              </>
            )}
          </div>
        </div>
      </header>

      {pageTitle || breadcrumbs?.length || pageActions ? (
        <div className="ioc-page-bar ioc-page-bar-sticky flex w-full items-center gap-3">
          <div className="min-w-0 flex-1">
            {breadcrumbs?.length ? (
              <div className="px-6 py-2">
                <Breadcrumbs items={breadcrumbs} />
              </div>
            ) : pageTitle ? (
              <PageTitle title={pageTitle} />
            ) : null}
          </div>
          {pageActions ? (
            <div className="flex shrink-0 items-center gap-2 px-6 py-2">
              {pageActions}
            </div>
          ) : null}
        </div>
      ) : null}

      <main className="flex w-full flex-1 flex-col">
        <div
          className={
            isFullWidth
              ? "w-full"
              : wideContent
                ? "mx-auto w-[90%] p-6"
                : "mx-auto w-full max-w-[1390px] p-6 xl:max-w-[1680px] 2xl:max-w-[1920px]"
          }
        >
          {children}
        </div>
      </main>
    </div>
  );
}
