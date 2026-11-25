import { LuLoaderCircle, LuPlay } from "react-icons/lu";
import { Link, useNavigate } from "react-router-dom";
import { startInvestigation } from "../cms/investigationRuns";
import { reportById } from "../report/madReport";
import type { TraceManagerRow } from "../utils/traceManagerRow";
import { debateById } from "../utils/madDebates";
import { detectionStatusLabel, formatTraceDate } from "../utils/portfolio";
import { DemoLocked } from "./DemoLocked";
import { VeredictBadge } from "./VeredictBadge";

type TraceListProps = { loading: boolean } & (
  | { traces: readonly TraceManagerRow[]; applicationGroups?: never }
  | { traces?: never; applicationGroups: readonly (readonly TraceManagerRow[])[] }
);

export function TraceList({ traces = [], applicationGroups, loading }: TraceListProps) {
  const navigate = useNavigate();
  const showApplication = applicationGroups !== undefined;
  const groups = applicationGroups ?? (traces.length > 0 ? [traces] : []);

  return (
    <div id="traces" className="ioc-glass overflow-hidden rounded-xl">
      {!showApplication ? (
        <div className="ioc-hairline border-b px-4 py-3">
          <h2 className="ioc-fg text-[15px] font-light">Traces</h2>
        </div>
      ) : null}

      {loading ? (
        <p className="ioc-faint px-6 py-8 text-center text-sm font-light">
          Loading traces...
        </p>
      ) : groups.length === 0 ? (
        <div className="px-6 py-10 text-center">
          <p className="ioc-copy">
            {showApplication ? "No traces available." : "No traces uploaded for this application yet."}
          </p>
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className={`w-full text-[13px] ${showApplication ? "min-w-[1160px]" : "min-w-[1040px]"}`}>
            <thead>
              <tr className="ioc-hairline border-b">
                {[
                  ...(showApplication ? ["Application"] : []),
                  "Trace",
                  "Agents",
                  "Generation Date",
                  "Investigation Date",
                  "Investigation Status",
                  "Latest verdict",
                  "Trace preview",
                ].map((heading) => (
                  <th key={heading} className="ioc-th">
                    {heading}
                  </th>
                ))}
                <th className="ioc-th ioc-th-right">Investigation</th>
              </tr>
            </thead>
            {groups.map((group) => (
              <tbody key={group[0]?.appId ?? "unassigned"} className="ioc-hairline divide-y divide-[color:var(--ioc-glass-border)] [&+tbody]:border-t">
                {group.map((trace, index) => {
                  const traceHref = `/applications/${trace.appId}/traces/${encodeURIComponent(trace.traceFileId)}`;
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
                  // Traces with a saved verdict can be investigated.
                  const canStart =
                    !trace.latestInvestigationId &&
                    Boolean(reportById(trace.traceFileId)?.scenario.detector);
                  return (
                    <tr
                      key={`${trace.appId}-${trace.traceFileId}`}
                      className="ioc-click-row"
                      onClick={() => navigate(traceHref)}
                    >
                      {showApplication && index === 0 ? (
                        <th
                          scope="rowgroup"
                          rowSpan={group.length}
                          className="ioc-hairline ioc-fg whitespace-nowrap border-r px-4 py-3.5 text-left align-top text-sm font-light"
                        >
                          {trace.appName ?? "—"}
                        </th>
                      ) : null}
                      <td
                        className={`ioc-fg max-w-[280px] px-4 py-3 font-light ${trace.traceName === trace.traceFileId ? "truncate" : "wrap-break-word"}`}
                        title={trace.traceName}
                      >
                        <Link to={traceHref} onClick={(event) => event.stopPropagation()} className="ioc-link">
                          {trace.traceName}
                        </Link>
                      </td>
                      <td className="ioc-copy px-4 py-3 font-light tabular-nums">
                        {agents ?? "—"}
                      </td>
                      <td className="ioc-copy whitespace-nowrap px-4 py-3 font-light">
                        {trace.submittedAtMs > 0 ? formatTraceDate(trace.submittedAtMs) : null}
                      </td>
                      <td className="ioc-copy whitespace-nowrap px-4 py-3 font-light">
                        {formatTraceDate(trace.latestAnalyzedAtMs)}
                      </td>
                      <td
                        className={`px-4 py-3 font-light ${running ? "sev-warning-text" : "ioc-copy"}`}
                      >
                        {running ? (
                          <span role="status" className="inline-flex items-center gap-1.5">
                            <LuLoaderCircle
                              size={13}
                              className="animate-spin"
                              aria-hidden
                            />
                            Running
                          </span>
                        ) : (
                          detectionStatusLabel(trace)
                        )}
                      </td>
                      <td className="ioc-copy px-4 py-3">
                        {trace.latestLabel ? <VeredictBadge verdict={trace.latestLabel} /> : "—"}
                      </td>
                      <td className="px-4 py-3">
                        <Link
                          to={traceHref}
                          onClick={(event) => event.stopPropagation()}
                          className="ioc-btn-ghost inline-flex whitespace-nowrap rounded-md px-2 py-1 text-[12px] font-light"
                        >
                          View trace
                        </Link>
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex justify-end gap-1">
                          {reportPath ? (
                            <Link
                              to={reportPath}
                              onClick={(event) => event.stopPropagation()}
                              className="ioc-btn-ghost inline-flex whitespace-nowrap rounded-md px-2 py-1 text-[12px] font-light"
                            >
                              View investigation
                            </Link>
                          ) : canStart ? (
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
                          ) : running ? null : (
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
            ))}
          </table>
        </div>
      )}
    </div>
  );
}
