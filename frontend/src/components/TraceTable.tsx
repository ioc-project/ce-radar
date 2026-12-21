import { Link, useNavigate } from "react-router-dom";
import type { TraceSummary } from "../detector/source";
import type { DetectionResult } from "../detector/types";
import {
  agentName,
  agentVerdict,
  percent,
  VERDICTS,
} from "../detector/reading";
import { formatTraceDate } from "../utils/portfolio";
import type { SessionBlock } from "../blocking/blocked";
import { BlockedBadge, CompactCount, worstSeverity } from "./BlockingRules";
import { VerdictBadge } from "./VerdictBadge";

/** Where a trace's detection page lives; session ids may carry ":" or "/". */
export function tracePath(traceId: string): string {
  return `/investigations/${encodeURIComponent(traceId)}`;
}

/** The agents behind a count, with their P(manipulator). */
function AgentScores({ agents }: { agents: DetectionResult["agents"] }) {
  return (
    <ul className="mt-2 space-y-1.5">
      {agents.map((agent) => (
        <li
          key={agent.index}
          className="flex items-baseline justify-between gap-4"
        >
          <span>{agentName(agent.index)}</span>
          <span className="tabular-nums">
            {percent(agent.scores?.manipulator)}
          </span>
        </li>
      ))}
    </ul>
  );
}

/**
 * How many agents the latest result gives each verdict, in the UX's compact
 * counts ("● 4"), the agents and their P(manipulator) on hover. Agents a
 * blocking rule stops are counted apart ("⊘ 2"), unless `hideBlocked`.
 * `showEmpty` also lists the verdicts nobody has, once someone is scored.
 */
export function AgentVerdictsCell({
  latest,
  showEmpty = false,
  blocked,
  hideBlocked = false,
}: {
  latest: DetectionResult;
  showEmpty?: boolean;
  /** Agents a blocking rule stops. */
  blocked?: Set<number>;
  hideBlocked?: boolean;
}) {
  const stopped = latest.agents.filter((agent) => blocked?.has(agent.index));
  const groups = VERDICTS.map((verdict) => ({
    verdict,
    agents: latest.agents.filter(
      (agent) => agentVerdict(agent) === verdict && !blocked?.has(agent.index),
    ),
  })).filter(({ agents }) => showEmpty || agents.length);
  const scored = groups.some(({ agents }) => agents.length) || stopped.length;
  if (!scored) return <span className="ioc-faint">—</span>;
  return (
    <ul className="ioc-inv-agent-counts">
      {groups.map(({ verdict, agents }) => (
        <li key={verdict}>
          <CompactCount
            kind={verdict}
            count={agents.length}
            label={verdict}
            empty={!agents.length}
          >
            {agents.length ? <AgentScores agents={agents} /> : null}
          </CompactCount>
        </li>
      ))}
      {stopped.length && !hideBlocked ? (
        <li>
          <CompactCount
            kind="blocked"
            count={stopped.length}
            label="blocked"
            tone={
              stopped.some((agent) => agentVerdict(agent) === "malicious")
                ? "malicious"
                : "suspicious"
            }
          >
            <AgentScores agents={stopped} />
          </CompactCount>
        </li>
      ) : null}
    </ul>
  );
}

/**
 * The application's sessions, one row each, in the UX's columns, read off the
 * latest result: its agents, the round it was made after, when the store
 * wrote it (`timestamp`), the agents a blocking rule stops and, when there
 * are some, that same write as the last block, and its verdict (blocked
 * agents left out). A row opens the session's investigation.
 */
export function TraceTable({
  traces,
  blocks,
}: {
  traces: TraceSummary[];
  blocks: Map<string, SessionBlock>;
}) {
  const navigate = useNavigate();

  return (
    <div id="sessions" className="ioc-glass overflow-hidden rounded-xl">
      <div className="ioc-hairline border-b px-4 py-3">
        <h2 className="ioc-fg text-[15px] font-light">Sessions</h2>
      </div>
      {traces.length === 0 ? (
        <div className="px-6 py-10 text-center">
          <p className="ioc-copy">No sessions for this application yet.</p>
        </div>
      ) : (
        <table className="w-full text-[13px]">
          <thead>
            <tr className="ioc-hairline border-b">
              {[
                "Session",
                "Agents",
                "No. rounds",
                "Date",
                "No. blocked agents",
                "Last blocked agent",
                "Latest verdict",
              ].map((heading) => (
                <th key={heading} className="ioc-th">
                  {heading}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="ioc-hairline divide-y divide-[color:var(--ioc-glass-border)]">
            {traces.map(({ traceId, latest, timestamp }) => {
              const href = tracePath(traceId);
              const block = blocks.get(traceId);
              const stopped = block?.agents ?? [];
              const rowTone = stopped.length ? worstSeverity(stopped) : null;
              return (
                <tr
                  key={traceId}
                  className={`ioc-click-row${rowTone ? ` is-row-blocked is-row-blocked-${rowTone}` : ""}`}
                  onClick={() => navigate(href)}
                >
                  <td className="ioc-fg max-w-[280px] truncate px-4 py-3 font-light" title={traceId}>
                    <Link to={href} onClick={(event) => event.stopPropagation()} className="ioc-link">
                      {traceId}
                    </Link>
                  </td>
                  <td className="ioc-copy px-4 py-3 font-light tabular-nums">
                    {latest.agents.length || "—"}
                  </td>
                  <td className="ioc-copy px-4 py-3 font-light tabular-nums">
                    {latest.decision.round || "—"}
                  </td>
                  <td className="ioc-copy px-4 py-3 font-light">{formatTraceDate(timestamp)}</td>
                  <td className="ioc-copy px-4 py-3 font-light">
                    <BlockedBadge agents={stopped} size="sm" />
                  </td>
                  <td className="ioc-copy px-4 py-3 font-light">
                    {stopped.length ? formatTraceDate(timestamp) : "—"}
                  </td>
                  <td className="ioc-copy px-4 py-3">
                    <VerdictBadge verdict={block?.status ?? null} />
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
