import { useEffect, useSyncExternalStore } from "react";
import {
  agentVerdict,
  traceStatus,
  type TraceStatus,
} from "../detector/reading";
import type { ApplicationInfo, TraceSummary } from "../detector/source";
import type { DetectionResult } from "../detector/types";
import { queryClient } from "../query/client";
import { queryKeys } from "../query/keys";
import type { BlockingSeverity } from "./rules";

/**
 * Which blocking rule each session ran under, as the mock records it per
 * investigation. The store says nothing about rules yet, so this browser
 * decides: a session takes the rule in force on its app when the browser
 * first sees it; the sessions already there when a rule is set, or when this
 * register starts, stay as they were (null). Kept in localStorage.
 */
const STORAGE_KEY = "radar:blocking-runs:v1";

type Register = Record<string, BlockingSeverity | null>;

const listeners = new Set<() => void>();
let current: Register | null = null;
let started = false;

function load(): Register {
  if (current) return current;
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    const parsed: unknown = raw ? JSON.parse(raw) : null;
    if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
      const register: Register = {};
      for (const [traceId, rule] of Object.entries(parsed)) {
        register[traceId] =
          rule === "malicious" || rule === "suspicious-and-malicious"
            ? rule
            : null;
      }
      started = true;
      return (current = register);
    }
  } catch {
    // An unreadable register starts again empty.
  }
  return (current = {});
}

function save(register: Register): void {
  current = register;
  started = true;
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(register));
  } catch {
    // Kept in memory for this tab.
  }
  listeners.forEach((listener) => listener());
}

/** Records the sessions not seen before, each under `ruleFor(appId)`; on the first run, under none. */
function record(traceIds: string[], rule: BlockingSeverity | null): void {
  const register = load();
  const fresh = traceIds.filter((traceId) => !(traceId in register));
  if (!fresh.length && started) return;
  const next = { ...register };
  for (const traceId of fresh) next[traceId] = started ? rule : null;
  save(next);
}

/**
 * Called just before a rule changes: the sessions already listed keep the rule
 * that was in force, so a new rule applies only to sessions found afterwards.
 */
export function recordListedSessions(
  ruleFor: (appId: string | null) => BlockingSeverity | null,
): void {
  const traces = queryClient.getQueryData<TraceSummary[]>(
    queryKeys.traces.all(),
  );
  if (!traces) return;
  const application = queryClient.getQueryData<ApplicationInfo | null>(
    queryKeys.application(),
  );
  record(
    traces.map((trace) => trace.traceId),
    ruleFor(application?.id ?? null),
  );
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/**
 * Each session's rule. Mounted once in the layout with the polled sessions,
 * it records every new session under the rule in force now.
 */
export function useSessionRules(): Register {
  return useSyncExternalStore(subscribe, load, () => ({}));
}

export function useRecordSessions(
  traces: TraceSummary[],
  loaded: boolean,
  rule: BlockingSeverity | null,
): void {
  useEffect(() => {
    if (loaded)
      record(
        traces.map((trace) => trace.traceId),
        rule,
      );
  }, [traces, loaded, rule]);
}

/** Whether a rule stops an agent with this verdict. */
export function blocks(
  rule: BlockingSeverity | null,
  verdict: string | null,
): boolean {
  if (!rule || !verdict) return false;
  return rule === "malicious"
    ? verdict === "malicious"
    : verdict === "malicious" || verdict === "suspicious";
}

/** The agents of a result that the rule blocks, by their verdict in that result. */
export function blockedAgents(
  result: DetectionResult | undefined,
  rule: BlockingSeverity | null,
): Set<number> {
  return new Set(
    (result?.agents ?? [])
      .filter((agent) => blocks(rule, agentVerdict(agent)))
      .map((agent) => agent.index),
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

export type BlockSeverity = "malicious" | "suspicious";

/** An agent a session's rule stops, and since when. */
export interface BlockedAgent {
  traceId: string;
  index: number;
  /** Its verdict in the latest result. */
  severity: BlockSeverity;
  /** The first stored result whose verdict the rule stops; the latest round until the history is read. */
  fromRound: number;
  /** The latest result's round. */
  toRound: number;
  /** P(manipulator) in the result of `fromRound`, and in the result before it (or the shared start). */
  score: number | null;
  previousScore: number | null;
}

/** A session under its rule: the rule, who it blocks and since when, and the verdict left. */
export interface SessionBlock {
  rule: BlockingSeverity | null;
  blocked: Set<number>;
  agents: BlockedAgent[];
  status: TraceStatus;
}

/** Where the history chart starts every line: the shared 50% of round 1. */
const START_SCORE = 0.5;

/**
 * Who a session's rule blocks (by the latest result) and, from its results in
 * round order (the history read and the latest), the round each was first
 * flagged in a verdict the rule stops.
 */
export function sessionBlock(
  traceId: string,
  latest: DetectionResult,
  rule: BlockingSeverity | null,
  results: DetectionResult[] = [latest],
): SessionBlock {
  const blocked = blockedAgents(latest, rule);
  const agents = [...blocked].map((index): BlockedAgent => {
    const at = results.findIndex((result) =>
      blocks(
        rule,
        agentVerdict(result.agents.find((agent) => agent.index === index)),
      ),
    );
    const first = at >= 0 ? results[at] : latest;
    const scoreIn = (result: DetectionResult | undefined) =>
      result?.agents.find((agent) => agent.index === index)?.scores
        ?.manipulator ?? null;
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
      severity:
        agentVerdict(latest.agents.find((agent) => agent.index === index)) ===
        "suspicious"
          ? "suspicious"
          : "malicious",
      fromRound: first.decision.round,
      toRound: latest.decision.round,
      score: scoreIn(first),
      previousScore: before ? scoreIn(before) : START_SCORE,
    };
  });
  return { rule, blocked, agents, status: statusWithout(latest, blocked) };
}

/** A session's blocking from its latest result alone (no history at hand). */
export function sessionBlocking(
  latest: DetectionResult,
  rule: BlockingSeverity | null,
): SessionBlock {
  return sessionBlock(latest.trace_id, latest, rule);
}

/** The blocked agents of every session, each agent once (as the UX counts an app's blocked agents). */
export function uniqueAgents(blocks: SessionBlock[]): BlockedAgent[] {
  const seen = new Map<number, BlockedAgent>();
  for (const block of blocks) {
    for (const agent of block.agents) {
      const known = seen.get(agent.index);
      if (
        !known ||
        (known.severity === "suspicious" && agent.severity === "malicious")
      ) {
        seen.set(agent.index, agent);
      }
    }
  }
  return [...seen.values()].sort((left, right) => left.index - right.index);
}
