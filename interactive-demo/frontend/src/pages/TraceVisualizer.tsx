// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

import { Navigate, useNavigate, useParams } from "react-router-dom";
import { Layout } from "../components/Layout";
import { useApplications } from "../hooks/useApplications";
import { useTraceManager } from "../hooks/useTraceManager";
import { reportById } from "../report/madReport";
import { ReasoningTrace } from "./ReasoningTrace";

export function TraceVisualizer() {
  const { id, traceFileId } = useParams<{
    id: string;
    traceFileId: string;
  }>();
  const navigate = useNavigate();
  const { applications, loading } = useApplications();
  const { traces } = useTraceManager();
  const application = applications.find((app) => app.id === id);
  const report = reportById(traceFileId);
  const row = traces.find((trace) => trace.traceFileId === traceFileId);
  const running =
    row?.latestStatus === "pending" || row?.latestStatus === "started";

  if (!report || report.app !== id || (!loading && !application)) {
    return (
      <Layout pageTitle="Trace">
        <div className="py-10">
          <p className="ioc-copy">Trace not found.</p>
          <button
            type="button"
            onClick={() => navigate("/applications")}
            className="ioc-link mt-3 text-sm"
          >
            Back to applications
          </button>
        </div>
      </Layout>
    );
  }

  if (row?.latestInvestigationId && !running) {
    return (
      <Navigate
        to={`/investigations/${row.latestInvestigationId}`}
        replace
      />
    );
  }

  return (
    <ReasoningTrace
      key={report.id}
      report={report}
      appName={application?.name ?? "Application"}
      appDescription={application?.description}
    />
  );
}
