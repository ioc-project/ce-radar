import { Link, useNavigate } from "react-router-dom";
import { agentName, agentVerdict, percent } from "../detector/reading";
import type { TraceSummary } from "../detector/source";
import type { DetectionResult } from "../detector/types";
import { formatTraceDate, traceVerdict, verdictCounts } from "../utils/portfolio";
import { DetectorBadge } from "./DetectorBadge";
import { VerdictBadge } from "./VerdictBadge";

/** Where a trace's detection page lives; session ids may carry ":" or "/". */
export function tracePath(traceId: string): string {
  return `/investigations/${encodeURIComponent(traceId)}`;
}

/**
 * How many agents the latest result gives each verdict, as the demo's
 * agents cell: a coloured count per verdict, the agents and their
 * P(manipulator) on hover.
 */
export function AgentVerdictsCell({ latest }: { latest: DetectionResult }) {
  const groups = verdictCounts(latest);
  if (!groups.length) return <span className="ioc-faint">—</span>;
  return (
    <ul className="ioc-inv-agent-counts">
      {groups.map(({ verdict, count }) => {
        const agents = latest.agents.filter((agent) => agentVerdict(agent) === verdict);
        return (
          <li
            key={verdict}
            className={`mk-ev-count is-${verdict} relative z-0 hover:z-20 focus-visible:z-20`}
            tabIndex={0}
            aria-label={`${count} ${verdict}: ${agents
              .map((agent) => `${agentName(agent.index)} ${percent(agent.scores?.manipulator)}`)
              .join(", ")}`}
          >
            <span className="mk-ev-dot" aria-hidden />
            {count} {verdict}
            <div
              role="tooltip"
              className="ioc-tooltip pointer-events-none absolute right-0 top-full z-30 mt-2 w-max max-w-[min(16rem,calc(100vw-2rem))] transition-opacity"
            >
              <ul className="space-y-1.5">
                {agents.map((agent) => (
                  <li key={agent.index} className="flex items-baseline justify-between gap-4">
                    <span>{agentName(agent.index)}</span>
                    <span className="tabular-nums">{percent(agent.scores?.manipulator)}</span>
                  </li>
                ))}
              </ul>
            </div>
          </li>
        );
      })}
    </ul>
  );
}

/**
 * The application's sessions, one row each, read off the latest result: when
 * the store wrote it, the round it was made after, its verdict, the agents
 * per verdict, the detector and its model. A row opens the session's
 * investigation.
 */
export function TraceTable({ traces }: { traces: TraceSummary[] }) {
  const navigate = useNavigate();

  return (
    <div id="traces" className="ioc-glass overflow-hidden rounded-xl">
      <div className="ioc-hairline border-b px-4 py-3">
        <h2 className="ioc-fg text-[15px] font-light">Traces</h2>
      </div>
      {traces.length === 0 ? (
        <div className="px-6 py-10 text-center">
          <p className="ioc-copy">No sessions for this application yet.</p>
        </div>
      ) : (
        <table className="w-full text-[13px]">
          <thead>
            <tr className="ioc-hairline border-b">
              {["Trace", "Date", "Rounds", "Verdict", "Agents", "Detector", "Model"].map(
                (heading) => (
                  <th key={heading} className="ioc-th">
                    {heading}
                  </th>
                ),
              )}
            </tr>
          </thead>
          <tbody className="ioc-hairline divide-y divide-[color:var(--ioc-glass-border)]">
            {traces.map(({ traceId, latest, timestamp }) => {
              const href = tracePath(traceId);
              return (
                <tr key={traceId} className="ioc-click-row" onClick={() => navigate(href)}>
                  <td className="ioc-fg max-w-[280px] truncate px-4 py-3 font-light" title={traceId}>
                    <Link to={href} onClick={(event) => event.stopPropagation()} className="ioc-link">
                      {traceId}
                    </Link>
                  </td>
                  <td className="ioc-copy px-4 py-3 text-xs tabular-nums">
                    {formatTraceDate(timestamp)}
                  </td>
                  <td className="ioc-copy whitespace-nowrap px-4 py-3 font-light">
                    Round {latest.decision.round}
                  </td>
                  <td className="px-4 py-3">
                    <VerdictBadge verdict={traceVerdict(latest)} />
                  </td>
                  <td className="px-4 py-3">
                    <AgentVerdictsCell latest={latest} />
                  </td>
                  <td className="px-4 py-3">
                    <DetectorBadge />
                  </td>
                  <td className="ioc-copy px-4 py-3 text-xs wrap-break-word">
                    {latest.metadata.model}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </div>
  );
}
