import { NavLink } from "react-router-dom";
import { useTraces } from "../hooks/useDetections";
import { Breadcrumbs, type Crumb } from "./Breadcrumbs";
import { PageTitle } from "./PageTitle";
import { ThemeToggle } from "./ThemeToggle";

interface LayoutProps {
  children: React.ReactNode;
  pageTitle?: React.ReactNode;
  breadcrumbs?: Crumb[];
  pageActions?: React.ReactNode;
}

const navLinkClass = ({ isActive }: { isActive: boolean }) =>
  `ioc-nav-link ${isActive ? "ioc-nav-link-active" : ""}`;

export function Layout({
  children,
  pageTitle,
  breadcrumbs,
  pageActions,
}: LayoutProps) {
  const { traces } = useTraces();

  return (
    <div className="ioc-shell flex min-h-screen flex-col">
      <div className="ioc-rainbow shrink-0" />

      <header className="ioc-header sticky top-0 z-[60] h-[48px] shrink-0">
        <div className="flex h-full items-center gap-0 px-6 py-0">
          <NavLink
            to="/applications"
            className="ioc-fg mr-3 flex shrink-0 cursor-pointer items-center text-[12px] font-light leading-4 tracking-[0.18em] uppercase opacity-80"
          >
            Rogue Agent Detection
          </NavLink>
          <div className="mx-1 h-5 w-px shrink-0 bg-[color:var(--ioc-glass-border)]" />
          <nav className="ml-1 flex h-full items-stretch">
            <NavLink to="/applications" className={navLinkClass}>
              Applications
              <span className="ioc-faint ml-1 text-[11px] font-light leading-4">
                1
              </span>
            </NavLink>
            <NavLink to="/investigations" className={navLinkClass}>
              Investigations
              <span className="ioc-faint ml-1 text-[11px] font-light leading-4">
                {traces.length}
              </span>
            </NavLink>
          </nav>

          <div className="ml-auto flex items-center gap-2">
            <ThemeToggle />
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
        <div className="mx-auto w-full max-w-[1390px] p-6 xl:max-w-[1680px] 2xl:max-w-[1920px]">
          {children}
        </div>
      </main>
    </div>
  );
}
