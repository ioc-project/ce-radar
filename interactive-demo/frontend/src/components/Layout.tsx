// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

import { useRef, useState } from "react";
import { createPortal } from "react-dom";
import { LuMap, LuRotateCcw } from "react-icons/lu";
import { NavLink, useLocation } from "react-router-dom";
import { resetInvestigationRuns } from "../cms/investigationRuns";
import { queryClient } from "../query/client";
import { forgetWelcomeSeen } from "../utils/welcome";
import { useInvestigations } from "../hooks/useInvestigations";
import { useApplications } from "../hooks/useApplications";
import { useTraceManager } from "../hooks/useTraceManager";
import { Breadcrumbs, type Crumb } from "./Breadcrumbs";
import { PageTitle } from "./PageTitle";
import {
  StartInvestigationButton,
  startInvestigationContext,
  useStartInvestigationFlow,
} from "./StartInvestigationFlow";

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

export function Layout({
  children,
  pageTitle,
  breadcrumbs,
  pageActions,
  isFullWidth = false,
  wideContent: _wideContent = false,
  headerAction,
}: LayoutProps) {
  const { investigations } = useInvestigations();
  const { applications } = useApplications();
  const { traces } = useTraceManager();
  const location = useLocation();
  const startContext = startInvestigationContext(location.pathname, traces);
  const { start: startInvestigation, dialog: investigationDialog } = useStartInvestigationFlow();

  function handleStartAgain() {
    if (!window.confirm("Start again? Every trace goes back to Not analyzed.")) {
      return;
    }
    resetInvestigationRuns();
    forgetWelcomeSeen();
    queryClient.clear();
    try {
      sessionStorage.removeItem("detective-pages-route");
    } catch {
      // Private mode can block sessionStorage; the home redirect still works.
    }
    // Reload the applications home, not the current (often deleted) investigation URL.
    // A hash-only replace does not reload, so reload explicitly: the welcome tour starts over.
    // Keep the current path: the demo can be served from a sub-path (the docs site publishes it at /demo/).
    window.location.replace(`${window.location.pathname}#/applications`);
    window.location.reload();
  }

  function handleInteractiveTour() {
    window.dispatchEvent(new CustomEvent("radar:interactive-tour"));
  }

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

          <div className="ml-auto flex shrink-0 items-center gap-2">
            {headerAction ?? (
              <>
                <button
                  type="button"
                  onClick={handleStartAgain}
                  className="ioc-btn-ghost"
                >
                  <LuRotateCcw size={14} />
                  Start again
                </button>
                <button
                  type="button"
                  data-act="interactive-tour"
                  onClick={handleInteractiveTour}
                  className="ioc-btn-ghost"
                >
                  <LuMap size={14} />
                  Interactive tour
                </button>
                {startContext.visible ? (
                  <StartInvestigationButton
                    dataPreset={startContext.preset}
                    onClick={() => startInvestigation(startContext.preset)}
                  />
                ) : null}
              </>
            )}
          </div>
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

      {investigationDialog}

      <main className="flex w-full flex-1 flex-col">
        <div className={isFullWidth ? "ioc-container" : "ioc-container px-8 py-8"}>
          {children}
        </div>
      </main>
    </div>
  );
}
