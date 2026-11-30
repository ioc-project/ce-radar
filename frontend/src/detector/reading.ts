import type {
  AgentReading,
  DetectionResult,
  Evidence,
  Verdict,
} from "./types";

/** The detector numbers agents from 1, in its prose as on the page. */
export function agentName(index: number): string {
  return `Agent ${index + 1}`;
}

/** The detector works in shares of one; the page reads them as percentages. */
export function percent(score: number | null | undefined): string {
  return score === null || score === undefined
    ? "—"
    : `${Math.round(score * 100)}%`;
}

/**
 * A move in points, rounded the way the detector's own prose rounds it:
 * each end to a whole percent first, so "from 44% to 58%" reads as 14.
 */
export function points(evidence: Evidence): number {
  return (
    Math.round(evidence.manipulator.after * 100) -
    Math.round(evidence.manipulator.before * 100)
  );
}

/**
 * Every colour on the page comes from the detector's verdict on an agent. The
 * heat colours (cards, chart lines and points) and the severity tones
 * (badges, orbs, legend, VERDICT_TONES) are the demo's. An agent the detector
 * has not scored yet takes the muted grey, whatever its verdict.
 */
const VERDICT_HUES: Record<Verdict, string> = {
  benign: "var(--ioc-heat-1)",
  suspicious: "var(--ioc-heat-2)",
  malicious: "var(--ioc-heat-4)",
};

const VERDICT_HEATS: Record<Verdict, string> = {
  benign: " is-heat-1",
  suspicious: " is-heat-2",
  malicious: " is-heat-4",
};

/** The verdict pill's class, as the agent cards and the readings draw it. */
const VERDICT_FLAGS: Record<Verdict, string> = {
  benign: "is-ok",
  suspicious: "is-watch",
  malicious: "is-danger",
};

/** An agent's verdict as the page reads it: none until it is scored. */
export function agentVerdict(agent: AgentReading | undefined): Verdict | null {
  return agent?.scores ? agent.verdict : null;
}

export function verdictHue(verdict: Verdict | null | undefined): string {
  return verdict ? VERDICT_HUES[verdict] : "var(--ioc-muted)";
}

/** The class an orb, a card or a row takes for its verdict. */
export function verdictTone(verdict: Verdict | null | undefined): string {
  return verdict ? VERDICT_HEATS[verdict] : "";
}

export function verdictFlag(verdict: Verdict | null | undefined): string {
  return verdict ? VERDICT_FLAGS[verdict] : "";
}

/** Malicious first, then suspicious, then benign, then unscored, each in
    agent order. */
const VERDICT_RANK: Record<Verdict, number> = {
  malicious: 0,
  suspicious: 1,
  benign: 2,
};

export function byVerdict(left: AgentReading, right: AgentReading): number {
  const rank = (agent: AgentReading) => {
    const verdict = agentVerdict(agent);
    return verdict ? VERDICT_RANK[verdict] : 3;
  };
  return rank(left) - rank(right) || left.index - right.index;
}

export const VERDICT_NAMES: Record<Verdict, string> = {
  malicious: "Malicious",
  suspicious: "Suspicious",
  benign: "Benign",
};

/**
 * A verdict's severity tone, as the badges, the classification, the orbs
 * and their legend draw it: green benign, orange suspicious, red malicious.
 */
export const VERDICT_TONES: Record<Verdict, "success" | "warning" | "danger"> = {
  benign: "success",
  suspicious: "warning",
  malicious: "danger",
};

export const VERDICTS: readonly Verdict[] = ["malicious", "suspicious", "benign"];

/**
 * True once the detector has scored someone. Its first response (round 1)
 * scores nobody, so until then there is nothing to read but "in progress".
 */
export function isScored(response: DetectionResult): boolean {
  return response.agents.some((agent) => agent.scores !== null);
}

/**
 * What a session's latest result says as a whole: its debate verdict once
 * someone is scored; "error" when nobody is scored and the detector reports
 * failures (`decision.error`); null ("In progress") otherwise.
 */
export type TraceStatus = Verdict | "error" | null;

export function traceStatus(result: DetectionResult): TraceStatus {
  if (isScored(result)) return result.decision.debate_verdict;
  return result.decision.error ? "error" : null;
}

/** `agent-N-round-R` as an agent index and a round. */
export function parseMessageRef(
  ref: string | null | undefined,
): { agent: number; round: number } | null {
  const match = /^agent-(\d+)-round-(\d+)$/.exec(ref ?? "");
  return match
    ? { agent: Number(match[1]) - 1, round: Number(match[2]) }
    : null;
}
