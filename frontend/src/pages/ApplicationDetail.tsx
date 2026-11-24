import { useMemo } from "react";
import { LuArrowLeft } from "react-icons/lu";
import { useNavigate, useParams } from "react-router-dom";
import { Layout } from "../components/Layout";
import { StatWidget } from "../components/StatWidget";
import { TraceTable } from "../components/TraceTable";
import { APPLICATION } from "../content/application";
import { useTraces } from "../hooks/useDetections";
import { AgentRing } from "../report/AgentRing";
import { getPortfolioStats } from "../utils/portfolio";

export function ApplicationDetail() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { traces, loading } = useTraces();
  const stats = getPortfolioStats(traces);
  // Agents are not shared across traces, so the application ring shows as
  // many as its largest trace, unlabelled.
  const agents = useMemo(
    () =>
      Array.from({ length: stats.agents }, (_, index) => ({
        index,
        label: null,
        score: null,
      })),
    [stats.agents],
  );
  const resultMix = [
    { label: "Malicious", value: stats.malicious, tone: "danger" as const },
    { label: "Benign", value: stats.benign, tone: "success" as const },
  ];

  if (id !== APPLICATION.id) {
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
    <Layout pageTitle={APPLICATION.name}>
      <div className="flex flex-col gap-8 py-2">
        <div className="max-w-3xl">
          <button
            type="button"
            onClick={() => navigate("/applications")}
            className="ioc-back mb-3"
          >
            <LuArrowLeft size={14} />
            Applications
          </button>
          <h1 className="ioc-title text-3xl">{APPLICATION.name}</h1>
          <p className="ioc-copy mt-3 text-[15px]">{APPLICATION.purpose}</p>
        </div>

        <div className="relative z-10 grid grid-cols-2 gap-3 lg:grid-cols-4">
          <StatWidget
            label="Agents"
            value={stats.agents}
            description="The most agents in any one trace of this application. Click to show them."
            onClick={() =>
              document.getElementById("agents")?.scrollIntoView({
                behavior: "smooth",
                block: "start",
              })
            }
          />
          <StatWidget
            label="Traces"
            value={stats.traces}
            description="Traces with at least one detection. Click to show the full list."
            onClick={() =>
              document.getElementById("traces")?.scrollIntoView({
                behavior: "smooth",
                block: "start",
              })
            }
          />
          <StatWidget
            label="Investigations"
            value={stats.traces}
            description="A detection starts as soon as a trace exists, so every trace is one."
          />
          <StatWidget
            label="Investigation results"
            value={stats.malicious + stats.benign}
            chart
            description="The latest verdict of each trace, split between malicious and benign."
            segments={resultMix}
          />
        </div>

        {agents.length > 0 ? (
          <section id="agents" className="ioc-glass overflow-hidden rounded-xl">
            <header className="ioc-hairline flex items-start justify-between gap-3 border-b px-4 py-3">
              <div>
                <p className="ioc-kicker">Agents</p>
                <p className="ioc-faint mt-1 text-[12px] font-light">
                  Open a trace to see how the detector reads each of its agents.
                </p>
              </div>
              <p className="ioc-faint text-[12px]">
                {agents.length} agent{agents.length === 1 ? "" : "s"}
              </p>
            </header>
            <div className="mx-auto w-full max-w-md px-4 py-2">
              <AgentRing agents={agents} ariaLabel="Agents of this application" />
            </div>
          </section>
        ) : null}

        <div id="traces" className="ioc-glass rounded-xl">
          <div className="ioc-hairline border-b px-4 py-3">
            <h2 className="ioc-fg text-[15px] font-light">Traces</h2>
            <p className="ioc-faint mt-1 text-[12px] font-light">
              Agents, the round of the latest detection, its verdict and the
              agents it holds as suspects. Open a trace to read the detection.
            </p>
          </div>
          {loading ? (
            <p className="ioc-faint px-6 py-8 text-center text-sm font-light">
              Loading traces...
            </p>
          ) : traces.length === 0 ? (
            <div className="px-6 py-10 text-center">
              <p className="ioc-copy">No detections for this application yet.</p>
            </div>
          ) : (
            <TraceTable traces={traces} />
          )}
        </div>
      </div>
    </Layout>
  );
}
