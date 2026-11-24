import { LuRotateCcw } from "react-icons/lu";
import { NavLink } from "react-router-dom";
import { resetInvestigationRuns } from "../cms/investigationRuns";
import { queryClient } from "../query/client";
import { useInvestigations } from "../hooks/useInvestigations";
import { useApplications } from "../hooks/useApplications";
import { useAuth } from "../hooks/useAuth";
import { NotificationCenter } from "./NotificationCenter";
import { NotificationToasts } from "./NotificationToasts";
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
  /** Replaces the default header controls (theme, notifications). */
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
  useAuth({ verifyBackendAuth: true });
  const { investigations } = useInvestigations(undefined, {
    // No backend, so there is no websocket to stream from.
    enableStream: false,
  });
  const { applications } = useApplications();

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
      <NotificationToasts />

      <header className="ioc-header sticky top-0 z-[60] h-[48px] shrink-0">
        <div className="flex h-full items-center gap-0 px-6 py-0">
          <NavLink
            to="/"
            className="ioc-fg mr-3 flex shrink-0 cursor-pointer items-center text-[12px] font-light leading-4 tracking-[0.18em] uppercase opacity-80"
          >
            Rogue Agent Detection Demo
          </NavLink>
          <div className="mx-1 h-5 w-px shrink-0 bg-[color:var(--ioc-glass-border)]" />
          <nav className="ml-1 flex h-full items-stretch">
            <NavLink to="/" end className={navLinkClass}>
              Overview
            </NavLink>
            <NavLink to="/applications" className={navLinkClass}>
              Applications
              <span className="ioc-faint ml-1 text-[11px] font-light leading-4">
                {applications.length}
              </span>
            </NavLink>
            <NavLink to="/investigations" className={navLinkClass}>
              Investigations
              <span className="ioc-faint ml-1 text-[11px] font-light leading-4">
                {investigations.length}
              </span>
            </NavLink>
          </nav>

          <div className="ml-auto flex items-center gap-2">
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
                <NotificationCenter />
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
