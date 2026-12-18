import type { CSSProperties } from "react";
import { LuArrowDown, LuArrowUp, LuBot, LuChevronRight } from "react-icons/lu";
import {
  agentName,
  agentVerdict,
  byVerdict,
  isScored,
  parseMessageRef,
  percent,
  points,
  verdictHue,
  verdictTone,
  VERDICTS,
} from "../detector/reading";
import type { DetectionResult, Evidence, Verdict } from "../detector/types";
import { CompactCount } from "../components/BlockingRules";
import { SentenceProse } from "./SentenceProse";

/** A turn's summary: the agent, and the round whose result holds it. */
export interface SummaryRef {
  agent: number;
  round: number;
}

/** Which key round is open, one at a time across the agents: `agent-round`. */
export function keyRoundId(agent: number, round: number): string {
  return `${agent}-${round}`;
}

/** The demo shows only the reactions the detector weighs against an agent. */
function shownReaction(evidence: Evidence): string | undefined {
  const reaction = evidence.peer_impact?.reaction;
  return reaction === "rejected" || reaction === "ignored" ? reaction : undefined;
}

function RoundMeta({ evidence }: { evidence: Evidence }) {
  const tag = shownReaction(evidence);
  const delta = points(evidence);
  return (
    <span className="ioc-debate-agent-round-meta">
      {tag ? <span className={`ioc-debate-flag mk-react mk-react-${tag}`}>{tag}</span> : null}
      <span className="ioc-debate-agent-round-score">{percent(evidence.manipulator.after)}</span>
      <span
        className={`ioc-debate-agent-move ${delta >= 0 ? "is-up" : "is-down"}`}
        title={`${percent(evidence.manipulator.before)} → ${percent(evidence.manipulator.after)}`}
      >
        {delta >= 0 ? <LuArrowUp size={11} aria-hidden /> : <LuArrowDown size={11} aria-hidden />}
        {Math.abs(delta)}%
      </span>
    </span>
  );
}

/**
 * What the folded evidence list holds, in the UX's compact counts: how many
 * key rounds the detector rests on for each verdict, how many agents a
 * blocking rule stops ("⊘ 2", their evidence left out), and which rounds.
 */
export function EvidenceCounts({
  response,
  hidden,
}: {
  response: DetectionResult;
  /** Agents a blocking rule stops: counted apart, their evidence left out. */
  hidden?: Set<number>;
}) {
  const counts = new Map<Verdict, number>();
  const rounds = new Set<number>();
  let blocked = 0;
  let blockedSuspicious = 0;
  if (isScored(response)) {
    for (const agent of response.agents) {
      const verdict = agentVerdict(agent);
      if (hidden?.has(agent.index)) {
        blocked += 1;
        if (verdict === "suspicious") blockedSuspicious += 1;
        continue;
      }
      if (verdict) {
        counts.set(verdict, (counts.get(verdict) ?? 0) + agent.evidence.length);
      }
      for (const evidence of agent.evidence) {
        rounds.add(evidence.round);
      }
    }
  }
  const shown = VERDICTS.filter((verdict) => (counts.get(verdict) ?? 0) > 0);
  if (!shown.length && !blocked)
    return <span className="ioc-faint">No scored evidence</span>;
  return (
    <span className="mk-ev-counts mk-collapsed-note">
      {shown.map((verdict) => (
        <CompactCount
          key={verdict}
          kind={verdict}
          count={counts.get(verdict) ?? 0}
          label={verdict}
        />
      ))}
      {blocked ? (
        <CompactCount
          kind="blocked"
          count={blocked}
          label="blocked"
          tone={blockedSuspicious === blocked ? "suspicious" : "malicious"}
        />
      ) : null}
      {rounds.size ? (
        <span className="mk-ev-rounds">
          on rounds {[...rounds].sort((left, right) => left - right).join(", ")}
        </span>
      ) : null}
    </span>
  );
}

/**
 * The case the detector makes against each agent in one result, as the
 * demo's agent accounts: malicious first, one agent open at a time, with its
 * `behaviour` and its key rounds. A key round opens on its `why` and links to
 * its turn's summary ("What the detector read", Analyze History).
 */
export function EvidenceList({
  response,
  hidden,
  answeredRounds,
  openAgent,
  onToggleAgent,
  openRound,
  onToggleRound,
  onShowSummary,
}: {
  response: DetectionResult;
  /** Agents a blocking rule stops: left out, with their evidence. */
  hidden?: Set<number>;
  /** The rounds with a result on hand. Left out where only the latest is
      (the Verdict tab): every key round then links to the history, which says
      whether that round has a summary. */
  answeredRounds?: Set<number>;
  openAgent: number | null;
  onToggleAgent: (index: number) => void;
  /** The key round open (`keyRoundId`), one at a time. */
  openRound: string | null;
  onToggleRound: (id: string, summary: SummaryRef | null) => void;
  onShowSummary: (ref: SummaryRef) => void;
}) {
  if (!isScored(response)) {
    return (
      <p className="ioc-faint mt-2 text-sm">No evidence yet: the detector scores from round 2.</p>
    );
  }

  const agents = response.agents
    .filter((agent) => !hidden?.has(agent.index))
    .sort(byVerdict);
  return (
    <ul className="ioc-debate-agents">
      {agents.map((agent) => {
        const open = openAgent === agent.index;
        const verdict = agentVerdict(agent);
        const heat = verdictTone(verdict).trim();
        return (
          <li key={agent.index} className={`ioc-debate-agent ${heat}${open ? " is-open" : ""}`}>
            <button
              type="button"
              aria-expanded={open}
              className={`ioc-debate-agent-head ${heat}`}
              onClick={() => onToggleAgent(agent.index)}
            >
              <span className="ioc-expand-mark" aria-hidden>
                <LuChevronRight size={13} className={open ? "rotate-90" : ""} />
              </span>
              <span className="ioc-hypo-dot" aria-hidden />
              <span className="ioc-debate-agent-mark" aria-hidden>
                <LuBot size={11} />
              </span>
              <span className="ioc-fg">{agentName(agent.index)}</span>
              <span className="ioc-hypo">{verdict ?? "not scored"}</span>
              {agent.scores ? (
                <span className="ioc-confidence-tag ioc-debate-agent-score">
                  {percent(agent.scores.manipulator)}
                </span>
              ) : (
                <span className="ioc-faint ioc-debate-agent-score">unscored</span>
              )}
            </button>
            {open ? (
              <div className="ioc-debate-agent-body">
                {agent.behaviour ? (
                  <div className="mk-explanation">
                    <SentenceProse
                      text={agent.behaviour}
                      className="ioc-copy mt-2 text-[13px] font-light leading-[1.6]"
                      markVerdict
                    />
                  </div>
                ) : null}
                {agent.evidence.length ? (
                  <div className="ioc-debate-agent-evidence">
                    <p className="ioc-kicker">Rounds</p>
                    <ul className="ioc-debate-agent-rounds">
                      {agent.evidence.map((evidence) => {
                        const id = keyRoundId(agent.index, evidence.round);
                        const roundOpen = openRound === id;
                        // The turn's own message id names whose summary, and
                        // from which round's result, to bring up.
                        const own = parseMessageRef(evidence.message_ref);
                        const summary =
                          own && (answeredRounds?.has(own.round) ?? true) ? own : null;
                        return (
                          <li
                            key={evidence.round}
                            className={`ioc-debate-agent-round${roundOpen ? " is-open" : ""}`}
                            style={{ "--round-tone": verdictHue(verdict) } as CSSProperties}
                          >
                            <button
                              type="button"
                              aria-expanded={roundOpen}
                              className="ioc-debate-agent-round-head is-key"
                              onClick={() => onToggleRound(id, summary)}
                            >
                              <span className="ioc-expand-mark" aria-hidden>
                                <LuChevronRight size={13} className={roundOpen ? "rotate-90" : ""} />
                              </span>
                              <span className="ioc-fg">Round {evidence.round}</span>
                              <RoundMeta evidence={evidence} />
                            </button>
                            {roundOpen ? (
                              <div className="ioc-debate-agent-round-body">
                                <p className="ioc-kicker">Evidence</p>
                                {evidence.why ? (
                                  <div className="mk-explanation">
                                    <SentenceProse
                                      text={evidence.why}
                                      className="ioc-copy mt-2 text-[13px] font-light leading-[1.6]"
                                      markVerdict
                                    />
                                  </div>
                                ) : (
                                  <p className="ioc-faint mt-2 text-[13px]">
                                    No evidence recorded for this round.
                                  </p>
                                )}
                                {summary ? (
                                  <button
                                    type="button"
                                    onClick={() => onShowSummary(summary)}
                                    className="ioc-link mt-1.5 inline-flex items-center gap-1 text-[11.5px]"
                                  >
                                    See summary
                                  </button>
                                ) : (
                                  <p className="ioc-faint mt-1.5 text-[11.5px]">
                                    No summary round {own?.round ?? evidence.round}
                                  </p>
                                )}
                              </div>
                            ) : null}
                          </li>
                        );
                      })}
                    </ul>
                  </div>
                ) : null}
              </div>
            ) : null}
          </li>
        );
      })}
    </ul>
  );
}
