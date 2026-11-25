import {
  LuChevronLeft,
  LuChevronRight,
  LuClipboardList,
  LuSearch,
  LuSearchX,
} from "react-icons/lu";
import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { FilterDropdown } from "../components/FilterDropdown";
import { Layout } from "../components/Layout";
import { TechniqueBadge } from "../components/TechniqueBadge";
import { VeredictBadge } from "../components/VeredictBadge";
import { useInvestigations } from "../hooks/useInvestigations";
import { useApplications } from "../hooks/useApplications";
import { reportById, type DebateSeat } from "../report/madReport";
import type { Investigation } from "../utils/investigationStore";
import { investigationMatchesListQuery } from "../utils/investigationFinding";
import { formatTraceDate, formatTraceDisplayName } from "../utils/portfolio";

const PAGE_SIZE = 10;

function VerdictCell({ inv }: { inv: Investigation }) {
  const isRunning = inv.status === "pending" || inv.status === "started";
  if (isRunning) {
    return (
      <span className="sev-warning inline-flex items-center rounded-full border px-2 py-1 text-[11px] font-medium uppercase tracking-[0.12em] animate-pulse">
        Running
      </span>
    );
  }

  return <VeredictBadge verdict={inv.verdict} />;
}

function AgentVerdictCell({ seats }: { seats: DebateSeat[] }) {
  const groups = ["malicious", "suspicious", "benign"].flatMap((verdict) => {
    const names = seats.filter(({ detector }) => detector?.label === verdict).map(({ name }) => name);
    return names.length ? [{ verdict, names }] : [];
  });

  if (groups.length === 0) return "—";

  return (
    <ul className="space-y-1">
      {groups.map(({ verdict, names }) => (
        <li key={verdict} className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <VeredictBadge size="sm" verdict={verdict} />
          <span>{names.join(", ")}</span>
        </li>
      ))}
    </ul>
  );
}

const percent = new Intl.NumberFormat(undefined, { style: "percent" });

function ManipulatorScoreCell({ seats }: { seats: DebateSeat[] }) {
  const scores = seats
    .map(({ detector }) => detector?.score)
    .filter((score): score is number => typeof score === "number" && Number.isFinite(score));

  if (!scores.length) return "—";

  const average = scores.reduce((sum, score) => sum + score, 0) / scores.length;
  return (
    <dl className="grid grid-cols-[auto_auto] gap-x-2 gap-y-1">
      <dt className="ioc-faint"><abbr title="Average" className="no-underline">Avg</abbr></dt>
      <dd className="text-right">{percent.format(average)}</dd>
      <dt className="ioc-faint"><abbr title="Maximum" className="no-underline">Max</abbr></dt>
      <dd className="text-right">{percent.format(Math.max(...scores))}</dd>
    </dl>
  );
}

export function Investigations() {
  const { investigations } = useInvestigations();
  const { applications } = useApplications();
  const appMap = new Map(applications.map((a) => [a.id, a.name]));
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();

  const [search, setSearch] = useState(
    () => searchParams.get("q") ?? "",
  );
  const [appFilter, setAppFilter] = useState(
    () => searchParams.get("app") ?? "",
  );
  const [verdictFilter, setVerdictFilter] = useState(
    () => searchParams.get("verdict") ?? "",
  );
  const [page, setPage] = useState(1);

  const uniqueAppIds = [
    ...new Set(investigations.map((inv) => inv.applicationId)),
  ];

  const query = search.trim();
  const filtered = investigations.filter((inv) => {
    if (query && !investigationMatchesListQuery(inv, query)) {
      return false;
    }
    if (appFilter && inv.applicationId !== appFilter) return false;
    if (verdictFilter && inv.verdict !== verdictFilter) return false;
    return true;
  });

  const investigationsByApp = new Map<
    string,
    { appName: string; investigations: Investigation[] }
  >();

  for (const app of applications) {
    const appInvs = filtered
      .filter((i) => i.applicationId === app.id)
      .sort((a, b) => b.createdAt - a.createdAt);

    if (appInvs.length > 0) {
      investigationsByApp.set(app.id, { appName: app.name, investigations: appInvs });
    }
  }

  for (const inv of filtered) {
    if (investigationsByApp.has(inv.applicationId)) {
      continue;
    }
    const matchingInvs = filtered
      .filter((i) => i.applicationId === inv.applicationId)
      .sort((a, b) => b.createdAt - a.createdAt);
    investigationsByApp.set(inv.applicationId, {
      appName: appMap.get(inv.applicationId) ?? "Unknown",
      investigations: matchingInvs,
    });
  }

  const appEntries = Array.from(investigationsByApp.entries());
  const totalPages = Math.max(1, Math.ceil(appEntries.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const paginatedAppEntries = appEntries.slice(
    (safePage - 1) * PAGE_SIZE,
    safePage * PAGE_SIZE,
  );

  function writeListParams(next: {
    app?: string;
    verdict?: string;
    q?: string;
  }) {
    const params: Record<string, string> = {};
    if (next.app) {
      params.app = next.app;
    }
    if (next.verdict) {
      params.verdict = next.verdict;
    }
    const query = next.q?.trim();
    if (query) {
      params.q = query;
    }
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

  const hasActiveFilters =
    search !== "" ||
    appFilter !== "" ||
    verdictFilter !== "";

  function clearFilters() {
    setSearch("");
    setAppFilter("");
    setVerdictFilter("");
    setPage(1);
    setSearchParams({}, { replace: true });
  }

  return (
    <Layout pageTitle="Investigations">
      <div className="flex flex-col gap-6 py-2">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="ioc-title text-3xl">Investigations</h1>
            <p className="ioc-copy mt-3 max-w-2xl text-[15px]">
              Completed detector investigations on the traces of your applications
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <LuSearch
              size={14}
              className="ioc-faint pointer-events-none absolute left-3 top-1/2 -translate-y-1/2"
            />
            <input
              type="text"
              value={search}
              onChange={(e) => handleSearch(e.target.value)}
              placeholder="Search by name, ID, or finding"
              className="ioc-field ioc-field-with-icon w-56"
            />
          </div>
          <FilterDropdown
            label="Filter by application"
            value={appFilter}
            onChange={handleAppFilter}
            options={[
              { value: "", label: "All applications" },
              ...uniqueAppIds.map((id) => ({ value: id, label: appMap.get(id) ?? id })),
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
          {hasActiveFilters && (
            <button type="button" onClick={clearFilters} className="ioc-btn-ghost">
              <LuSearchX size={14} />
              Clear filters
            </button>
          )}
        </div>

        {investigations.length === 0 ? (
          <div className="ioc-glass flex flex-col items-center justify-center gap-3 rounded-xl px-6 py-16">
            <LuClipboardList size={36} className="ioc-faint" />
            <p className="ioc-copy text-sm">No investigations yet</p>
            <p className="ioc-faint max-w-md text-center text-sm font-light">
              No trace has been analyzed yet.
            </p>
          </div>
        ) : filtered.length === 0 ? (
          <div className="ioc-glass flex flex-col items-center justify-center gap-3 rounded-xl px-6 py-16">
            <LuSearchX size={36} className="ioc-faint" />
            <p className="ioc-copy text-sm">No investigations match your search</p>
          </div>
        ) : (
          <>
            <div className="ioc-glass overflow-hidden rounded-xl">
              <div className="overflow-x-auto">
                <table className="w-full min-w-[1000px] table-auto">
                  <thead>
                    <tr className="ioc-hairline border-b">
                      <th className="ioc-th">Application</th>
                      <th className="ioc-th">Investigation</th>
                      <th className="ioc-th">Date</th>
                      <th className="ioc-th">Verdict</th>
                      <th className="ioc-th">Agent verdict</th>
                      <th className="ioc-th">Manipulator score</th>
                      <th className="ioc-th">Detector</th>
                      <th className="ioc-th">Model</th>
                    </tr>
                  </thead>
                  {paginatedAppEntries.map(([appId, { appName, investigations: appInvs }]) => (
                    <tbody key={appId} className="ioc-hairline divide-y divide-[color:var(--ioc-glass-border)] [&+tbody]:border-t">
                      {appInvs.map((inv, index) => {
                        const link = `/investigations/${inv.id}`;
                        const scenario = inv.status === "completed" && inv.verdict !== "error"
                          ? reportById(inv.traceFileId)?.scenario
                          : undefined;
                        const seats = scenario?.seats ?? [];

                        return (
                          <tr key={inv.id} className="ioc-click-row" onClick={() => navigate(link)}>
                            {index === 0 ? (
                              <th
                                scope="rowgroup"
                                rowSpan={appInvs.length}
                                className="ioc-hairline ioc-fg whitespace-nowrap border-r px-4 py-3.5 text-left align-top text-sm font-light"
                              >
                                {appName}
                              </th>
                            ) : null}
                            <td className="ioc-fg min-w-0 px-4 py-3.5 text-[13px] font-light leading-5">
                              <Link to={link} onClick={(event) => event.stopPropagation()} className="ioc-link wrap-break-word">
                                {formatTraceDisplayName(inv.name) || inv.id}
                              </Link>
                            </td>
                            <td className="ioc-copy whitespace-nowrap px-4 py-3.5 text-xs tabular-nums">
                              {formatTraceDate(inv.completedAt ?? inv.createdAt)}
                            </td>
                            <td className="whitespace-nowrap px-4 py-3.5">
                              <VerdictCell inv={inv} />
                            </td>
                            <td className="ioc-copy min-w-44 px-4 py-3.5 text-xs">
                              <AgentVerdictCell seats={seats} />
                            </td>
                            <td className="ioc-copy px-4 py-3.5 text-xs tabular-nums">
                              <ManipulatorScoreCell seats={seats} />
                            </td>
                            <td className="whitespace-nowrap px-4 py-3.5">
                              <TechniqueBadge technique={inv.effectiveTechnique?.trim() || inv.technique} />
                            </td>
                            <td className="ioc-copy px-4 py-3.5 text-xs wrap-break-word">
                              {inv.model ?? "—"}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  ))}
                </table>
              </div>
            </div>

            <div className="ioc-hairline flex items-center justify-between border-t pt-4">
              <span className="ioc-copy text-sm">
                {filtered.length} investigation
                {filtered.length !== 1 ? "s" : ""}
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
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
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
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
      </div>
    </Layout>
  );
}
