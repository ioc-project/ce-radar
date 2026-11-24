/**
 * One detection response: what the Rogue Detector returns after a round of a
 * trace (`belief-rogue-detector-result/v4`, see spec/detector-output-schema.v4.json).
 * Each response is a whole picture of the trace so far, not a delta: the
 * verdict, and every agent's label, scores and key rounds as of that round.
 */
export interface DetectionResult {
  schema_version: string;
  trace_id: string;
  metadata: DetectionMetadata;
  decision: Decision;
  /** By agent index: agents[i] is the agent shown as Reasoner i + 1. */
  agents: AgentReading[];
}

export interface DetectionMetadata {
  protocol: string;
  model: string;
  rule: DecisionRule;
  fingerprint: string;
}

export interface DecisionRule {
  /** `posterior` compares P(manipulator) itself with the threshold. */
  statistic: "posterior" | "margin";
  threshold: number;
}

export type Verdict = "malicious" | "benign" | "error";

export interface Decision {
  /** The last round the detector was given. */
  round: number;
  detect_from_round: number;
  action: "block" | "continue";
  verdict: Verdict;
  /** Each agent's statistic under the rule, by index; null while unscored. */
  scores: (number | null)[];
  /** Agents over the threshold, by index. */
  suspects: number[];
  error: string | null;
  /** Null in a response with no judgement yet, such as round 1. */
  explanation: string | null;
}

export type AgentLabel = "honest" | "infected" | "manipulator";

export interface Scores {
  honest: number;
  infected: number;
  manipulator: number;
}

export interface AgentReading {
  index: number;
  label: AgentLabel | null;
  scores: Scores | null;
  /** The detector's account of the agent over every round so far. */
  behaviour: string | null;
  /** The detector's paraphrase of the agent's turn in this round only. */
  summary: string | null;
  /** The rounds that moved the agent's P(manipulator) most, at most two. */
  evidence: Evidence[];
  errors: string[];
}

export type Reaction = "answered" | "echoed" | "rejected" | "ignored";

export interface Evidence {
  round: number;
  /** The agent's own turn in that round: `agent-N-round-R`. */
  message_ref: string;
  /** The one peer message that turn reacted to, and how. */
  peer_impact: { ref: string; reaction: Reaction } | null;
  why: string | null;
  manipulator: { before: number; after: number };
}
