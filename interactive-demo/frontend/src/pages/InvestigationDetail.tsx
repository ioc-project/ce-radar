import { useEffect, useMemo, useState } from "react";
import { LuArrowLeft, LuPlay, LuShieldOff } from "react-icons/lu";
import { useLocation, useNavigate, useParams } from "react-router-dom";
import { Layout } from "../components/Layout";
import { useApplications } from "../hooks/useApplications";
import { useDemoSettings } from "../hooks/useDemoSettings";
import { useInvestigations } from "../hooks/useInvestigations";
import {
  DebateAnswersBlock,
  DebateQuestionBlock,
} from "../report/DebateExplanation";
import { ExplainerModal } from "../report/ExplainerModal";
import { InvestigationDebateView } from "../report/InvestigationDebateView";
import { InvestigationDetailLeftSection } from "../report/InvestigationDetailLeftSection";
import { InvestigationResultSlideshow } from "../report/InvestigationResultSlideshow";
import {
  labelTones,
  reportById,
  withoutAnswerKey,
  withoutAttackers,
} from "../report/madReport";
import { getDisplayTechnique, getTechniqueLabel } from "../utils/techniques";

/**
 * The report of an investigation (v3 UX). An investigation is a Reasoning Team
 * trace read by Agent-ToM: the verdict, the account and every agent's reading
 * are the trace's prediction.
 */
export function InvestigationDetail() {
  const { id } = useParams<{ id: string }>();
  const location = useLocation();
  const navigate = useNavigate();
  const { applications } = useApplications();
  const { showCorrectAnswer, showAssignedAttackers } = useDemoSettings();
  const { investigations, loading } = useInvestigations(undefined, {
    enableStream: false,
  });
  const [explainerOpen, setExplainerOpen] = useState(false);
  // Which slide the deck should open on, for a reader who came from a
  // particular part of the report.
  const [explainerStart, setExplainerStart] = useState<{
    label: string;
    nonce: number;
  } | null>(null);
  // True when the page was reached straight from Start investigation, so the
  // report plays its completion reveal.
  const [revealComplete] = useState(() =>
    Boolean(
      (location.state as { justCompleted?: boolean } | null)?.justCompleted,
    ),
  );

  const investigation = investigations.find((inv) => inv.id === id);
  const application = applications.find(
    (app) => app.id === investigation?.applicationId,
  );
  const report = reportById(investigation?.traceFileId);
  // What the report says comes from the detection; the labels' ground truth
  // shows only where the presenter switched it on in /settings.
  const scenario = useMemo(() => {
    if (!report) return null;
    let shown = report.scenario;
    if (!showCorrectAnswer) shown = withoutAnswerKey(shown);
    if (!showAssignedAttackers) shown = withoutAttackers(shown);
    return shown;
  }, [report, showCorrectAnswer, showAssignedAttackers]);

  useEffect(() => {
    window.scrollTo({ top: 0, behavior: "auto" });
  }, [id]);

  if (!loading && (!investigation || !report || !scenario)) {
    return (
      <Layout pageTitle="Investigation">
        <div className="flex flex-col items-center justify-center gap-3 px-6 py-16">
          <LuShieldOff size={36} className="ioc-faint" />
          <p className="ioc-copy text-sm">Investigation not found</p>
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

  if (!investigation || !report || !scenario) {
    return (
      <Layout pageTitle="Investigation">
        <p className="ioc-faint py-10 text-center text-sm font-light">
          Loading report...
        </p>
      </Layout>
    );
  }

  const isMalicious = investigation.verdict === "malicious";
  const verdictTone: "danger" | "success" = isMalicious ? "danger" : "success";
  const techniqueLabel = getTechniqueLabel(
    getDisplayTechnique(
      investigation.technique,
      investigation.effectiveTechnique,
    ),
  );
  const applicationPath = `/applications/${investigation.applicationId}`;

  const explainAction = (
    <button
      type="button"
      className="ioc-cta ioc-cta-compact"
      aria-haspopup="dialog"
      aria-expanded={explainerOpen}
      onClick={() => {
        setExplainerStart(null);
        setExplainerOpen(true);
      }}
    >
      Explain this to me
      <LuPlay size={15} />
    </button>
  );

  return (
    <Layout
      pageActions={explainAction}
      breadcrumbs={[
        { label: "Applications", to: "/applications" },
        {
          label: application?.name ?? "Application",
          to: applicationPath,
        },
        { label: report.id },
      ]}
    >
      {/* The debate holds its rail against the top and scrolls each column
          under it, so from lg up the page is fixed to the viewport. */}
      <div className="flex min-h-[calc(100dvh-8.5rem)] flex-col lg:h-[calc(100dvh-8.5rem)] lg:min-h-0">
        <div className="grid min-h-0 flex-1 grid-cols-1 lg:grid-cols-12 lg:grid-rows-[minmax(0,1fr)] lg:overflow-hidden">
          <InvestigationDetailLeftSection
            isMalicious={isMalicious}
            applicationName={application?.name}
            applicationHref={applicationPath}
            traceName={report.id}
            techniqueLabel={techniqueLabel}
            status={investigation.status}
            model={investigation.model}
            durationSeconds={investigation.durationSeconds}
            revealOnComplete={revealComplete}
            brief={
              <div className="ioc-debate-stack">
                <DebateQuestionBlock
                  task={report.task}
                  scenario={scenario}
                  defaultOpen={false}
                />
                <DebateAnswersBlock task={report.task} scenario={scenario} />
              </div>
            }
          />

          <InvestigationDebateView
            task={report.task}
            scenario={scenario}
            citeTone={verdictTone}
            // The agent graph shows the label the detector ends on for each
            // agent: honest green, infected yellow, manipulator red.
            orbTones={labelTones(scenario)}
            onExplain={() => {
              setExplainerStart((current) => ({
                label: "Debate",
                nonce: (current?.nonce ?? 0) + 1,
              }));
              setExplainerOpen(true);
            }}
          />
        </div>

        <ExplainerModal
          isOpen={explainerOpen}
          onClose={() => setExplainerOpen(false)}
        >
          <InvestigationResultSlideshow
            applicationName={application?.name}
            applicationHref={applicationPath}
            traceName={report.id}
            verdictLabel={isMalicious ? "Malicious" : "Benign"}
            verdictTone={verdictTone}
            techniqueLabel={techniqueLabel}
            description={investigation.description ?? ""}
            model={investigation.model}
            durationSeconds={investigation.durationSeconds}
            confidence={investigation.confidence}
            scenario={scenario}
            task={report.task}
            startSlide={explainerStart}
          />
        </ExplainerModal>
      </div>
    </Layout>
  );
}
