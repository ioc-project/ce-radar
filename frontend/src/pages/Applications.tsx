import { useNavigate } from "react-router-dom";
import { Layout } from "../components/Layout";
import { StatCounter, StatWidget } from "../components/StatWidget";
import { VerdictBadge } from "../components/VerdictBadge";
import { useApplication, useTraces } from "../hooks/useDetections";
import {
  formatTraceDate,
  getPortfolioStats,
  resultCount,
  traceVerdict,
} from "../utils/portfolio";

/**
 * The application portfolio: the multi-agent system our cognition engine is
 * attached to in the management plane, with its name, description and
 * counts, shown even before it has a trace. Every session in the store is a
 * trace of it. The card's badge and date are the last session found.
 */
export function Applications() {
  const navigate = useNavigate();
  const traces = useTraces();
  const app = useApplication();
  const stats = getPortfolioStats(traces.traces);
  const application = app.application ?? null;
  const results = resultCount(stats);
  const last = traces.traces[traces.traces.length - 1];
  const lastVerdict = last ? traceVerdict(last.latest) : null;
  const message = traces.loading
    ? "Loading applications..."
    : traces.error
      ? traces.error.message
      : app.loading
        ? "Loading applications..."
        : app.error
          ? app.error.message
          : application === null
            ? "No app available"
            : null;

  return (
    <Layout pageTitle="Applications">
      <div className="flex flex-col gap-10 py-4">
        <div>
          <h1 className="ioc-title text-3xl md:text-4xl">Application portfolio</h1>
          <p className="ioc-copy mt-3 text-[15px]">
            Choose an application to view its sessions and their investigations.
          </p>
        </div>

        <div className="relative z-10 grid grid-cols-2 gap-5 sm:grid-cols-3">
          <StatWidget
            label="Apps"
            value={application ? 1 : 0}
            description="Agentic applications watched by our cognition engine."
          />
          <StatWidget
            label="Traces"
            value={stats.traces}
            description="Sessions with at least one detection."
          />
          <StatWidget
            label="Investigations"
            value={results}
            chart
            description="The latest verdict of each session."
            segments={[
              { label: "Malicious", value: stats.malicious, tone: "danger" },
              { label: "Suspicious", value: stats.suspicious, tone: "warning" },
              { label: "Benign", value: stats.benign, tone: "success" },
              ...(stats.error > 0 ? [{ label: "Error", value: stats.error }] : []),
            ]}
          />
        </div>

        {message || !application ? (
          <div className="ioc-glass rounded-xl px-6 py-12 text-center">
            <p className="ioc-copy">{message}</p>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
            <article
              className="ioc-glass ioc-click-card relative z-0 flex h-full flex-col rounded-xl hover:z-20"
              onClick={() => navigate(`/applications/${application.id}`)}
            >
              <div className="ioc-hairline flex items-start justify-between gap-3 border-b px-5 py-4">
                <div>
                  <h2 className="ioc-fg text-[18px] font-light tracking-tight">
                    {application.name}
                  </h2>
                </div>
                <div className="flex shrink-0 flex-col items-end gap-2">
                  <p className="ioc-faint text-[12px] font-light">
                    {last
                      ? `Last investigation · ${formatTraceDate(last.timestamp)}`
                      : "No investigation yet"}
                  </p>
                  {last ? <VerdictBadge verdict={lastVerdict} /> : null}
                </div>
              </div>

              <div className="flex flex-1 flex-col px-5 py-4">
                {application.description ? (
                  <>
                    <p className="ioc-kicker">Description</p>
                    <p className="ioc-copy mt-2 text-[13px]">
                      {application.description}
                    </p>
                  </>
                ) : null}

                {/* Pushed down so the counters sit on the card's floor
                    whatever length the description runs to. */}
                <div className="mt-auto grid grid-cols-2 gap-3 pt-5 sm:grid-cols-3">
                  <StatCounter
                    label="Agents"
                    value={application.agents}
                    size="sm"
                    description="The agents of this application in the management plane."
                  />
                  <StatCounter label="Traces" value={stats.traces} size="sm" />
                  <StatCounter
                    label="Investigations"
                    value={results}
                    tone={stats.malicious + stats.suspicious > 0 ? "danger" : "default"}
                    size="sm"
                    description={`Sessions with an outcome: ${stats.malicious} malicious, ${stats.suspicious} suspicious, ${stats.benign} benign${stats.error ? `, ${stats.error} error` : ""}.`}
                  />
                </div>
              </div>
            </article>
          </div>
        )}
      </div>
    </Layout>
  );
}
