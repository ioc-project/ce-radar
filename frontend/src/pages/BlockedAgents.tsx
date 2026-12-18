import { LuShieldOff } from "react-icons/lu";
import { Link, useNavigate } from "react-router-dom";
import { anyRuleActive, useBlockingRules } from "../blocking/rules";
import {
  AgentLabel,
  BlockingTabs,
  roundSpan,
} from "../components/BlockingRules";
import { DetectorBadge } from "../components/DetectorBadge";
import { Layout } from "../components/Layout";
import { tracePath } from "../components/TraceTable";
import { VerdictBadge } from "../components/VerdictBadge";
import { useApplication, useSessionBlocks } from "../hooks/useDetections";
import { formatTraceDate } from "../utils/portfolio";

/**
 * Blocked agents, as the UX: every agent a session's rule stops (the rule in
 * force when this browser first saw the session), with the rounds it is
 * blocked for, grouped under the application. Shown here only: nothing is
 * pushed to the stack yet.
 */
export function BlockedAgents() {
  const rules = useBlockingRules();
  const navigate = useNavigate();
  const { traces, blocks } = useSessionBlocks();
  const { application } = useApplication();
  const appName = application?.name ?? "Application";
  const rows = traces.flatMap(({ traceId, timestamp }) =>
    (blocks.get(traceId)?.agents ?? []).map((agent) => ({
      ...agent,
      timestamp,
    })),
  );

  return (
    <Layout pageTitle="Blocked agents">
      <div className="flex flex-col gap-8 py-4">
        <div>
          <h1 className="ioc-title text-3xl md:text-4xl">Blocked agents</h1>
          <p className="ioc-copy mt-3 max-w-2xl text-[15px]">
            Agents stopped on an investigation once a blocking rule is on.
            Sessions keep running; blocked agents appear here.
          </p>
        </div>
        <BlockingTabs />
        {anyRuleActive(rules) && rows.length ? (
          <div className="ioc-glass rounded-xl">
            <table className="w-full table-auto">
              <thead>
                <tr className="ioc-hairline border-b">
                  {[
                    "Application",
                    "Agent",
                    "Session",
                    "Round",
                    "Detection",
                    "Date",
                    "Detector",
                  ].map((heading) => (
                    <th key={heading} className="ioc-th">
                      {heading}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="ioc-hairline divide-y divide-[color:var(--ioc-glass-border)]">
                {rows.map((row, index) => {
                  const link = tracePath(row.traceId);
                  return (
                    <tr
                      key={`${row.traceId}-${row.index}`}
                      className="ioc-click-row"
                      onClick={() => navigate(link)}
                    >
                      {index === 0 ? (
                        <th
                          scope="rowgroup"
                          rowSpan={rows.length}
                          className="ioc-hairline ioc-fg wrap-break-word border-r px-4 py-3.5 text-left align-top text-sm font-light"
                        >
                          {appName}
                        </th>
                      ) : null}
                      <td className="ioc-fg px-4 py-3.5 text-[13px] font-light">
                        <AgentLabel index={row.index} />
                      </td>
                      <td className="ioc-fg min-w-0 px-4 py-3.5 text-[13px] font-light leading-5">
                        <Link
                          to={link}
                          onClick={(event) => event.stopPropagation()}
                          className="ioc-link wrap-break-word"
                        >
                          {row.traceId}
                        </Link>
                      </td>
                      <td className="ioc-copy px-4 py-3.5 text-[13px] font-light">
                        {roundSpan(row.fromRound, row.toRound)}
                      </td>
                      <td className="px-4 py-3.5">
                        <VerdictBadge verdict={row.severity} />
                      </td>
                      <td className="ioc-copy px-4 py-3.5 text-xs tabular-nums">
                        {formatTraceDate(row.timestamp)}
                      </td>
                      <td className="px-4 py-3.5">
                        <DetectorBadge />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="ioc-glass flex flex-col items-center justify-center gap-3 rounded-xl px-6 py-16">
            <LuShieldOff size={36} className="ioc-faint" />
            {anyRuleActive(rules) ? (
              <>
                <p className="ioc-copy text-sm">No blocked agents yet</p>
                <p className="ioc-faint max-w-md text-center text-sm font-light">
                  Set a blocking rule. New sessions pick it up and blocked
                  agents appear here.
                </p>
              </>
            ) : (
              <>
                <p className="ioc-copy text-sm">No blocking rule yet</p>
                <p className="ioc-faint max-w-md text-center text-sm font-light">
                  Choose which detections block agents, then they appear here.
                </p>
                <Link to="/blocking-rules" className="ioc-btn-ghost mt-2">
                  Blocking rules
                </Link>
              </>
            )}
          </div>
        )}
      </div>
    </Layout>
  );
}
