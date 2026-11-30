// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

import type { DebateScenario, Report } from "./madReport";
import { TraceDebatePanel } from "./TraceDebatePanel";

export function TraceAnalyzePanel({
  report,
  appName,
  scenario,
  running = false,
  showVerdicts,
  focusQuestion = false,
  showBackLink = false,
}: {
  report: Report;
  appName: string;
  scenario: DebateScenario;
  running?: boolean;
  showVerdicts: boolean;
  focusQuestion?: boolean;
  showBackLink?: boolean;
}) {
  return (
    <TraceDebatePanel
      report={report}
      appName={appName}
      scenario={scenario}
      running={running}
      showVerdicts={showVerdicts}
      focusQuestion={focusQuestion}
      showBackLink={showBackLink}
    />
  );
}
