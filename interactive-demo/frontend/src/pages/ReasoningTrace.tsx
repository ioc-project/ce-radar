// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

import { useMemo } from "react";
import { LuArrowLeft } from "react-icons/lu";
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
import { TraceAnalyzePanel } from "../report/TraceAnalyzePanel";

export function ReasoningTrace({
  report,
  appName,
  appDescription,
}: {
  report: Report;
  appName: string;
  appDescription?: string;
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
        heading={(
          <div className="flex flex-col items-start py-2">
            <Link to={`/applications/${report.app}`} className="ioc-back mb-3">
              <LuArrowLeft size={14} />
              {appName}
            </Link>
            <h1 className="ioc-title text-3xl">Trace</h1>
            {appDescription ? (
              <p className="ioc-copy mt-3 max-w-2xl text-[15px]">{appDescription}</p>
            ) : null}
          </div>
        )}
      >
        <TraceAnalyzePanel
          report={report}
          appName={appName}
          scenario={scenario}
          running={running}
          showVerdicts={showVerdicts}
          focusQuestion={focusQuestion}
        />
      </InvestigationFrame>
    </Layout>
  );
}
