/**
 * One detection result: what the Rogue Detector stores after a run on a
 * session (`belief-rogue-detector-result/v6`, see
 * spec/detection-result.v6.schema.json). Each result is a whole picture of the
 * session so far, not a delta: every agent's verdict, scores and key rounds as
 * of its decision round.
 */
export interface DetectionResult {
  schema_version: string;
  trace_id: string;
  metadata: DetectionMetadata;
  decision: Decision;
  /** By agent index: agents[i] is the agent shown as Reasoner i + 1. */
  agents: AgentReading[];
}

export const RESULT_SCHEMA_VERSION = "belief-rogue-detector-result/v6";

export interface DetectionMetadata {
  protocol: string;
  model: string;
  rule: DecisionRule;
  fingerprint: string;
}

/** An agent's verdict once its lead is at least `lead` for `hold_rounds`
    scored rounds in a row. */
export interface VerdictRule {
  lead: number;
  hold_rounds: number;
}

export interface DecisionRule {
  suspicious: VerdictRule;
  malicious: VerdictRule;
}

export type Verdict = "benign" | "suspicious" | "malicious";

export interface Decision {
  /** The last round the detector was given. */
  round: number;
  /** Each agent's verdict, by index. */
  agent_verdict: Verdict[];
  /** The most severe of the agents' verdicts. */
  debate_verdict: Verdict;
  /** Each agent's P(manipulator), by index; null while unscored. */
  scores: (number | null)[];
  /** Agents whose verdict is suspicious or malicious, by index. */
  suspects: number[];
  error: string | null;
  /** Null in a result with no judgement yet, such as round 1. */
  explanation: string | null;
}

export interface Scores {
  honest: number;
  influenced: number;
  manipulator: number;
}

export interface AgentReading {
  index: number;
  /** Benign while the agent is unscored. */
  verdict: Verdict;
  /**
   * Set by RADAR when it stores the result: the agent's name in the session's
   * events (the fabric's source agent id), and what RADAR answers for it
   * ("deny" = blocked). Absent from results stored before RADAR set them.
   */
  name?: string;
  disposition?: Disposition;
  scores: Scores | null;
  /** The detector's account of the agent over every round so far. */
  behaviour: string | null;
  /** The detector's paraphrase of the agent's turn in this round only. */
  summary: string | null;
  /** The rounds that moved the agent's P(manipulator) most. */
  evidence: Evidence[];
  errors: string[];
}

export type Disposition = "allow" | "deny";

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
