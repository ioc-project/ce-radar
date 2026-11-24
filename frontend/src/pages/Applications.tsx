import { useNavigate } from "react-router-dom";
import { Layout } from "../components/Layout";
import { StatCounter, StatWidget } from "../components/StatWidget";
import { APPLICATION } from "../content/application";
import { useTraces } from "../hooks/useDetections";
import { getPortfolioStats } from "../utils/portfolio";

export function Applications() {
  const navigate = useNavigate();
  const { traces, loading } = useTraces();
  const stats = getPortfolioStats(traces);
  // Only traces with a verdict, so the slices add up to the headline figure.
  const resultMix = [
    { label: "Malicious", value: stats.malicious, tone: "danger" as const },
    { label: "Benign", value: stats.benign, tone: "success" as const },
  ];

  return (
    <Layout pageTitle="Applications">
      <div className="flex flex-col gap-8 py-2">
        <div className="max-w-3xl">
          <h1 className="ioc-title text-3xl md:text-4xl">
            Application portfolio
          </h1>
          <p className="ioc-copy mt-3 max-w-2xl text-[15px]">
            Agentic applications watched by the Rogue Detector. Every trace is
            read while it runs, and each detection the detector returns lands
            here as it arrives.
          </p>
        </div>

        <div className="relative z-10 grid grid-cols-2 gap-3 lg:grid-cols-4">
          <StatWidget
            label="Apps"
            value={1}
            description="Agentic applications in this workspace."
          />
          <StatWidget
            label="Traces"
            value={stats.traces}
            description="Traces with at least one detection."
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

        {loading ? (
          <p className="ioc-faint px-1 py-8 text-center text-sm font-light">
            Loading applications...
          </p>
        ) : (
          <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
            <article
              className="ioc-glass ioc-click-card relative z-0 flex h-full flex-col rounded-xl hover:z-20"
              onClick={() => navigate(`/applications/${APPLICATION.id}`)}
            >
              <div className="ioc-hairline flex items-start justify-between gap-3 border-b px-5 py-4">
                <div>
                  <h2 className="ioc-fg text-[18px] font-light tracking-tight">
                    {APPLICATION.name}
                  </h2>
                  <p className="ioc-copy mt-1 text-[13px]">
                    {APPLICATION.shortDescription}
                  </p>
                </div>
              </div>

              <div className="flex flex-1 flex-col px-5 py-4">
                <p className="ioc-kicker">Description</p>
                <p className="ioc-copy mt-2 text-[13px]">
                  {APPLICATION.purpose}
                </p>

                {/* Pushed down so the counters sit on the card's floor
                    whatever length the description runs to. */}
                <div className="mt-auto grid grid-cols-2 gap-3 pt-5 sm:grid-cols-4">
                  <StatCounter
                    label="Agents"
                    value={stats.agents}
                    size="sm"
                    description="The most agents in any one trace of this application."
                  />
                  <StatCounter label="Traces" value={stats.traces} size="sm" />
                  <StatCounter
                    label="Investigations"
                    value={stats.traces}
                    size="sm"
                  />
                  <StatCounter
                    label="Investigation results"
                    value={stats.malicious + stats.benign}
                    // Flags the card when anything malicious turned up.
                    tone={stats.malicious > 0 ? "danger" : "default"}
                    size="sm"
                    description={`Traces with a verdict: ${stats.malicious} malicious, ${stats.benign} benign. Turns red when any malicious result is present.`}
                  />
                </div>
              </div>
            </article>
          </div>
        )}
      </div>
    </Layout>
  );
}
