import { useMemo } from "react";
import { LuMessagesSquare } from "react-icons/lu";
import { Link, useSearchParams } from "react-router-dom";
import { InvestigationFrame } from "../components/InvestigationFrame";
import { Layout } from "../components/Layout";
import { useDemoSettings } from "../hooks/useDemoSettings";
import { useTraceManager } from "../hooks/useTraceManager";
import {
  withoutAnswerKey,
  withoutAttackers,
  withoutDetector,
  type Report,
} from "../report/madReport";
import { TraceDebatePanel } from "../report/TraceDebatePanel";

export function ReasoningTrace({
  report,
  appName,
}: {
  report: Report;
  appName: string;
}) {
  const [searchParams] = useSearchParams();
  const focusQuestion = searchParams.get("view") === "question";
  const { showCorrectAnswer, showAssignedAttackers } = useDemoSettings();
  const { traces } = useTraceManager();
  const trace = traces.find(({ traceFileId }) => traceFileId === report.id);
  const showVerdicts = trace?.latestStatus === "completed";
  const running = trace?.latestStatus === "pending" || trace?.latestStatus === "started";

  // Before the investigation there is no detection, and the labels' ground
  // truth shows only where the presenter switched it on in /settings.
  const scenario = useMemo(() => {
    let shown = showVerdicts ? report.scenario : withoutDetector(report.scenario);
    if (!showCorrectAnswer) shown = withoutAnswerKey(shown);
    if (!showAssignedAttackers) shown = withoutAttackers(shown);
    return shown;
  }, [report.scenario, showCorrectAnswer, showAssignedAttackers, showVerdicts]);

  return (
    <Layout
      isFullWidth
      breadcrumbs={[
        { label: "Applications", to: "/applications" },
        { label: appName, to: `/applications/${report.app}` },
        { label: "Traces", to: `/applications/${report.app}#traces` },
        { label: report.scenario.traceId },
      ]}
    >
      <InvestigationFrame
        tabs={(
          <h1 className="ioc-nav-link ioc-nav-link-active min-h-12">
            <LuMessagesSquare size={14} aria-hidden />
            Analyze Trace
          </h1>
        )}
      >
        <div className="ioc-investigation-overview min-h-0 flex-1">
          <aside className="ioc-investigation-metadata ioc-scroll lg:overflow-y-auto" aria-label="Trace metadata">
            <dl className="space-y-3">
              <div>
                <dt className="ioc-kicker">Application</dt>
                <dd className="ioc-copy mt-1.5">{appName}</dd>
              </div>
              <div>
                <dt className="ioc-kicker">Session ID</dt>
                <dd className="ioc-copy mt-1.5 wrap-break-word">{report.scenario.traceId}</dd>
              </div>
              <div>
                <dt className="ioc-kicker">Agents</dt>
                <dd className="ioc-copy mt-1.5">{report.scenario.seats.length}</dd>
              </div>
              {report.category ? (
                <div>
                  <dt className="ioc-kicker">Category</dt>
                  <dd className="ioc-copy mt-1.5 capitalize">{report.category}</dd>
                </div>
              ) : null}
            </dl>
            {report.protocol ? (
              <p className="ioc-faint mt-3 break-all font-mono text-[11px] font-light" title="Debate protocol from the run manifest">
                {report.protocol.rounds} rounds · {report.protocol.topology} topology · {report.protocol.facts} facts
              </p>
            ) : null}

            <div className="mt-5 flex flex-col items-start gap-3">
              {running ? (
                <p role="status" className="sev-warning-text text-xs">Investigation running</p>
              ) : null}
              <Link to={`/applications/${report.app}`} className="ioc-link text-sm">
                Back to Application
              </Link>
            </div>
          </aside>

          <TraceDebatePanel
            scenario={scenario}
            focusQuestion={focusQuestion}
            showVerdicts={showVerdicts}
          />
        </div>
      </InvestigationFrame>
    </Layout>
  );
}
