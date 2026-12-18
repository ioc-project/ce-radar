import { useNavigate } from "react-router-dom";
import { appRule, useBlockingRules } from "../blocking/rules";
import { uniqueAgents, type BlockedAgent } from "../blocking/runs";
import {
  AgentLabel,
  BlockedBadge,
  BlockingRulesCta,
  PortalTip,
  RuleAppliedCluster,
  roundSpan,
  useHoverTip,
} from "../components/BlockingRules";
import { Layout } from "../components/Layout";
import { StatCounter, StatWidget } from "../components/StatWidget";
import { VerdictBadge } from "../components/VerdictBadge";
import type { TraceStatus } from "../detector/reading";
import {
  useApplication,
  useSessionBlocks,
  useTraces,
} from "../hooks/useDetections";
import {
  formatTraceDate,
  getPortfolioStats,
  resultCount,
} from "../utils/portfolio";

/** "Healthy", as the UX marks an app with nothing malicious or suspicious left. */
function HealthyBadge() {
  return (
    <span className="sev-success inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium uppercase tracking-[0.12em]">
      <span className="sev-dot-success h-1.5 w-1.5 rounded-full" />
      Healthy
    </span>
  );
}

/** The app's health once blocked agents are left out: its worst session, or healthy. */
function appHealth(
  statuses: TraceStatus[],
): "malicious" | "suspicious" | "healthy" | null {
  if (statuses.includes("malicious")) return "malicious";
  if (statuses.includes("suspicious")) return "suspicious";
  return statuses.includes("benign") ? "healthy" : null;
}

/** "Agents blocked": every blocked agent once per app, by severity, listed on hover. */
function AgentsBlockedWidget({
  agents,
  appName,
}: {
  agents: BlockedAgent[];
  appName: string;
}) {
  const navigate = useNavigate();
  const tip = useHoverTip();
  const malicious = agents.filter(
    (agent) => agent.severity === "malicious",
  ).length;
  const suspicious = agents.filter(
    (agent) => agent.severity === "suspicious",
  ).length;
  const none = agents.length === 0;
  return (
    <>
      <button
        ref={(element) => {
          tip.anchorRef.current = element;
        }}
        type="button"
        className="ioc-glass w-full rounded-xl px-4 py-4 text-left transition-[border-color,box-shadow] cursor-pointer hover:border-[color:var(--ioc-kicker)] hover:shadow-[0_0_28px_rgba(4,164,202,0.16)]"
        aria-label={
          none
            ? "Agents blocked: 0"
            : `Agents blocked: ${agents.length}. Malicious ${malicious}. Suspicious ${suspicious}.`
        }
        onClick={() => navigate("/blocked-agents")}
        {...tip.triggerProps}
      >
        <p className="ioc-kicker ioc-stat-label">Agents blocked</p>
        <p
          className={`mt-2 font-light tabular-nums leading-none text-[28px] ${none ? "ioc-faint" : "sev-danger-text"}`}
        >
          {agents.length}
        </p>
        <p className="mt-2 text-[11px] font-light">
          <span
            className={`ioc-blocked-plain is-malicious${malicious ? "" : " is-empty"}`}
          >
            malicious {malicious}
          </span>
          <span className="ioc-faint"> · </span>
          <span
            className={`ioc-blocked-plain is-suspicious${suspicious ? "" : " is-empty"}`}
          >
            suspicious {suspicious}
          </span>
        </p>
      </button>
      <PortalTip tip={tip}>
        {none ? (
          <p className="ioc-copy text-[12px] font-light">
            No agents blocked yet.
          </p>
        ) : (
          <>
            <p className="ioc-kicker">Blocked agents</p>
            <ul className="ioc-portal-tip-list">
              {agents.map((agent) => (
                <li key={agent.index}>
                  <span className="min-w-0">
                    <AgentLabel index={agent.index} />
                    <span className="ioc-faint mt-0.5 block truncate text-[11px]">
                      {appName}
                    </span>
                  </span>
                  <span className="ioc-faint shrink-0 text-[11px]">
                    {roundSpan(agent.fromRound, agent.toRound)}
                  </span>
                </li>
              ))}
            </ul>
          </>
        )}
      </PortalTip>
    </>
  );
}

/**
 * The application portfolio: the multi-agent system our cognition engine is
 * attached to in the management plane, with its name, description and
 * counts, shown even before it has a session. Every session in the store is a
 * session of it. Verdicts leave out the agents a blocking rule stops.
 */
export function Applications() {
  const navigate = useNavigate();
  const traces = useTraces();
  const app = useApplication();
  const { blocks } = useSessionBlocks();
  const sessionRules = Object.fromEntries(
    [...blocks].map(([id, block]) => [id, block.rule]),
  );
  const stats = getPortfolioStats(traces.traces, sessionRules);
  const blockedAgents = uniqueAgents([...blocks.values()]);
  const application = app.application ?? null;
  const rules = useBlockingRules();
  const rule = application ? appRule(application.id, rules) : null;
  const results = resultCount(stats);
  const last = traces.traces[traces.traces.length - 1];
  const health = appHealth([...blocks.values()].map((block) => block.status));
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
        <div className="ioc-blocking-cta-row flex w-full items-start justify-between gap-4">
          <div className="min-w-0">
            <h1 className="ioc-title text-3xl md:text-4xl">
              Application portfolio
            </h1>
            <p className="ioc-copy mt-3 text-[15px]">
              Choose an application to view its sessions and their
              investigations.
            </p>
          </div>
          <BlockingRulesCta />
        </div>

        <div className="relative z-10 grid grid-cols-2 gap-5 lg:grid-cols-4">
          <StatWidget
            label="Apps"
            value={application ? 1 : 0}
            description="Agentic applications watched by our cognition engine."
          />
          <StatWidget
            label="Sessions"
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
              ...(stats.error > 0
                ? [{ label: "Error", value: stats.error }]
                : []),
            ]}
          />
          <AgentsBlockedWidget
            agents={blockedAgents}
            appName={application?.name ?? "Application"}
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
                  {rule ? (
                    <div className="mt-2">
                      <RuleAppliedCluster
                        rule={rule}
                        appId={application.id}
                        agents={blockedAgents}
                      />
                    </div>
                  ) : null}
                </div>
                <div className="flex shrink-0 flex-col items-end gap-2">
                  <p className="ioc-faint text-[12px] font-light">
                    {last
                      ? `Last investigation · ${formatTraceDate(last.timestamp)}`
                      : "No investigation yet"}
                  </p>
                  {health === "healthy" ? (
                    <HealthyBadge />
                  ) : health ? (
                    <VerdictBadge verdict={health} />
                  ) : last ? (
                    <VerdictBadge
                      verdict={blocks.get(last.traceId)?.status ?? null}
                    />
                  ) : null}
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
                <div className="mt-auto grid grid-cols-2 gap-3 pt-5 sm:grid-cols-4">
                  <StatCounter
                    label="Agents"
                    value={application.agents}
                    size="sm"
                    description="The agents of this application in the management plane."
                  />
                  <StatCounter
                    label="Sessions"
                    value={stats.traces}
                    size="sm"
                  />
                  <StatCounter
                    label="Investigations"
                    value={results}
                    tone={stats.malicious + stats.suspicious > 0 ? "danger" : "default"}
                    size="sm"
                    description={`Sessions with an outcome: ${stats.malicious} malicious, ${stats.suspicious} suspicious, ${stats.benign} benign${stats.error ? `, ${stats.error} error` : ""}.`}
                  />
                  <div>
                    <p className="ioc-kicker">Blocked agents</p>
                    <p className="mt-2 font-light leading-none">
                      <BlockedBadge agents={blockedAgents} size="sm" />
                    </p>
                  </div>
                </div>
              </div>
            </article>
          </div>
        )}
      </div>
    </Layout>
  );
}
