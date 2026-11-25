import { LuChevronLeft, LuChevronRight, LuSearch, LuSearchX } from "react-icons/lu";
import { useSearchParams } from "react-router-dom";
import { FilterDropdown } from "../components/FilterDropdown";
import { Layout } from "../components/Layout";
import { TraceList } from "../components/TraceList";
import { useTraceManager } from "../hooks/useTraceManager";
import { detectionStatusLabel } from "../utils/portfolio";

const APPLICATIONS_PER_PAGE = 10;

export function Traces() {
  const { traces, loading } = useTraceManager();
  const [params, setParams] = useSearchParams();
  const search = params.get("q") ?? "";
  const application = params.get("app") ?? "";
  const status = params.get("status") ?? "";
  const verdict = params.get("verdict") ?? "";
  const query = search.trim().toLowerCase();
  const applications = new Map(traces.flatMap(({ appId, appName }) =>
    appId ? [[appId, appName ?? appId] as const] : []));
  const filtered = traces.filter((trace) =>
    (!query || [trace.traceName, trace.appName].some((field) => field?.toLowerCase().includes(query)))
    && (!application || trace.appId === application)
    && (!status || detectionStatusLabel(trace) === status)
    && (!verdict || trace.latestLabel === verdict));
  const tracesByApplication = new Map<string | null, typeof filtered>();
  for (const trace of filtered) {
    const group = tracesByApplication.get(trace.appId);
    if (group) group.push(trace);
    else tracesByApplication.set(trace.appId, [trace]);
  }
  const groups = [...tracesByApplication.values()];
  const totalPages = Math.max(1, Math.ceil(groups.length / APPLICATIONS_PER_PAGE));
  const requestedPage = Number.parseInt(params.get("page") ?? "", 10) || 1;
  const page = Math.min(totalPages, Math.max(1, requestedPage));
  const visibleGroups = groups.slice((page - 1) * APPLICATIONS_PER_PAGE, page * APPLICATIONS_PER_PAGE);

  function setListParam(key: string, value: string) {
    setParams((current) => {
      const next = new URLSearchParams(current);
      if (value) next.set(key, value);
      else next.delete(key);
      if (key !== "page") next.delete("page");
      return next;
    }, { replace: true });
  }

  return (
    <Layout pageTitle="Traces">
      <div className="flex flex-col gap-6 py-2">
        <div>
          <h1 className="ioc-title text-3xl">Traces</h1>
          <p className="ioc-copy mt-3 max-w-2xl text-[15px]">
            Recorded debates across your applications.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <LuSearch size={14} aria-hidden className="ioc-faint pointer-events-none absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="search"
              aria-label="Search traces"
              value={search}
              onChange={(event) => setListParam("q", event.target.value)}
              placeholder="Search by name, ID, or application"
              className="ioc-field ioc-field-with-icon w-64"
            />
          </div>
          <FilterDropdown
            label="Filter by application"
            value={application}
            onChange={(value) => setListParam("app", value)}
            options={[
              { value: "", label: "All applications" },
              ...[...applications].map(([id, name]) => ({ value: id, label: name })),
            ]}
          />
          <FilterDropdown
            label="Filter by status"
            value={status}
            onChange={(value) => setListParam("status", value)}
            options={[
              { value: "", label: "All statuses" },
              ...["Not analyzed", "Running", "Completed", "Failed"].map((label) => ({ value: label, label })),
            ]}
          />
          <FilterDropdown
            label="Filter by verdict"
            value={verdict}
            onChange={(value) => setListParam("verdict", value)}
            options={[
              { value: "", label: "All verdicts" },
              { value: "benign", label: "Benign" },
              { value: "suspicious", label: "Suspicious" },
              { value: "malicious", label: "Malicious" },
            ]}
          />
          {search || application || status || verdict ? (
            <button type="button" onClick={() => setParams({}, { replace: true })} className="ioc-btn-ghost">
              <LuSearchX size={14} aria-hidden />
              Clear filters
            </button>
          ) : null}
        </div>

        {!loading && traces.length > 0 && !filtered.length ? (
          <div className="ioc-glass flex flex-col items-center gap-3 rounded-xl px-6 py-16">
            <LuSearchX size={36} className="ioc-faint" aria-hidden />
            <p className="ioc-copy text-sm">No traces match your search</p>
          </div>
        ) : (
          <TraceList applicationGroups={visibleGroups} loading={loading} />
        )}

        {filtered.length ? (
          <div className="ioc-hairline flex items-center justify-between border-t pt-4">
            <span className="ioc-copy text-sm">{filtered.length} {filtered.length === 1 ? "trace" : "traces"}</span>
            {totalPages > 1 ? (
              <div className="flex items-center gap-2">
                <button type="button" className="ioc-icon-btn" aria-label="Previous page" disabled={page === 1} onClick={() => setListParam("page", String(page - 1))}>
                  <LuChevronLeft size={16} aria-hidden />
                </button>
                <span className="ioc-fg text-sm font-light">{page} / {totalPages}</span>
                <button type="button" className="ioc-icon-btn" aria-label="Next page" disabled={page === totalPages} onClick={() => setListParam("page", String(page + 1))}>
                  <LuChevronRight size={16} aria-hidden />
                </button>
              </div>
            ) : null}
          </div>
        ) : null}
      </div>
    </Layout>
  );
}
