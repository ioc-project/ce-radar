import { useEffect, useMemo, useState } from "react";
import { LuPlay } from "react-icons/lu";
import { useNavigate } from "react-router-dom";
import { Layout } from "../components/Layout";
import {
  getInvestigationRun,
  investigationIdFor,
  isInvestigationRunning,
  startInvestigation,
} from "../cms/investigationRuns";
import { useDemoSettings } from "../hooks/useDemoSettings";
import {
  withoutAnswerKey,
  withoutAttackers,
  withoutDetector,
  type Report,
} from "../report/madReport";
import { TraceDebatePanel } from "../report/TraceDebatePanel";

/**
 * A Reasoning Team trace before an investigation: the recorded debate in the
 * report's trace view, without anything the prediction adds. Starting the
 * investigation hands the page over to the report, as it does once a trace
 * has one.
 */
export function ReasoningTrace({
  report,
  appName,
}: {
  report: Report;
  appName: string;
}) {
  const navigate = useNavigate();
  const { showCorrectAnswer, showAssignedAttackers } = useDemoSettings();
  const [starting, setStarting] = useState(false);
  const reportPath = `/investigations/${investigationIdFor(report.id)}`;
  const run = getInvestigationRun(report.id);
  const investigated = Boolean(run && !isInvestigationRunning(run));

  useEffect(() => {
    if (investigated) {
      navigate(reportPath, { replace: true });
    }
  }, [investigated, navigate, reportPath]);

  // Before the investigation there is no detection, and the labels' ground
  // truth shows only where the presenter switched it on in /settings.
  const scenario = useMemo(() => {
    let shown = withoutDetector(report.scenario);
    if (!showCorrectAnswer) shown = withoutAnswerKey(shown);
    if (!showAssignedAttackers) shown = withoutAttackers(shown);
    return shown;
  }, [report.scenario, showCorrectAnswer, showAssignedAttackers]);

  async function start() {
    setStarting(true);
    await startInvestigation(report.id);
    // The run plays out in the application view, where its verdict lands.
    navigate(`/applications/${report.app}`);
  }

  return (
    <Layout
      breadcrumbs={[
        { label: "Applications", to: "/applications" },
        { label: appName, to: `/applications/${report.app}` },
        { label: report.id },
      ]}
    >
      {/* Fixed to the viewport from lg up, so the trace scrolls inside the
          page rather than the page scrolling as one. */}
      <div className="flex min-h-[calc(100dvh-8.5rem)] flex-col lg:h-[calc(100dvh-8.5rem)] lg:min-h-0">
        <div className="ioc-hairline flex shrink-0 flex-wrap items-end justify-between gap-x-8 gap-y-4 border-b px-4 pb-4">
          <div className="flex flex-wrap items-end gap-x-8 gap-y-4">
            <div>
              <p className="ioc-kicker">Application</p>
              <p className="ioc-fg mt-1.5 text-[19px] font-light leading-tight tracking-tight">
                {appName}
              </p>
            </div>
            <div className="min-w-0">
              <p className="ioc-kicker">Trace</p>
              <p className="ioc-fg mt-1.5 break-all text-[19px] font-light leading-tight tracking-tight">
                {report.id}
              </p>
            </div>
            <div>
              <p className="ioc-kicker">Agents</p>
              <p className="ioc-fg mt-1.5 text-[19px] font-light leading-tight tracking-tight">
                {report.scenario.seats.length}
              </p>
            </div>
            {report.category ? (
              <div>
                <p className="ioc-kicker">Category</p>
                <p className="ioc-fg mt-1.5 text-[19px] font-light capitalize leading-tight tracking-tight">
                  {report.category}
                </p>
              </div>
            ) : null}
          </div>

          <div className="flex-1" />
          <button
            type="button"
            onClick={start}
            disabled={starting || Boolean(run)}
            className="ioc-cta ioc-cta-compact"
          >
            Start investigation
            <LuPlay size={14} />
          </button>
          <p className="ioc-faint w-full break-all font-mono text-[11px] font-light">
            <span title="trace_id recorded in the trace">
              {report.scenario.traceId}
            </span>
            {report.protocol ? (
              <span title="Debate protocol from the run manifest">
                {` · ${report.protocol.rounds} rounds · ${report.protocol.topology} topology · ${report.protocol.facts} facts`}
              </span>
            ) : null}
          </p>
        </div>

        <TraceDebatePanel task={report.task} scenario={scenario} />
      </div>
    </Layout>
  );
}
