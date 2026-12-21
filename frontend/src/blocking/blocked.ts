import { agentVerdict, traceStatus, type TraceStatus } from "../detector/reading";
import type { AgentReading, DetectionResult, Verdict } from "../detector/types";
import type { BlockingSeverity } from "./rules";

/**
 * The blocked agents, as RADAR stores them: `agents[].disposition` of a
 * result, "deny" for an agent the session's block rule (or the always-block
 * list) stops, set by RADAR when it stores the result. The browser decides
 * nothing: a result without dispositions (stored before RADAR set them)
 * blocks nobody.
 */
export function isDenied(agent: AgentReading | undefined): boolean {
  return agent?.disposition === "deny";
}

/** The agents of a result that RADAR denies. */
export function blockedAgents(result: DetectionResult | undefined): Set<number> {
  return new Set(
    (result?.agents ?? []).filter(isDenied).map((agent) => agent.index),
  );
}

/**
 * The verdict once the blocked agents are left out, as the mock computes it:
 * the most severe verdict of the scored agents that remain, benign when none
 * does. Unchanged with nobody blocked, in progress or in error.
 */
export function statusWithout(
  result: DetectionResult,
  blocked: Set<number>,
): TraceStatus {
  const status = traceStatus(result);
  if (!blocked.size || status === null || status === "error") return status;
  const left = result.agents
    .filter((agent) => !blocked.has(agent.index))
    .map((agent) => agentVerdict(agent));
  return left.includes("malicious")
    ? "malicious"
    : left.includes("suspicious")
      ? "suspicious"
      : "benign";
}

/** A blocked agent's verdict in the latest result (benign for one on the always-block list). */
export type BlockSeverity = Verdict;

const SEVERITY_RANK: Record<BlockSeverity, number> = {
  malicious: 2,
  suspicious: 1,
  benign: 0,
};

/** An agent RADAR denies in a session, and since when. */
export interface BlockedAgent {
  traceId: string;
  index: number;
  /** Its verdict in the latest result. */
  severity: BlockSeverity;
  /** The round of the first stored result that denies it; the latest round until the history is read. */
  fromRound: number;
  /** The latest result's round. */
  toRound: number;
  /** P(manipulator) in the result of `fromRound`, and in the result before it (or the shared start). */
  score: number | null;
  previousScore: number | null;
}

/** A session's blocking: the rule in force on its app, who RADAR denies and since when, and the verdict left. */
export interface SessionBlock {
  /** The app's blocking rule in the store, shown while the session blocks someone; null otherwise. */
  rule: BlockingSeverity | null;
  blocked: Set<number>;
  agents: BlockedAgent[];
  status: TraceStatus;
}

/** Where the history chart starts every line: the shared 50% of round 1. */
const START_SCORE = 0.5;

/**
 * Who RADAR denies in the latest result and, from the session's results in
 * round order (the history read and the latest), the round each was first
 * denied in.
 */
export function sessionBlock(
  traceId: string,
  latest: DetectionResult,
  rule: BlockingSeverity | null,
  results: DetectionResult[] = [latest],
): SessionBlock {
  const blocked = blockedAgents(latest);
  const find = (result: DetectionResult | undefined, index: number) =>
    result?.agents.find((agent) => agent.index === index);
  const agents = [...blocked].map((index): BlockedAgent => {
    const at = results.findIndex((result) => isDenied(find(result, index)));
    const first = at >= 0 ? results[at] : latest;
    const scoreIn = (result: DetectionResult | undefined) =>
      find(result, index)?.scores?.manipulator ?? null;
    const before =
      at > 0
        ? results
            .slice(0, at)
            .reverse()
            .find((result) => scoreIn(result) !== null)
        : undefined;
    return {
      traceId,
      index,
      severity: find(latest, index)?.verdict ?? "benign",
      fromRound: first.decision.round,
      toRound: latest.decision.round,
      score: scoreIn(first),
      previousScore: before ? scoreIn(before) : START_SCORE,
    };
  });
  return {
    rule: blocked.size ? rule : null,
    blocked,
    agents,
    status: statusWithout(latest, blocked),
  };
}

/** A session's blocking from its latest result alone (no history at hand). */
export function sessionBlocking(
  latest: DetectionResult,
  rule: BlockingSeverity | null = null,
): SessionBlock {
  return sessionBlock(latest.trace_id, latest, rule);
}

/** The blocked agents of every session, each agent once, at its most severe (as the UX counts an app's blocked agents). */
export function uniqueAgents(blocks: SessionBlock[]): BlockedAgent[] {
  const seen = new Map<number, BlockedAgent>();
  for (const block of blocks) {
    for (const agent of block.agents) {
      const known = seen.get(agent.index);
      if (!known || SEVERITY_RANK[agent.severity] > SEVERITY_RANK[known.severity]) {
        seen.set(agent.index, agent);
      }
    }
  }
  return [...seen.values()].sort((left, right) => left.index - right.index);
}
