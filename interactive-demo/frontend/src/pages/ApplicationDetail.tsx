import { useMemo } from "react";
import { LuArrowLeft } from "react-icons/lu";
import { useNavigate, useParams } from "react-router-dom";
import { CompletedInvestigationsWidget } from "../components/CompletedInvestigationsWidget";
import { DebateAgentGraph } from "../components/DebateAgentGraph";
import { Layout } from "../components/Layout";
import { StatWidget } from "../components/StatWidget";
import { TraceList } from "../components/TraceList";
import { useApplications } from "../hooks/useApplications";
import { useInvestigations } from "../hooks/useInvestigations";
import { useTraceManager } from "../hooks/useTraceManager";
import { debateById, minAgentsForApp, type DebateSeat } from "../utils/madDebates";
import { describeModel } from "../utils/modelBadge";
import {
  getApplicationInventory,
  getApplicationPurpose,
} from "../utils/portfolio";

export function ApplicationDetail() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { applications, loading: appsLoading } = useApplications();
  const { traces, loading: tracesLoading } = useTraceManager();
  const { investigations } = useInvestigations(id);

  const application = applications.find((app) => app.id === id);
  const appTraces = useMemo(
    () => traces.filter((trace) => trace.appId === id),
    [traces, id],
  );
  const inventory = application
    ? getApplicationInventory(application)
    : { agents: 0 };
  const copy = application ? getApplicationPurpose(application) : null;
  const minAgents = id ? minAgentsForApp(id) : 0;
  const agentRange = minAgents < inventory.agents ? `${minAgents}–${inventory.agents}` : undefined;
  const largestTeam = appTraces.reduce<DebateSeat[]>((largest, trace) => {
    const seats = debateById(trace.traceFileId)?.seats;
    return seats && seats.length > largest.length ? seats : largest;
  }, []);
  const completedInvestigations = investigations.filter(
    ({ applicationId, status }) => applicationId === id && status === "completed",
  );

  if (!appsLoading && !application) {
    return (
      <Layout pageTitle="Application">
        <div className="py-10">
          <p className="ioc-copy">Application not found.</p>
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
    <Layout pageTitle={application?.name ?? "Application"}>
      <div className="flex flex-col gap-5 py-2">
        <div className="flex flex-col items-start gap-4 md:grid md:grid-cols-[minmax(0,1fr)_17rem_minmax(0,1fr)] md:items-center">
          <div className="min-w-0 max-w-[26rem]">
            <button
              type="button"
              onClick={() => navigate("/applications")}
              className="ioc-back mb-3"
            >
              <LuArrowLeft size={14} />
              Applications
            </button>
            <h1 className="ioc-title text-3xl">{application?.name ?? "Application"}</h1>
            <p className="ioc-copy mt-3 text-[15px]">{copy?.purpose}</p>
          </div>
          {largestTeam.length ? (
            <figure className="ioc-application-agent-star w-full max-w-[17rem] self-center">
              <DebateAgentGraph
                seats={largestTeam}
                ariaLabel={largestTeam.map((seat) =>
                  `${seat.name}${seat.model ? `, ${describeModel(seat.model).name}` : ""}`).join(". ")}
                star
                showModelNames
              />
            </figure>
          ) : null}
        </div>

        <div className="relative z-10 grid grid-cols-2 gap-3 sm:grid-cols-3">
          <StatWidget
            label="Agents per trace"
            value={inventory.agents}
            formattedValue={agentRange}
            description="Agent counts across this application’s recorded traces."
          />
          <StatWidget
            label="Traces"
            value={appTraces.length}
            description="Recorded traces for this application."
          />
          <CompletedInvestigationsWidget
            completedInvestigations={completedInvestigations}
            description="Completed investigations for this application."
          />
        </div>

        <TraceList traces={appTraces} loading={tracesLoading} />
      </div>
    </Layout>
  );
}
