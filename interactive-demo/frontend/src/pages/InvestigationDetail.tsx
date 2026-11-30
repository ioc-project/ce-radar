// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

import { useEffect, useMemo } from "react";
import { LuArrowLeft, LuHistory, LuMessagesSquare, LuShield, LuShieldOff } from "react-icons/lu";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { InvestigationFrame } from "../components/InvestigationFrame";
import { Layout } from "../components/Layout";
import { VeredictBadge } from "../components/VeredictBadge";
import { useApplications } from "../hooks/useApplications";
import { useDemoSettings } from "../hooks/useDemoSettings";
import { useInvestigations } from "../hooks/useInvestigations";
import { InvestigationAnalysisHistory } from "../report/InvestigationAnalysisHistory";
import { InvestigationOverview } from "../report/InvestigationOverview";
import { TraceAnalyzePanel } from "../report/TraceAnalyzePanel";
import { reportById, withoutAnswerKey, withoutAttackers } from "../report/madReport";

const VIEWS = [
  { id: "overview", label: "Verdict", href: "?", icon: LuShield },
  { id: "history", label: "Analyze History", href: "?tab=history", icon: LuHistory },
  { id: "trace", label: "Trace", href: "?tab=trace", icon: LuMessagesSquare },
] as const;

export function InvestigationDetail() {
  const { id } = useParams<{ id: string }>();
  const [searchParams] = useSearchParams();
  const requestedTab = searchParams.get("tab") === "impact"
    ? "history"
    : searchParams.get("tab");
  const navigate = useNavigate();
  const { applications } = useApplications();
  const { showCorrectAnswer, showAssignedAttackers } = useDemoSettings();
  const { investigations, loading } = useInvestigations();
  const investigation = investigations.find((inv) => inv.id === id);
  const application = applications.find(
    (app) => app.id === investigation?.applicationId,
  );
  const report = reportById(investigation?.traceFileId);
  const tab = VIEWS.find(({ id }) => id === requestedTab)?.id ?? "overview";
  const isAnalysis = tab !== "overview";
  // What the report says comes from the detection; the labels' ground truth
  // shows only where the presenter switched it on in /settings.
  const scenario = useMemo(() => {
    if (!report) return null;
    let shown = report.scenario;
    if (!showCorrectAnswer) shown = withoutAnswerKey(shown);
    if (!showAssignedAttackers) shown = withoutAttackers(shown);
    return shown;
  }, [report, showCorrectAnswer, showAssignedAttackers]);

  useEffect(() => {
    window.scrollTo({ top: 0, behavior: "auto" });
  }, [id, tab]);

  if (!loading && (!investigation || !report || !scenario)) {
    return (
      <Layout pageTitle="Investigation">
        <div className="flex flex-col items-center justify-center gap-3 px-6 py-16">
          <LuShieldOff size={36} className="ioc-faint" />
          <p className="ioc-copy text-sm">Investigation not found</p>
          <button
            onClick={() => navigate("/investigations")}
            className="ioc-link mt-2 inline-flex items-center gap-1.5 text-sm"
          >
            <LuArrowLeft size={14} />
            Back to Investigations
          </button>
        </div>
      </Layout>
    );
  }

  if (!investigation || !report || !scenario) {
    return (
      <Layout pageTitle="Investigation">
        <p className="ioc-faint py-10 text-center text-sm font-light">
          Loading report...
        </p>
      </Layout>
    );
  }

  const applicationPath = `/applications/${investigation.applicationId}`;
  const running = investigation.status === "started" || investigation.status === "pending";

  return (
    <Layout
      isFullWidth={!running}
      breadcrumbs={[
        { label: "Applications", to: "/applications" },
        { label: application?.name ?? "Application", to: applicationPath },
        { label: "Investigations", to: "/investigations" },
        { label: "Investigation" },
      ]}
    >
      {running ? (
        <p className="ioc-copy text-sm" role="status">Investigating…</p>
      ) : (
        <InvestigationFrame
          key={`${id}-${tab}`}
          heading={(
            <div className="flex flex-col items-start py-2" data-tour="investigation-heading">
              <Link to="/investigations" className="ioc-back mb-3">
                <LuArrowLeft size={14} />
                Investigations
              </Link>
              <div className="flex flex-wrap items-center gap-3">
                <h1 className="ioc-title text-3xl">Investigation</h1>
                {investigation.verdict ? <VeredictBadge verdict={investigation.verdict} /> : null}
              </div>
              {application?.description ? (
                <p className="ioc-copy mt-3 max-w-2xl text-[15px]">{application.description}</p>
              ) : null}
            </div>
          )}
          tabs={(
            <div className="ioc-investigation-tabs" aria-label="Investigation views">
              {VIEWS.map((view) => {
                const Icon = view.icon;
                const historyView = view.id === "history";
                const params = new URLSearchParams(view.href);
                if (view.id === tab) {
                  for (const [name, value] of searchParams) {
                    if (name !== "tab") params.append(name, value);
                  }
                } else if (isAnalysis && view.id !== "overview") {
                  const round = searchParams.get("messageRound") ?? searchParams.get("round");
                  if (round) params.set("round", round);
                  if (historyView) {
                    for (const seat of searchParams.getAll("seat")) params.append("seat", seat);
                  } else {
                    const turn = searchParams.get("turn");
                    if (turn) params.set("turn", turn);
                  }
                }
                return (
                  <Link
                    key={view.id}
                    to={`?${params}`}
                    aria-current={view.id === tab ? "page" : undefined}
                    data-tour={`tab-${view.id}`}
                    className={`ioc-investigation-tab${view.id === tab ? " is-active" : ""}`}
                  >
                    <Icon size={14} aria-hidden />
                    {view.label}
                  </Link>
                );
              })}
            </div>
          )}
        >
          {tab === "trace" ? (
            <TraceAnalyzePanel
              report={{ ...report, scenario }}
              appName={application?.name ?? "Application"}
              scenario={scenario}
              showVerdicts
              focusQuestion={searchParams.get("view") === "question"}
            />
          ) : tab === "overview" ? (
            <InvestigationOverview
              key={id}
              report={{ ...report, scenario }}
              applicationName={application?.name}
              applicationHref={applicationPath}
            />
          ) : (
            <InvestigationAnalysisHistory
              key={`${id}-${tab}`}
              scenario={scenario}
              requestedRound={searchParams.get("round")}
              requestedSeats={searchParams.getAll("seat")}
              requestedTurn={searchParams.get("turn")}
            />
          )}
        </InvestigationFrame>
      )}
    </Layout>
  );
}
