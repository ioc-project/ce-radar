import { useNavigate, useParams } from "react-router-dom";
import { Layout } from "../components/Layout";
import { useApplications } from "../hooks/useApplications";
import { reportById } from "../report/madReport";
import { ReasoningTrace } from "./ReasoningTrace";

export function TraceVisualizer() {
  const { id, traceFileId } = useParams<{
    id: string;
    traceFileId: string;
  }>();
  const navigate = useNavigate();
  const { applications, loading } = useApplications();
  const application = applications.find((app) => app.id === id);
  const report = reportById(traceFileId);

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

  return (
    <ReasoningTrace
      key={report.id}
      report={report}
      appName={application?.name ?? "Application"}
    />
  );
}
