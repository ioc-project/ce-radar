import { useCallback, useEffect } from "react";
import { LuArrowLeft, LuHistory, LuShield, LuShieldOff } from "react-icons/lu";
import {
  Link,
  useNavigate,
  useParams,
  useSearchParams,
} from "react-router-dom";
import {
  BlockingRulesCta,
  RuleAppliedCluster,
} from "../components/BlockingRules";
import { InvestigationFrame } from "../components/InvestigationFrame";
import { Layout } from "../components/Layout";
import { VerdictBadge } from "../components/VerdictBadge";
import { sessionBlocking } from "../blocking/blocked";
import {
  useApplication,
  useHistoryResponses,
  useSessionBlocks,
  useTrace,
} from "../hooks/useDetections";
import { useEvidenceReader } from "../hooks/useEvidenceReader";
import type { SummaryRef } from "../report/EvidenceList";
import { HistoryView } from "../report/HistoryView";
import { VerdictView } from "../report/VerdictView";

const VIEWS = [
  { id: "overview", label: "Verdict", icon: LuShield },
  { id: "history", label: "Analyze History", icon: LuHistory },
] as const;

/**
 * A session under detection, as the demo's investigation page. The Verdict
 * tab is the session's latest result, from the shared list of sessions, so
 * it changes when a new result is stored. Analyze History (`?tab=history`,
 * `&round=N` for an older result) reads the session's earlier results, and
 * only while it is open.
 */
export function InvestigationDetail() {
  // The router hands the id back decoded; session ids may carry ":" or "/".
  const { traceId } = useParams<{ traceId: string }>();
  const navigate = useNavigate();
  const [search, setSearch] = useSearchParams();
  const tab = search.get("tab") === "history" ? "history" : "overview";
  const { latest, loading, error } = useTrace(traceId);
  const { application } = useApplication();
  const history = useHistoryResponses(traceId, latest, tab === "history");
  const reader = useEvidenceReader();
  const { blocks } = useSessionBlocks();
  const { showSummary, clearFocus } = reader;

  useEffect(() => {
    window.scrollTo({ top: 0, behavior: "auto" });
  }, [traceId, tab]);

  const asked = search.has("round") ? Number(search.get("round")) : null;
  const historyRound = history.responses.some((response) => response.decision.round === asked)
    ? asked
    : null;

  const showRound = useCallback(
    (round: number | null) => {
      setSearch(
        round === null ? { tab: "history" } : { tab: "history", round: String(round) },
        { replace: true },
      );
    },
    [setSearch],
  );

  /** From the Verdict tab: Analyze History, on a key round's summary. */
  const openSummary = useCallback(
    (summary: SummaryRef) => {
      setSearch({ tab: "history" });
      showSummary(summary);
    },
    [setSearch, showSummary],
  );

  if (!loading && !latest) {
    return (
      <Layout pageTitle="Investigation">
        <div className="flex flex-col items-center justify-center gap-3 px-6 py-16">
          <LuShieldOff size={36} className="ioc-faint" />
          <p className="ioc-copy text-sm">
            {error ? error.message : `Session not found: ${traceId ?? ""}`}
          </p>
          <button
            onClick={() => navigate("/investigations")}
            className="ioc-link mt-2 inline-flex items-center gap-1.5 text-sm"
          >
            <LuArrowLeft size={14} />
            Back to Investigations
          </button>
        </div>
      </Layout>
    );
  }

  if (!latest) {
    return (
      <Layout pageTitle="Investigation">
        <p className="ioc-faint py-10 text-center text-sm font-light">
          Loading report...
        </p>
      </Layout>
    );
  }

  // Without the management plane the application has no id to link to.
  const applicationPath = application
    ? `/applications/${application.id}`
    : "/applications";
  const applicationName = application?.name ?? "Application";
  const blocking = blocks.get(traceId ?? "") ?? sessionBlocking(latest, null);
  const { status } = blocking;

  return (
    <Layout
      isFullWidth
      breadcrumbs={[
        { label: "Applications", to: "/applications" },
        { label: applicationName, to: applicationPath },
        { label: "Investigations", to: "/investigations" },
        { label: "Investigation" },
      ]}
    >
      <InvestigationFrame
        heading={
          <div className="flex flex-col py-2">
            <Link to="/investigations" className="ioc-back mb-3 w-fit">
              <LuArrowLeft size={14} />
              Investigations
            </Link>
            <div className="ioc-blocking-cta-row flex w-full items-start justify-between gap-4">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-3">
                  <h1 className="ioc-title text-3xl">Investigation</h1>
                  <VerdictBadge verdict={status} />
                  {blocking.rule ? (
                    <RuleAppliedCluster
                      rule={blocking.rule}
                      appId={application?.id ?? null}
                      agents={blocking.agents}
                    />
                  ) : null}
                </div>
                {application?.description ? (
                  <p className="ioc-copy mt-3 max-w-2xl text-[15px]">
                    {application.description}
                  </p>
                ) : null}
              </div>
              {status === "malicious" || status === "suspicious" ? (
                <BlockingRulesCta />
              ) : null}
            </div>
          </div>
        }
        tabs={
          <div
            className="ioc-investigation-tabs"
            aria-label="Investigation views"
          >
            {VIEWS.map((view) => {
              const Icon = view.icon;
              return (
                <Link
                  key={view.id}
                  to={view.id === "history" ? "?tab=history" : "?"}
                  onClick={() => clearFocus()}
                  aria-current={view.id === tab ? "page" : undefined}
                  className={`ioc-investigation-tab${view.id === tab ? " is-active" : ""}`}
                >
                  <Icon size={14} aria-hidden />
                  {view.label}
                </Link>
              );
            })}
          </div>
        }
      >
        {tab === "overview" ? (
          <VerdictView
            latest={latest}
            blocking={blocking}
            applicationId={application?.id ?? null}
            applicationName={applicationName}
            applicationHref={applicationPath}
            reader={reader}
            onShowSummary={openSummary}
          />
        ) : (
          <HistoryView
            responses={history.responses}
            blocking={blocking}
            round={historyRound}
            onShowRound={showRound}
            reader={reader}
            loading={history.loading}
          />
        )}
      </InvestigationFrame>
    </Layout>
  );
}
