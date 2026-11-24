import { useCallback, useEffect, useState } from "react";
import { LuArrowLeft, LuHistory, LuShieldOff } from "react-icons/lu";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Layout } from "../components/Layout";
import { APPLICATION } from "../content/application";
import { useTraceResponses } from "../hooks/useDetections";
import { useEvidenceReader } from "../hooks/useEvidenceReader";
import {
  DetectionHistory,
  type HistorySections,
} from "../report/DetectionHistory";
import { DetectionView } from "../report/DetectionView";
import type { SummaryRef } from "../report/EvidenceList";
import { ExplainerModal } from "../report/ExplainerModal";

const HISTORY_LABEL = "Detection history";

/**
 * A trace under detection. The page is the latest response the detector
 * sent; the detection history opens over it to read the older ones, and the
 * address keeps it open (`?history`, and `?round=` for an older response) so
 * it can be shared.
 */
export function InvestigationDetail() {
  // The router hands the id back decoded; trace ids carry ":" and "/".
  const { traceId } = useParams<{ traceId: string }>();
  const navigate = useNavigate();
  const [search, setSearch] = useSearchParams();
  const { responses, loading } = useTraceResponses(traceId);
  const reader = useEvidenceReader();
  const { showSummary, clearFocus } = reader;
  const [historySections, setHistorySections] = useState<HistorySections>({
    scores: true,
    evidence: true,
    readings: true,
  });

  useEffect(() => {
    window.scrollTo({ top: 0, behavior: "auto" });
  }, [traceId]);

  const latest = responses[responses.length - 1];
  const answeredRounds = new Set(
    responses.map((response) => response.decision.round),
  );
  const historyOpen = search.has("history");
  const asked = Number(search.get("round"));
  const historyRound = answeredRounds.has(asked)
    ? asked
    : (latest?.decision.round ?? 0);

  const showRound = useCallback(
    (round: number) => {
      clearFocus();
      setSearch(
        round === latest?.decision.round
          ? { history: "" }
          : { history: "", round: String(round) },
        { replace: true },
      );
    },
    [clearFocus, latest, setSearch],
  );

  function openHistory(summary?: SummaryRef) {
    setSearch({ history: "" }, { replace: true });
    if (summary) {
      showSummary(summary);
    } else {
      clearFocus();
    }
  }

  // Stable, so the modal does not take focus back on every render.
  const closeHistory = useCallback(() => {
    clearFocus();
    setSearch({}, { replace: true });
  }, [clearFocus, setSearch]);

  if (!loading && !latest) {
    return (
      <Layout pageTitle="Investigation">
        <div className="flex flex-col items-center justify-center gap-3 px-6 py-16">
          <LuShieldOff size={36} className="ioc-faint" />
          <p className="ioc-copy text-sm">No detection for this trace</p>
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
          Loading detection...
        </p>
      </Layout>
    );
  }

  const applicationPath = `/applications/${APPLICATION.id}`;
  const historyAction = (
    <button
      type="button"
      className={`ioc-cta ioc-cta-compact${historyOpen ? " is-on" : ""}`}
      aria-haspopup="dialog"
      aria-expanded={historyOpen}
      onClick={() => (historyOpen ? closeHistory() : openHistory())}
    >
      <LuHistory size={15} />
      {HISTORY_LABEL}
    </button>
  );

  return (
    <Layout
      pageActions={historyAction}
      breadcrumbs={[
        { label: "Applications", to: "/applications" },
        { label: APPLICATION.name, to: applicationPath },
        { label: latest.trace_id },
      ]}
    >
      <DetectionView
        latest={latest}
        answeredRounds={answeredRounds}
        applicationName={APPLICATION.name}
        applicationHref={applicationPath}
        historyLabel={HISTORY_LABEL}
        reader={reader}
        onOpenHistory={openHistory}
      />

      <ExplainerModal
        isOpen={historyOpen}
        onClose={closeHistory}
        title={HISTORY_LABEL}
        panelClassName="ioc-history-panel"
      >
        <DetectionHistory
          responses={responses}
          round={historyRound}
          onShowRound={showRound}
          reader={reader}
          sections={historySections}
          onSectionsChange={setHistorySections}
        />
      </ExplainerModal>
    </Layout>
  );
}
