import { useMemo } from "react";
import { LuArrowLeft, LuLoaderCircle, LuPlay } from "react-icons/lu";
import { useNavigate, useParams } from "react-router-dom";
import { DebateAgentGraph } from "../components/DebateAgentGraph";
import { DemoLocked } from "../components/DemoLocked";
import { HealthBadge } from "../components/HealthBadge";
import { Layout } from "../components/Layout";
import { StatWidget } from "../components/StatWidget";
import { startInvestigation } from "../cms/investigationRuns";
import { useApplications } from "../hooks/useApplications";
import { useInvestigations } from "../hooks/useInvestigations";
import { useTraceManager } from "../hooks/useTraceManager";
import { reportById } from "../report/madReport";
import {
  agentNounForApp,
  debateById,
  minAgentsForApp,
  type DebateSeat,
} from "../utils/madDebates";
import {
  detectionStatusLabel,
  formatTraceDate,
  getAppPortfolioStats,
  getApplicationInventory,
  getApplicationPurpose,
} from "../utils/portfolio";

export function ApplicationDetail() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { applications, loading: appsLoading } = useApplications();
  const { traces, loading: tracesLoading } = useTraceManager();
  const { investigations } = useInvestigations(id, { enableStream: false });

  const application = applications.find((app) => app.id === id);
  const appTraces = useMemo(
    () => traces.filter((trace) => trace.appId === id),
    [traces, id],
  );
  const stats = getAppPortfolioStats(appTraces);
  const inventory = application
    ? getApplicationInventory(application)
    : { agents: 0 };
  const copy = application ? getApplicationPurpose(application) : null;
  const minAgents = id ? minAgentsForApp(id) : 0;
  // Seats are not shared across traces, so the application graph shows as
  // many agents as its largest trace, named as the app names its seats.
  const agentSeats = useMemo<DebateSeat[]>(() => {
    const noun = id ? agentNounForApp(id) : "Agent";
    return Array.from({ length: inventory.agents }, (_, index) => ({
      id: `agent-${index + 1}`,
      name: `${noun} ${index + 1}`,
    }));
  }, [id, inventory.agents]);
  const investigationCount = investigations.filter(
    (investigation) => investigation.applicationId === id,
  ).length;
  const resultMix = [
    {
      label: "Malicious",
      value: stats.suspiciousTraces,
      tone: "danger" as const,
    },
    { label: "Healthy", value: stats.healthyTraces, tone: "success" as const },
  ];

  if (!appsLoading && !application) {
    return (
      <Layout pageTitle="Application">
        <div className="py-10">
          <p className="ioc-copy">Application not found.</p>
          <button
            type="button"
            onClick={() => navigate("/applications")}
            className="ioc-link mt-3 text-sm"
          >
            Back to applications
          </button>
        </div>
      </Layout>
    );
  }

  return (
    <Layout pageTitle={application?.name ?? "Application"}>
      <div className="flex flex-col gap-8 py-2">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div className="max-w-3xl">
            <button
              type="button"
              onClick={() => navigate("/applications")}
              className="ioc-back mb-3"
            >
              <LuArrowLeft size={14} />
              Applications
            </button>
            <div className="flex flex-wrap items-center gap-3">
              <h1 className="ioc-title text-3xl">
                {application?.name ?? "Application"}
              </h1>
            </div>
            <p className="ioc-copy mt-3 text-[15px]">{copy?.purpose}</p>
          </div>
          <DemoLocked>
            <button
              type="button"
              disabled
              className="ioc-btn-primary disabled:opacity-50"
            >
              <LuPlay size={14} />
              Start investigation
            </button>
          </DemoLocked>
        </div>

        <div className="relative z-10 grid grid-cols-2 gap-3 lg:grid-cols-4">
          <StatWidget
            label="Agents"
            value={inventory.agents}
            description="The most agents in any one trace of this application. Click to show them."
            onClick={() =>
              document.getElementById("agents")?.scrollIntoView({
                behavior: "smooth",
                block: "start",
              })
            }
          />
          <StatWidget
            label="Traces"
            value={stats.totalTraces}
            description="All traces in this workspace. Click to show the full list."
            onClick={() =>
              document.getElementById("traces")?.scrollIntoView({
                behavior: "smooth",
                block: "start",
              })
            }
          />
          <StatWidget
            label="Investigations"
            value={investigationCount}
            description="Investigations run against this application."
          />
          <StatWidget
            label="Investigation results"
            value={stats.healthyTraces + stats.suspiciousTraces}
            chart
            description="Verdicts returned so far, split between malicious and healthy."
            segments={resultMix}
          />
        </div>

        {agentSeats.length > 0 ? (
          <section id="agents" className="ioc-glass overflow-hidden rounded-xl">
            <header className="ioc-hairline flex items-start justify-between gap-3 border-b px-4 py-3">
              <div>
                <p className="ioc-kicker">Agents</p>
                <p className="ioc-faint mt-1 text-[12px] font-light">
                  {minAgents === inventory.agents
                    ? `Each trace has ${inventory.agents} agents.`
                    : `Each trace has between ${minAgents} and ${inventory.agents} agents.`}{" "}
                  Open a trace to see its own agents round by round.
                </p>
              </div>
              <p className="ioc-faint text-[12px]">
                {agentSeats.length} agent{agentSeats.length === 1 ? "" : "s"}
              </p>
            </header>
            <div className="mx-auto w-full max-w-md px-4 py-2">
              <DebateAgentGraph
                seats={agentSeats}
                ariaLabel="Agents of this application"
                star
              />
            </div>
          </section>
        ) : null}

        <div id="traces" className="ioc-glass rounded-xl">
          <div className="ioc-hairline border-b px-4 py-3">
            <h2 className="ioc-fg text-[15px] font-light">Traces</h2>
            <p className="ioc-faint mt-1 text-[12px] font-light">
              Agents, collection date, analysis date, investigation status, and
              latest verdict. Open a trace to follow its debate round by round.
            </p>
          </div>

          {tracesLoading ? (
            <p className="ioc-faint px-6 py-8 text-center text-sm font-light">
              Loading traces...
            </p>
          ) : appTraces.length === 0 ? (
            <div className="px-6 py-10 text-center">
              <p className="ioc-copy">
                No traces uploaded for this application yet.
              </p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[1040px] text-[13px]">
                <thead>
                  <tr className="ioc-hairline border-b">
                    {[
                      "Trace",
                      "Agents",
                      "Collection date",
                      "Analysis date",
                      "Investigation status",
                      "Latest verdict",
                      "Evidence",
                    ].map((heading) => (
                      <th key={heading} className="ioc-th">
                        {heading}
                      </th>
                    ))}
                    <th className="ioc-th ioc-th-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[color:var(--ioc-glass-border)]">
                  {appTraces.map((trace) => {
                    const agents =
                      debateById(trace.traceFileId)?.seats.length ?? null;
                    const running =
                      trace.latestStatus === "pending" ||
                      trace.latestStatus === "started";
                    // The report opens only once the run has completed.
                    const reportPath =
                      trace.latestInvestigationId && !running
                        ? `/investigations/${trace.latestInvestigationId}`
                        : null;
                    // A trace with a Rogue Detector prediction can be investigated.
                    const canStart =
                      !trace.latestInvestigationId &&
                      Boolean(reportById(trace.traceFileId)?.scenario.detector);
                    return (
                      <tr
                        key={trace.traceFileId}
                        className="ioc-click-row"
                        onClick={() =>
                          navigate(
                            reportPath ??
                              `/applications/${id}/traces/${trace.traceFileId}`,
                          )
                        }
                      >
                        <td className="ioc-fg max-w-[280px] truncate px-4 py-3 font-light">
                          {trace.traceName}
                        </td>
                        <td className="ioc-copy px-4 py-3 font-light tabular-nums">
                          {agents ?? "—"}
                        </td>
                        <td className="ioc-copy whitespace-nowrap px-4 py-3 font-light">
                          {formatTraceDate(trace.submittedAtMs)}
                        </td>
                        <td className="ioc-copy whitespace-nowrap px-4 py-3 font-light">
                          {formatTraceDate(trace.latestAnalyzedAtMs)}
                        </td>
                        <td
                          className={`px-4 py-3 font-light ${running ? "sev-warning-text" : "ioc-copy"}`}
                        >
                          {running ? (
                            <span className="inline-flex items-center gap-1.5">
                              <LuLoaderCircle
                                size={13}
                                className="animate-spin"
                              />
                              Investigating...
                            </span>
                          ) : (
                            detectionStatusLabel(trace)
                          )}
                        </td>
                        <td className="px-4 py-3">
                          {trace.latestLabel === "malicious" ? (
                            <HealthBadge health="suspicious" />
                          ) : trace.latestLabel === "benign" ? (
                            <HealthBadge health="healthy" />
                          ) : (
                            <HealthBadge health="unanalyzed" />
                          )}
                        </td>
                        <td className="ioc-copy px-4 py-3 font-light tabular-nums">
                          —
                        </td>
                        <td className="px-4 py-3">
                          <div className="flex justify-end gap-1">
                            {canStart ? (
                              <button
                                type="button"
                                onClick={(event) => {
                                  event.stopPropagation();
                                  void startInvestigation(trace.traceFileId);
                                }}
                                className="ioc-link inline-flex items-center gap-1 rounded-md px-2 py-1 text-[12px] font-light hover:bg-[color:var(--ioc-row-hover)]"
                              >
                                <LuPlay size={13} />
                                Start investigation
                              </button>
                            ) : running ? (
                              <span className="sev-warning-text inline-flex items-center gap-1 rounded-md px-2 py-1 text-[12px] font-light">
                                <LuLoaderCircle
                                  size={13}
                                  className="animate-spin"
                                />
                                Running...
                              </span>
                            ) : reportPath ? null : (
                              <DemoLocked>
                                <button
                                  type="button"
                                  disabled
                                  className="ioc-link inline-flex items-center gap-1 rounded-md px-2 py-1 text-[12px] font-light disabled:cursor-not-allowed disabled:opacity-50"
                                >
                                  <LuPlay size={13} />
                                  Start investigation
                                </button>
                              </DemoLocked>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </Layout>
  );
}
