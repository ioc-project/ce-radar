import { useRef, useState } from "react";
import { createPortal } from "react-dom";
import { NavLink, useLocation } from "react-router-dom";
import { appRule, EMPTY_RULES, useStoredRules } from "../blocking/rules";
import { uniqueAgents, useRecordSessions } from "../blocking/runs";
import {
  useApplication,
  useSessionBlocks,
  useTraces,
} from "../hooks/useDetections";
import { Breadcrumbs, type Crumb } from "./Breadcrumbs";
import { PageTitle } from "./PageTitle";

interface LayoutProps {
  children: React.ReactNode;
  pageTitle?: React.ReactNode;
  breadcrumbs?: Crumb[];
  pageActions?: React.ReactNode;
  isFullWidth?: boolean;
}

const navLinkClass = ({ isActive }: { isActive: boolean }) =>
  `ioc-nav-link ${isActive ? "ioc-nav-link-active" : ""}`;

export const BRAND_TITLE = "Rogue Agents Detection, Attribution, and Response";

function BrandMark() {
  const ref = useRef<HTMLAnchorElement>(null);
  const [tip, setTip] = useState<{ top: number; left: number } | null>(null);

  function open() {
    const brand = ref.current;
    if (!brand) {
      return;
    }
    const rect = brand.getBoundingClientRect();
    const headerBottom =
      brand.closest("header")?.getBoundingClientRect().bottom ?? rect.bottom;
    setTip({ top: headerBottom + 8, left: rect.left });
  }

  return (
    <>
      <NavLink
        ref={ref}
        to="/applications"
        aria-label={BRAND_TITLE}
        className="ioc-brand mr-3 hidden shrink-0 cursor-pointer items-center sm:flex"
        onMouseEnter={open}
        onMouseLeave={() => setTip(null)}
        onFocus={open}
        onBlur={() => setTip(null)}
      >
        RADAR
      </NavLink>
      {tip && typeof document !== "undefined"
        ? createPortal(
            <span
              role="tooltip"
              className="ioc-tooltip ioc-brand-tip"
              style={{ top: tip.top, left: tip.left }}
            >
              {BRAND_TITLE}
            </span>,
            document.body,
          )
        : null}
    </>
  );
}

/** The demo's shell: header, page bar and content, without its presenter controls. */
export function Layout({
  children,
  pageTitle,
  breadcrumbs,
  pageActions,
  isFullWidth = false,
}: LayoutProps) {
  const { traces, loading } = useTraces();
  const { application, error: applicationError } = useApplication();
  const storedRules = useStoredRules().data;
  const rules = storedRules?.rules ?? EMPTY_RULES;
  const { blocks } = useSessionBlocks();
  // A new session runs under the rule in force on its app now: recorded only
  // once the rules are read, or it would keep "no rule" for good.
  useRecordSessions(
    traces,
    !loading &&
      storedRules !== undefined &&
      (application !== undefined || applicationError !== null),
    application ? appRule(application.id, rules) : rules.general,
  );
  const blockedCount = uniqueAgents([...blocks.values()]).length;
  // Our cognition engine's application, once the management plane has it.
  const applications = application ? 1 : 0;
  const { pathname } = useLocation();
  const blockingOpen =
    pathname === "/blocked-agents" || pathname === "/blocking-rules";

  return (
    <div className="ioc-shell flex min-h-screen flex-col">
      <div className="ioc-rainbow shrink-0" />

      <header className="ioc-header sticky top-0 z-[60] h-[48px] shrink-0">
        <div className="ioc-container flex h-full items-center gap-0 px-2 py-0 sm:px-6">
          <BrandMark />
          <div className="mx-1 hidden h-5 w-px shrink-0 bg-[color:var(--ioc-glass-border)] sm:block" />
          <nav aria-label="Main navigation" className="ioc-scroll ml-1 flex h-full min-w-0 items-stretch overflow-x-auto whitespace-nowrap">
            <NavLink to="/applications" className={navLinkClass}>
              Applications
              <span className="ioc-faint ml-1 text-[11px] font-light leading-4">
                {applications}
              </span>
            </NavLink>
            <NavLink to="/investigations" className={navLinkClass}>
              Investigations
              <span className="ioc-faint ml-1 text-[11px] font-light leading-4">
                {traces.length}
              </span>
            </NavLink>
            <NavLink
              to="/blocked-agents"
              className={() =>
                `ioc-nav-link ${blockingOpen ? "ioc-nav-link-active" : ""}`
              }
            >
              Blocked agents
              <span className="ioc-faint ml-1 text-[11px] font-light leading-4">
                {blockedCount}
              </span>
            </NavLink>
          </nav>
        </div>
      </header>

      {pageTitle || breadcrumbs?.length || pageActions ? (
        <div className="ioc-page-bar ioc-page-bar-sticky">
          <div className="ioc-container flex w-full items-center gap-3">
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
        </div>
      ) : null}

      <main className="flex w-full flex-1 flex-col">
        <div className={isFullWidth ? "ioc-container" : "ioc-container px-8 py-8"}>
          {children}
        </div>
      </main>
    </div>
  );
}
