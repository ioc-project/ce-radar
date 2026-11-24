import { useNavigate } from "react-router-dom";
import { APPLICATION } from "../content/application";
import { agentName, isScored } from "../detector/reading";
import type { TraceSummary } from "../detector/source";
import { VerdictBadge } from "./VerdictBadge";

/** Where a trace's detection page lives; trace ids carry ":" and "/". */
export function tracePath(traceId: string): string {
  return `/investigations/${encodeURIComponent(traceId)}`;
}

/**
 * The traces the detector has answered on, one row each, read off the newest
 * response: how far the detection has got, its verdict and the agents it
 * holds as suspects. A row opens the trace's detection page.
 */
export function TraceTable({
  traces,
  showApplication = false,
}: {
  traces: TraceSummary[];
  /** For the list across applications. */
  showApplication?: boolean;
}) {
  const navigate = useNavigate();
  const headings = [
    "Trace",
    ...(showApplication ? ["Application"] : []),
    "Agents",
    "Latest detection",
    "Latest verdict",
    "Suspects",
  ];

  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[880px] text-[13px]">
        <thead>
          <tr className="ioc-hairline border-b">
            {headings.map((heading) => (
              <th key={heading} className="ioc-th">
                {heading}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-[color:var(--ioc-glass-border)]">
          {traces.map(({ traceId, latest }) => {
            const scored = isScored(latest);
            const suspects = latest.decision.suspects;
            return (
              <tr
                key={traceId}
                className="ioc-click-row"
                onClick={() => navigate(tracePath(traceId))}
              >
                <td
                  className="ioc-fg max-w-[420px] truncate px-4 py-3 font-light"
                  title={traceId}
                >
                  {traceId}
                </td>
                {showApplication ? (
                  <td className="ioc-copy whitespace-nowrap px-4 py-3 font-light">
                    {APPLICATION.name}
                  </td>
                ) : null}
                <td className="ioc-copy px-4 py-3 font-light tabular-nums">
                  {latest.agents.length}
                </td>
                <td className="ioc-copy whitespace-nowrap px-4 py-3 font-light">
                  {scored ? `Round ${latest.decision.round}` : "In progress"}
                </td>
                <td className="px-4 py-3">
                  <VerdictBadge
                    verdict={scored ? latest.decision.verdict : null}
                  />
                </td>
                <td
                  className={`px-4 py-3 font-light ${suspects.length ? "sev-danger-text" : "ioc-faint"}`}
                >
                  {scored && suspects.length
                    ? suspects.map(agentName).join(", ")
                    : "—"}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
