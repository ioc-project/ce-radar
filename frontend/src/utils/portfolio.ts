import { isScored } from "../detector/reading";
import type { TraceSummary } from "../detector/source";

export interface PortfolioStats {
  traces: number;
  /** The most agents in any one trace. */
  agents: number;
  malicious: number;
  benign: number;
}

/** What the lists count, read off each trace's newest response. */
export function getPortfolioStats(traces: TraceSummary[]): PortfolioStats {
  const scored = traces.filter(({ latest }) => isScored(latest));
  return {
    traces: traces.length,
    agents: Math.max(0, ...traces.map(({ latest }) => latest.agents.length)),
    malicious: scored.filter(
      ({ latest }) => latest.decision.verdict === "malicious",
    ).length,
    benign: scored.filter(({ latest }) => latest.decision.verdict === "benign")
      .length,
  };
}
