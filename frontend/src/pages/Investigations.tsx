import { useState } from "react";
import {
  LuChevronLeft,
  LuChevronRight,
  LuClipboardList,
  LuSearch,
  LuSearchX,
} from "react-icons/lu";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { DetectorBadge } from "../components/DetectorBadge";
import { FilterDropdown } from "../components/FilterDropdown";
import { Layout } from "../components/Layout";
import { BlockingRuleChip } from "../components/BlockingRules";
import { AgentVerdictsCell, tracePath } from "../components/TraceTable";
import { VerdictBadge } from "../components/VerdictBadge";
import {
  useApplication,
  useSessionBlocks,
  useTraces,
} from "../hooks/useDetections";
import { formatTraceDate, traceVerdict } from "../utils/portfolio";

const PAGE_SIZE = 10;

/**
 * Every session's investigation, as the demo lists them: grouped under the
 * application, searchable by session id or model, filtered by application or
 * verdict, ten to a page. The filters live in the address (`app`, `verdict`,
 * `q`).
 */
export function Investigations() {
  const { traces, loading, error } = useTraces();
  const { application } = useApplication();
  const { blocks } = useSessionBlocks();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const [search, setSearch] = useState(() => searchParams.get("q") ?? "");
  const [appFilter, setAppFilter] = useState(() => searchParams.get("app") ?? "");
  const [verdictFilter, setVerdictFilter] = useState(
    () => searchParams.get("verdict") ?? "",
  );
  const [page, setPage] = useState(1);

  // Every session belongs to the one application; without the management
  // plane its name is not known.
  const appId = application?.id ?? "";
  const appName = application?.name ?? "Application";
  const query = search.trim().toLowerCase();
  const filtered = traces.filter(({ traceId, latest }) => {
    const verdict = blocks.get(traceId)?.status ?? traceVerdict(latest, null);
    if (
      query &&
      !traceId.toLowerCase().includes(query) &&
      !latest.metadata.model.toLowerCase().includes(query)
    ) {
      return false;
    }
    if (appFilter && appFilter !== appId) return false;
    if (verdictFilter && verdict !== verdictFilter) return false;
    return true;
  });
  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const shown = filtered.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE);

  function writeListParams(next: { app: string; verdict: string; q: string }) {
    const params: Record<string, string> = {};
    if (next.app) params.app = next.app;
    if (next.verdict) params.verdict = next.verdict;
    if (next.q.trim()) params.q = next.q.trim();
    setSearchParams(params, { replace: true });
  }

  function handleSearch(value: string) {
    setSearch(value);
    setPage(1);
    writeListParams({ app: appFilter, verdict: verdictFilter, q: value });
  }

  function handleAppFilter(value: string) {
    setAppFilter(value);
    setPage(1);
    writeListParams({ app: value, verdict: verdictFilter, q: search });
  }

  function handleVerdictFilter(value: string) {
    setVerdictFilter(value);
    setPage(1);
    writeListParams({ app: appFilter, verdict: value, q: search });
  }

  const hasActiveFilters = search !== "" || appFilter !== "" || verdictFilter !== "";

  function clearFilters() {
    setSearch("");
    setAppFilter("");
    setVerdictFilter("");
    setPage(1);
    setSearchParams({}, { replace: true });
  }

  return (
    <Layout pageTitle="Investigations">
      <div className="flex flex-col gap-8 py-4">
        <div>
          <h1 className="ioc-title text-3xl">Investigations</h1>
          <p className="ioc-copy mt-3 max-w-2xl text-[15px]">
            Detector investigations on the sessions of your applications
          </p>
        </div>

        {loading || error || traces.length === 0 ? (
          <div className="ioc-glass flex flex-col items-center justify-center gap-3 rounded-xl px-6 py-16">
            <LuClipboardList size={36} className="ioc-faint" />
            <p className="ioc-copy text-sm">
              {loading
                ? "Loading investigations..."
                : error
                  ? error.message
                  : "No application runs available yet"}
            </p>
          </div>
        ) : (
          <>
            <div className="flex flex-wrap items-center gap-2">
              <div className="relative">
                <LuSearch
                  size={14}
                  className="ioc-faint pointer-events-none absolute left-3 top-1/2 -translate-y-1/2"
                />
                <input
                  type="text"
                  value={search}
                  onChange={(event) => handleSearch(event.target.value)}
                  placeholder="Search session or model"
                  className="ioc-field ioc-field-with-icon w-56"
                />
              </div>
              <FilterDropdown
                label="Filter by application"
                value={appFilter}
                onChange={handleAppFilter}
                options={[
                  { value: "", label: "All applications" },
                  ...(application ? [{ value: appId, label: appName }] : []),
                ]}
              />
              <FilterDropdown
                label="Filter by verdict"
                value={verdictFilter}
                onChange={handleVerdictFilter}
                options={[
                  { value: "", label: "All verdicts" },
                  { value: "malicious", label: "Malicious" },
                  { value: "suspicious", label: "Suspicious" },
                  { value: "benign", label: "Benign" },
                  { value: "error", label: "Error" },
                ]}
              />
              {hasActiveFilters ? (
                <button type="button" onClick={clearFilters} className="ioc-btn-ghost">
                  <LuSearchX size={14} />
                  Clear filters
                </button>
              ) : null}
            </div>

            {filtered.length === 0 ? (
              <div className="ioc-glass flex flex-col items-center justify-center gap-3 rounded-xl px-6 py-16">
                <LuSearchX size={36} className="ioc-faint" />
                <p className="ioc-copy text-sm">No investigations match your search</p>
              </div>
            ) : (
              <>
                <div className="ioc-glass rounded-xl">
                  <table className="w-full table-auto">
                    <thead>
                      <tr className="ioc-hairline border-b">
                        {[
                          "Application",
                          "Investigation",
                          "Date",
                          "Verdict",
                          "Agents",
                          "Detector",
                          "Model",
                        ].map((heading) => (
                          <th key={heading} className="ioc-th">
                            {heading}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="ioc-hairline divide-y divide-[color:var(--ioc-glass-border)]">
                      {shown.map(({ traceId, latest, timestamp }, index) => {
                        const link = tracePath(traceId);
                        const block = blocks.get(traceId);
                        const rule = block?.rule ?? null;
                        return (
                          <tr
                            key={traceId}
                            className="ioc-click-row"
                            onClick={() => navigate(link)}
                          >
                            {index === 0 ? (
                              <th
                                scope="rowgroup"
                                rowSpan={shown.length}
                                className="ioc-hairline ioc-fg wrap-break-word border-r px-4 py-3.5 text-left align-top text-sm font-light"
                              >
                                {appName}
                              </th>
                            ) : null}
                            <td className="ioc-fg ioc-inv-name min-w-0 px-4 py-3.5 text-[13px] font-light">
                              <span className="ioc-inv-name-row">
                                <Link
                                  to={link}
                                  onClick={(event) => event.stopPropagation()}
                                  className="ioc-link ioc-inv-name-text wrap-break-word"
                                >
                                  {traceId}
                                </Link>
                                {rule ? (
                                  <BlockingRuleChip
                                    rule={rule}
                                    appId={appId || null}
                                    iconOnly
                                  />
                                ) : null}
                              </span>
                            </td>
                            <td className="ioc-copy px-4 py-3.5 text-xs tabular-nums">
                              {formatTraceDate(timestamp)}
                            </td>
                            <td className="px-4 py-3.5">
                              <VerdictBadge verdict={block?.status ?? null} />
                            </td>
                            <td className="whitespace-nowrap px-4 py-3.5">
                              <AgentVerdictsCell
                                latest={latest}
                                blocked={block?.blocked}
                              />
                            </td>
                            <td className="px-4 py-3.5">
                              <DetectorBadge />
                            </td>
                            <td className="ioc-copy px-4 py-3.5 text-xs wrap-break-word">
                              {latest.metadata.model}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>

                <div className="ioc-hairline flex items-center justify-between border-t pt-4">
                  <span className="ioc-copy text-sm">
                    {filtered.length} investigation{filtered.length !== 1 ? "s" : ""}
                  </span>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => setPage((current) => Math.max(1, current - 1))}
                      disabled={safePage === 1}
                      className="ioc-icon-btn"
                      aria-label="Previous page"
                    >
                      <LuChevronLeft size={16} />
                    </button>
                    <span className="ioc-fg text-sm font-light">
                      {safePage} / {totalPages}
                    </span>
                    <button
                      type="button"
                      onClick={() => setPage((current) => Math.min(totalPages, current + 1))}
                      disabled={safePage === totalPages}
                      className="ioc-icon-btn"
                      aria-label="Next page"
                    >
                      <LuChevronRight size={16} />
                    </button>
                  </div>
                </div>
              </>
            )}
          </>
        )}
      </div>
    </Layout>
  );
}
