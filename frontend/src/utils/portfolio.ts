import type { BlockingSeverity } from "../blocking/rules";
import { sessionBlocking } from "../blocking/runs";
import { agentVerdict, VERDICTS, type TraceStatus } from "../detector/reading";
import type { TraceSummary } from "../detector/source";
import type { DetectionResult, Verdict } from "../detector/types";

export interface PortfolioStats {
  traces: number;
  malicious: number;
  suspicious: number;
  benign: number;
  error: number;
}

type SessionRules = Record<string, BlockingSeverity | null>;

/** What the lists count, read off each trace's latest result, blocked agents left out. */
export function getPortfolioStats(
  traces: TraceSummary[],
  rules: SessionRules,
): PortfolioStats {
  const statuses = traces.map(({ traceId, latest }) =>
    traceVerdict(latest, rules[traceId] ?? null),
  );
  return {
    traces: traces.length,
    malicious: statuses.filter((status) => status === "malicious").length,
    suspicious: statuses.filter((status) => status === "suspicious").length,
    benign: statuses.filter((status) => status === "benign").length,
    error: statuses.filter((status) => status === "error").length,
  };
}

/** Sessions with an outcome: a verdict or an error. */
export function resultCount(stats: PortfolioStats): number {
  return stats.malicious + stats.suspicious + stats.benign + stats.error;
}

/** The latest result's verdict without the agents its rule blocks, "error", or null while in progress. */
export function traceVerdict(
  latest: DetectionResult,
  rule: BlockingSeverity | null,
): TraceStatus {
  return sessionBlocking(latest, rule).status;
}

/** How many agents the result gives each verdict, most severe first. */
export function verdictCounts(
  latest: DetectionResult,
  blocked?: Set<number>,
): { verdict: Verdict; count: number }[] {
  return VERDICTS.map((verdict) => ({
    verdict,
    count: latest.agents.filter(
      (agent) => agentVerdict(agent) === verdict && !blocked?.has(agent.index),
    ).length,
  })).filter(({ count }) => count > 0);
}

/** The store's write time, as the demo writes its dates. */
export function formatTraceDate(timestamp: string | null | undefined): string {
  const ms = timestamp ? Date.parse(timestamp) : Number.NaN;
  if (!Number.isFinite(ms)) {
    return "—";
  }
  return new Intl.DateTimeFormat(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(ms);
}
