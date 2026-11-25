import { LuLoaderCircle } from "react-icons/lu";
import { useMemo } from "react";
import { useNavigate } from "react-router-dom";
import { CompletedInvestigationsWidget } from "../components/CompletedInvestigationsWidget";
import { HealthBadge } from "../components/HealthBadge";
import { Layout } from "../components/Layout";
import { StatCounter, StatWidget } from "../components/StatWidget";
import { useApplications } from "../hooks/useApplications";
import { useInvestigations } from "../hooks/useInvestigations";
import { useTraceManager } from "../hooks/useTraceManager";
import {
  formatTraceDate,
  getAppPortfolioStats,
  getApplicationInventory,
  getApplicationPurpose,
} from "../utils/portfolio";

export function Applications() {
  const navigate = useNavigate();
  const { applications, loading: appsLoading } = useApplications();
  const { traces, loading: tracesLoading } = useTraceManager();
  const { investigations } = useInvestigations();
  const completedInvestigations = useMemo(
    () => investigations.filter(({ status }) => status === "completed"),
    [investigations],
  );

  const cards = useMemo(
    () =>
      applications
        .map((app) => {
          const appTraces = traces.filter((trace) => trace.appId === app.id);
          const stats = getAppPortfolioStats(appTraces);
          const copy = getApplicationPurpose(app);
          const inventory = getApplicationInventory(app);
          // Newest first, so the head of the list is the run to report on.
          const appInvestigations = completedInvestigations
            .filter((investigation) => investigation.applicationId === app.id)
            .sort(
              (left, right) =>
                (right.completedAt ?? right.createdAt) -
                (left.completedAt ?? left.createdAt),
            );
          return {
            app,
            stats,
            copy,
            inventory,
            investigationCount: appInvestigations.length,
            lastInvestigation: appInvestigations[0],
            hasFlaggedInvestigation: appInvestigations.some(
              ({ verdict }) => verdict === "suspicious" || verdict === "malicious",
            ),
          };
        })
        .sort((left, right) => {
          const byTraces = right.stats.totalTraces - left.stats.totalTraces;
          if (byTraces !== 0) {
            return byTraces;
          }
          return left.app.name.localeCompare(right.app.name);
        }),
    [applications, traces, completedInvestigations],
  );

  return (
    <Layout pageTitle="Applications">
      <div className="flex flex-col gap-8 py-2">
        <div>
          <h1 className="ioc-title text-3xl md:text-4xl">Application portfolio</h1>
          <p className="ioc-copy mt-3 text-[15px]">
            Choose an application to view its traces and start an investigation.
          </p>
        </div>

        <div className="relative z-10 grid grid-cols-2 gap-3 sm:grid-cols-3">
          <StatWidget
            label="Apps"
            value={applications.length}
            description="Agentic applications in this workspace."
          />
          <StatWidget
            label="Traces"
            value={traces.length}
            description="Uploaded traces across applications."
          />
          <CompletedInvestigationsWidget
            completedInvestigations={completedInvestigations}
            description="Completed investigations across applications."
          />
        </div>

        {appsLoading || tracesLoading ? (
          <p className="ioc-faint px-1 py-8 text-center text-sm font-light">
            Loading applications...
          </p>
        ) : cards.length === 0 ? (
          <div className="ioc-glass rounded-xl px-6 py-12 text-center">
            <p className="ioc-copy">No applications yet.</p>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
            {cards.map(
              ({
                app,
                stats,
                copy,
                inventory,
                investigationCount,
                lastInvestigation,
                hasFlaggedInvestigation,
              }) => (
                <article
                  key={app.id}
                  className="ioc-glass ioc-click-card relative z-0 flex h-full flex-col rounded-xl hover:z-20"
                  onClick={() => navigate(`/applications/${app.id}`)}
                >
                  <div className="ioc-hairline flex items-start justify-between gap-3 border-b px-5 py-4">
                    <div>
                      <h2 className="ioc-fg text-[18px] font-light tracking-tight">
                        {app.name}
                      </h2>
                      {copy.shortDescription !== copy.purpose ? (
                        <p className="ioc-copy mt-1 text-[13px]">{copy.shortDescription}</p>
                      ) : null}
                    </div>
                    <div className="flex shrink-0 flex-col items-end gap-2">
                      {stats.pendingTraces ? (
                        <p role="status" className="sev-warning-text inline-flex items-center gap-1.5 text-[12px] font-light">
                          <LuLoaderCircle size={13} className="animate-spin" aria-hidden />
                          {stats.pendingTraces === 1 ? "Running" : `${stats.pendingTraces} running`}
                        </p>
                      ) : (
                        <p className="ioc-faint text-[12px] font-light">
                          {lastInvestigation
                            ? `Last investigation · ${formatTraceDate(
                                lastInvestigation.completedAt ??
                                  lastInvestigation.createdAt,
                              )}`
                            : "No investigation yet"}
                        </p>
                      )}
                      <HealthBadge health={stats.health} />
                    </div>
                  </div>

                <div className="flex flex-1 flex-col px-5 py-4">
                  <p className="ioc-kicker">Description</p>
                  <p className="ioc-copy mt-2 text-[13px]">{copy.purpose}</p>

                  {/* Pushed down so the counter rows line up across cards,
                      whatever length the descriptions above them run to. */}
                  <div className="mt-auto grid grid-cols-2 gap-3 pt-5 sm:grid-cols-3">
                      <StatCounter
                        label="Agents"
                        value={inventory.agents}
                        size="sm"
                        description="The most agents in any one trace of this application."
                      />
                      <StatCounter
                        label="Traces"
                        value={stats.totalTraces}
                        size="sm"
                      />
                      <StatCounter
                        label="Investigations"
                        value={investigationCount}
                        tone={hasFlaggedInvestigation ? "danger" : "default"}
                        size="sm"
                        description="Completed investigations for this application."
                      />
                    </div>
                  </div>
                </article>
              ),
            )}
          </div>
        )}
      </div>
    </Layout>
  );
}
