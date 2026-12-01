import { LuArrowLeft } from "react-icons/lu";
import { useNavigate, useParams } from "react-router-dom";
import { DebateAgentGraph } from "../components/DebateAgentGraph";
import { Layout } from "../components/Layout";
import { TraceTable } from "../components/TraceTable";
import { agentName } from "../detector/reading";
import { useApplication, useTraces } from "../hooks/useDetections";

/**
 * One application, as the demo shows it: its name and description, its
 * agents on a star (the management plane's agents, numbered as the detector
 * numbers them), and its sessions.
 */
export function ApplicationDetail() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { traces, loading, error } = useTraces();
  const app = useApplication();
  const application = app.application;
  const message = loading
    ? "Loading application..."
    : error
      ? error.message
      : app.loading
        ? "Loading application..."
        : app.error
          ? app.error.message
          : application === null
            ? "No app available"
            : null;

  if (message || !application || id !== application.id) {
    return (
      <Layout pageTitle="Application">
        <div className="py-10">
          <p className="ioc-copy">{message ?? "Application not found."}</p>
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

  const seats = Array.from({ length: application.agents }, (_, index) => ({
    id: String(index),
    name: agentName(index),
  }));

  return (
    <Layout pageTitle={application.name}>
      <div className="flex flex-col gap-7 py-4">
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
            <h1 className="ioc-title text-3xl">{application.name}</h1>
            {application.description ? (
              <p className="ioc-copy mt-3 text-[15px]">{application.description}</p>
            ) : null}
          </div>
          {seats.length ? (
            <figure className="ioc-application-agent-star w-full max-w-[17rem] self-center">
              <DebateAgentGraph
                seats={seats}
                ariaLabel={seats.map((seat) => seat.name).join(". ")}
              />
              <figcaption className="ioc-faint mt-1 text-center text-[11px] font-light">
                {seats.length} agents
              </figcaption>
            </figure>
          ) : null}
        </div>

        <TraceTable traces={traces} />
      </div>
    </Layout>
  );
}
