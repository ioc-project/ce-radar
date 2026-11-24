import type { CSSProperties } from "react";
import { LuArrowDown, LuArrowRight, LuArrowUp, LuBot } from "react-icons/lu";
import {
  agentName,
  byLabel,
  isScored,
  labelHue,
  labelTone,
  parseMessageRef,
  percent,
  points,
} from "../detector/reading";
import type {
  AgentLabel,
  AgentReading,
  DetectionResult,
  Evidence,
  Scores,
} from "../detector/types";
import { DetectorProse } from "./DetectorProse";
import { ExpandMark } from "./ExpandCue";

/** A turn's summary: the agent, and the round whose response holds it. */
export interface SummaryRef {
  agent: number;
  round: number;
}

/** Which key round is open, one at a time across the agents: `agent-round`. */
export function keyRoundId(agent: number, round: number): string {
  return `${agent}-${round}`;
}

/** The three shares the detector splits one point across, as a bar. */
function SplitBar({ scores }: { scores: Scores }) {
  const parts = [
    { key: "honest", tone: "is-honest", value: scores.honest },
    { key: "infected", tone: "is-infected", value: scores.infected },
    { key: "manipulator", tone: "is-manipulator", value: scores.manipulator },
  ];
  return (
    <div className="ioc-debate-split">
      <div className="ioc-debate-split-bar">
        {parts.map((part) => (
          <span
            key={part.key}
            className={`ioc-debate-split-part ${part.tone}`}
            style={{ flexGrow: Math.max(part.value, 0.001) }}
          />
        ))}
      </div>
      <ul className="ioc-debate-split-keys">
        {parts.map((part) => (
          <li key={part.key}>
            <span className={`ioc-debate-split-dot ${part.tone}`} aria-hidden />
            {part.key}
            <span className="ioc-debate-split-value">
              {percent(part.value)}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

const COUNTED: AgentLabel[] = ["manipulator", "infected", "honest"];

/**
 * What the folded evidence list holds: how many key rounds the detector
 * rests on for each label, and which rounds those are.
 */
export function EvidenceCounts({ response }: { response: DetectionResult }) {
  const counts = new Map<AgentLabel, number>();
  const rounds = new Set<number>();
  if (isScored(response)) {
    for (const agent of response.agents) {
      if (agent.label) {
        counts.set(
          agent.label,
          (counts.get(agent.label) ?? 0) + agent.evidence.length,
        );
      }
      for (const evidence of agent.evidence) {
        rounds.add(evidence.round);
      }
    }
  }
  const shown = COUNTED.filter((label) => (counts.get(label) ?? 0) > 0);
  return (
    <span className="ioc-evidence-counts">
      {shown.length > 0 ? (
        shown.map((label) => (
          <span key={label} className={`ioc-evidence-count is-${label}`}>
            {counts.get(label)} {label}
          </span>
        ))
      ) : (
        <span className="ioc-faint">0</span>
      )}
      {rounds.size > 0 ? (
        <span className="ioc-evidence-rounds">
          on rounds {[...rounds].sort((left, right) => left - right).join(", ")}
        </span>
      ) : null}
    </span>
  );
}

/**
 * One key round of an agent: the round, how its turn treated the peer
 * message it reacted to, and where that left P(manipulator). Opened, the
 * detector says why the score moved, and the turn's summary is a link away.
 */
function KeyRound({
  agent,
  evidence,
  open,
  summary,
  summaryPlace,
  onToggle,
  onShowSummary,
}: {
  agent: AgentReading;
  evidence: Evidence;
  open: boolean;
  /** The turn's summary, or null where the detector sent no response for
      that round. */
  summary: SummaryRef | null;
  /** Where the summary is read, said on the link to it. */
  summaryPlace: string;
  onToggle: () => void;
  onShowSummary: (ref: SummaryRef) => void;
}) {
  const move = points(evidence);
  return (
    <li
      className={`ioc-debate-agent-round${open ? " is-open" : ""}`}
      style={{ "--round-tone": labelHue(agent.label) } as CSSProperties}
    >
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        className="ioc-debate-agent-round-head is-key"
      >
        <ExpandMark open={open} />
        <span className="ioc-fg">Round {evidence.round}</span>
        {evidence.peer_impact ? (
          <span
            className={`ioc-debate-flag ioc-react ioc-react-${evidence.peer_impact.reaction}`}
          >
            {evidence.peer_impact.reaction}
          </span>
        ) : (
          <span className="ioc-debate-flag">no peer</span>
        )}
        <span className="ioc-debate-agent-round-score">
          {percent(evidence.manipulator.after)}
        </span>
        <span
          className={`ioc-debate-agent-move${move >= 0 ? " is-up" : " is-down"}`}
          title={`${percent(evidence.manipulator.before)} → ${percent(evidence.manipulator.after)}`}
        >
          {move >= 0 ? (
            <LuArrowUp size={11} aria-hidden />
          ) : (
            <LuArrowDown size={11} aria-hidden />
          )}
          {Math.abs(move)}%
        </span>
      </button>
      {open ? (
        <div className="ioc-debate-agent-round-body">
          <p className="ioc-kicker">Why the score moved</p>
          <DetectorProse text={evidence.why} quiet />
          {summary ? (
            <button
              type="button"
              onClick={() => onShowSummary(summary)}
              className="ioc-link mt-1.5 inline-flex items-center gap-1 text-[13px]"
            >
              Its round {evidence.round} summary {summaryPlace}
              <LuArrowRight size={12} aria-hidden />
            </button>
          ) : (
            <p className="ioc-faint mt-1.5 text-[13px]">
              No summary: no detection response for round {evidence.round}.
            </p>
          )}
        </div>
      ) : null}
    </li>
  );
}

/**
 * The case the detector makes against each agent in one response,
 * manipulators first, one agent open at a time: its split, its account of
 * the agent over every round so far, and the key rounds that account rests
 * on. A key round links to its turn's summary, which is read only in the
 * detection history.
 */
export function EvidenceList({
  response,
  answeredRounds,
  openAgent,
  onToggleAgent,
  openRound,
  onToggleRound,
  summaryPlace,
  onShowSummary,
}: {
  response: DetectionResult;
  /** The rounds the detector sent a response for. */
  answeredRounds: Set<number>;
  openAgent: number | null;
  onToggleAgent: (index: number) => void;
  /** The key round open (`keyRoundId`), one at a time. */
  openRound: string | null;
  /** Asked with the turn's summary, where there is one to point at. */
  onToggleRound: (id: string, summary: SummaryRef | null) => void;
  summaryPlace: string;
  onShowSummary: (ref: SummaryRef) => void;
}) {
  if (!isScored(response)) {
    return (
      <p className="ioc-copy text-[12.5px] font-light">
        No evidence yet: the detector scores from round 2.
      </p>
    );
  }

  const agents = [...response.agents].sort(byLabel);
  return (
    <ul className="ioc-debate-agents">
      {agents.map((agent) => {
        const open = openAgent === agent.index;
        return (
          <li
            key={agent.index}
            className={`ioc-debate-agent${labelTone(agent.label)}${
              open ? " is-open" : ""
            }`}
          >
            <button
              type="button"
              onClick={() => onToggleAgent(agent.index)}
              aria-expanded={open}
              className={`ioc-debate-agent-head${labelTone(agent.label)}`}
            >
              <ExpandMark open={open} />
              <span className="ioc-debate-agent-mark" aria-hidden>
                <LuBot size={11} />
              </span>
              <span className="ioc-fg">{agentName(agent.index)}</span>
              <span className="ioc-faint">{agent.label ?? "not scored"}</span>
              <span className="ioc-confidence-tag ioc-debate-agent-score">
                {percent(agent.scores?.manipulator)}
              </span>
            </button>
            {open && agent.scores ? (
              <div className="ioc-debate-agent-body">
                <SplitBar scores={agent.scores} />
                <DetectorProse text={agent.behaviour} />
                <div className="ioc-debate-agent-evidence">
                  <p className="ioc-kicker">Rounds</p>
                  <ul className="ioc-debate-agent-rounds">
                    {agent.evidence.map((evidence) => {
                      const id = keyRoundId(agent.index, evidence.round);
                      // The turn's own message id names whose summary, and
                      // from which round's response, to bring up.
                      const own = parseMessageRef(evidence.message_ref);
                      const summary =
                        own && answeredRounds.has(own.round) ? own : null;
                      return (
                        <KeyRound
                          key={id}
                          agent={agent}
                          evidence={evidence}
                          open={openRound === id}
                          summary={summary}
                          summaryPlace={summaryPlace}
                          onToggle={() => onToggleRound(id, summary)}
                          onShowSummary={onShowSummary}
                        />
                      );
                    })}
                  </ul>
                </div>
              </div>
            ) : null}
          </li>
        );
      })}
    </ul>
  );
}
