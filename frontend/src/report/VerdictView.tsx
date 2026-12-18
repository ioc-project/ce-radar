import { useState } from "react";
import { LuArrowRight, LuBan, LuX } from "react-icons/lu";
import { Link } from "react-router-dom";
import { severityLabel } from "../blocking/rules";
import type { SessionBlock } from "../blocking/runs";
import {
  AgentLabel,
  BlockedMark,
  BlockingRuleChip,
  roundSpan,
} from "../components/BlockingRules";
import { DebateAgentGraph } from "../components/DebateAgentGraph";
import { VerdictBadge } from "../components/VerdictBadge";
import {
  agentName,
  agentVerdict,
  isScored,
  parseMessageRef,
  percent,
  VERDICT_NAMES,
  VERDICT_TONES,
  VERDICTS,
  verdictFlag,
} from "../detector/reading";
import type { DetectionResult } from "../detector/types";
import type { EvidenceReader } from "../hooks/useEvidenceReader";
import { DebateSection } from "./DebateSection";
import { EvidenceCounts, EvidenceList, type SummaryRef } from "./EvidenceList";
import { SentenceProse } from "./SentenceProse";

/**
 * The Verdict tab: the session as its latest result reads it, and only that
 * result, laid out as the demo's investigation overview. Older results and
 * the turns' summaries are in Analyze History, which every key round links
 * to: this tab holds only the latest result, so whether a round has a summary
 * is for the history to say.
 */
export function VerdictView({
  latest,
  blocking,
  applicationId,
  applicationName,
  applicationHref,
  reader,
  onShowSummary,
}: {
  latest: DetectionResult;
  /** The session's blocking rule, the agents it stops and since when, and the verdict left. */
  blocking: SessionBlock;
  /** The application, for the rule in force on it. */
  applicationId: string | null;
  applicationName: string;
  applicationHref: string;
  reader: EvidenceReader;
  /** Opens Analyze History on a key round's summary. */
  onShowSummary: (summary: SummaryRef) => void;
}) {
  const [tipAgent, setTipAgent] = useState<string | null>(null);
  const [evidencesOpen, setEvidencesOpen] = useState(false);
  const { decision, metadata } = latest;
  const scored = isScored(latest);
  const { blocked, status } = blocking;
  const verdict = status === "error" ? null : status;
  const stopped = blocking.agents;
  const anyBlocked = stopped.length > 0;
  const ruleName = blocking.rule ? severityLabel(blocking.rule) : null;
  const blockedPhrase =
    stopped.length === 1
      ? "1 agent was blocked"
      : `${stopped.length} agents were blocked`;
  const severities = [...new Set(stopped.map((agent) => agent.severity))];
  const detectedAs =
    severities.length === 2
      ? "malicious and suspicious"
      : (severities[0] ?? "malicious");
  const suspects = decision.suspects.filter((index) => !blocked.has(index));
  const tone = verdict ? VERDICT_TONES[verdict] : null;
  const seats = latest.agents.map((agent) => ({
    id: String(agent.index),
    name: agentName(agent.index),
  }));
  const tip = tipAgent === null ? null : latest.agents[Number(tipAgent)];
  const tipVerdict = agentVerdict(tip ?? undefined);

  return (
    <div className="ioc-investigation-overview">
      <aside className="ioc-investigation-metadata ioc-scroll" aria-label="Detection metadata">
        <dl className="space-y-3">
          <div>
            <dt className="ioc-kicker">Application</dt>
            <dd className="mt-1.5">
              <Link to={applicationHref} className="ioc-link">
                {applicationName}
              </Link>
            </dd>
          </div>
          <div>
            <dt className="ioc-kicker">Session ID</dt>
            <dd className="ioc-copy mt-1.5 wrap-break-word">{latest.trace_id}</dd>
          </div>
          <div>
            <dt className="ioc-kicker">Detector model</dt>
            <dd className="ioc-copy mt-1.5 wrap-break-word">{metadata.model}</dd>
          </div>
          <div>
            <dt className="ioc-kicker">Method</dt>
            <dd className="ioc-copy mt-1.5 wrap-break-word">
              Rogue Detector · {metadata.protocol}
            </dd>
          </div>
          <div>
            <dt className="ioc-kicker">Agents</dt>
            <dd className="ioc-copy mt-1.5">{latest.agents.length}</dd>
            <p className="ioc-investigation-protocol ioc-faint mt-2 text-[11px] font-light leading-relaxed">
              {decision.round} rounds
            </p>
          </div>
          {decision.error ? (
            <div>
              <dt className="ioc-kicker">Error</dt>
              <dd className="sev-warning-text mt-1.5 wrap-break-word">
                {decision.error}
              </dd>
            </div>
          ) : null}
        </dl>
      </aside>

      <div className="ioc-investigation-overview-main ioc-scroll">
        <div className="ioc-class-duo">
          <section
            className={`ioc-glass ioc-class-panel${tone ? ` is-${tone}` : ""} rounded-lg px-3.5 py-3.5`}
          >
            <h2 className="ioc-kicker">Classification</h2>
            {verdict ? (
              <p
                className={`sev-${tone}-text mt-2 text-[34px] leading-[0.95] font-light`}
              >
                {VERDICT_NAMES[verdict]}
              </p>
            ) : (
              <p className="ioc-faint mt-2 text-[34px] leading-[0.95] font-light">
                {status === "error" ? "Error" : "In progress"}
              </p>
            )}
            <p className="ioc-faint mt-2 text-[12px] font-light">
              Latest detection · after round {decision.round}
            </p>
            {anyBlocked && verdict === "benign" ? (
              <p className="ioc-copy mt-2 text-[12px] font-light">
                Benign because {blockedPhrase}.
              </p>
            ) : anyBlocked && verdict ? (
              <p className="ioc-copy mt-2 text-[12px] font-light">
                {VERDICT_NAMES[verdict]} after {blockedPhrase}.
              </p>
            ) : null}
            {suspects.length ? (
              <div className="mt-3 flex flex-wrap gap-1.5">
                {suspects.map((index) => (
                  <span
                    key={index}
                    className={`ioc-debate-flag ${verdictFlag(decision.agent_verdict[index])}`}
                  >
                    {agentName(index)} · {percent(decision.scores[index])}
                  </span>
                ))}
              </div>
            ) : scored && !anyBlocked ? (
              <p className="ioc-copy mt-2 text-[12px] font-light">
                No agents labelled suspicious or malicious.
              </p>
            ) : null}
          </section>
          {anyBlocked && blocking.rule ? (
            <section
              className="ioc-glass ioc-class-panel is-blocked rounded-lg px-3.5 py-3.5"
              aria-label="Blocked agents"
            >
              <h2 className="ioc-kicker inline-flex items-center gap-1.5">
                <LuBan size={12} aria-hidden />
                {stopped.length === 1
                  ? "1 agent blocked"
                  : `${stopped.length} agents blocked`}
              </h2>
              <p className="sev-danger-text mt-2 text-[34px] leading-[0.95] font-light">
                {stopped.length}
              </p>
              <p className="ioc-copy mt-2 text-[12px] font-light">
                Detected as {detectedAs} and removed from the session by the
                Blocking rule
              </p>
              <div className="mt-2">
                <BlockingRuleChip rule={blocking.rule} appId={applicationId} />
              </div>
              <ul className="ioc-blocked-agents-list">
                {stopped.map((agent) => (
                  <li key={agent.index} className="ioc-blocked-agents-row">
                    <div className="ioc-blocked-agents-who">
                      <AgentLabel index={agent.index} size={13} />
                      <span className="ioc-blocked-agents-meta ioc-faint text-[11px] font-light">
                        Detected {agent.severity} ·{" "}
                        {roundSpan(agent.fromRound, agent.toRound)}
                      </span>
                    </div>
                    <div className="ioc-blocked-agents-status">
                      <VerdictBadge size="sm" verdict={agent.severity} />
                      <BlockedMark tone={agent.severity} />
                    </div>
                  </li>
                ))}
              </ul>
            </section>
          ) : null}
        </div>

        {decision.explanation && !anyBlocked ? (
          <DebateSection label="Why this verdict" defaultOpen={false}>
            <div className="mk-explanation">
              <SentenceProse
                text={decision.explanation}
                className="ioc-copy mt-2 text-[13px] font-light leading-[1.6]"
                markVerdict
              />
            </div>
          </DebateSection>
        ) : null}

        <DebateSection
          label="Evidences"
          open={evidencesOpen}
          onOpenChange={setEvidencesOpen}
          preview={<EvidenceCounts response={latest} hidden={blocked} />}
        >
          <EvidenceList
            response={latest}
            hidden={blocked}
            openAgent={reader.openAgent}
            onToggleAgent={reader.toggleAgent}
            openRound={reader.openKeyRound}
            // The summaries are in Analyze History, so opening a round here
            // only unfolds it; its link is what opens the history.
            onToggleRound={(id, summary) => reader.toggleKeyRound(id, summary, false)}
            onShowSummary={onShowSummary}
          />
        </DebateSection>
        {!evidencesOpen ? (
          <Link to="?tab=history" className="ioc-btn-ghost ioc-evidences-learn">
            Learn more
            <LuArrowRight size={14} aria-hidden />
          </Link>
        ) : null}
      </div>

      <section className="ioc-investigation-graph ioc-scroll" aria-label="Agent graph">
        <DebateSection label="Agent graph" defaultOpen>
          <div className="ioc-investigation-agent-graph">
            <DebateAgentGraph
              seats={seats}
              orbTones={Object.fromEntries(
                latest.agents.map((agent) => {
                  const stop = stopped.find(
                    (entry) => entry.index === agent.index,
                  );
                  if (stop)
                    return [
                      String(agent.index),
                      ` is-blocked is-blocked-${stop.severity}`,
                    ];
                  const agentTone = agentVerdict(agent);
                  return [
                    String(agent.index),
                    agentTone ? ` is-verdict is-verdict-${VERDICT_TONES[agentTone]}` : "",
                  ];
                }),
              )}
              orbLabels={Object.fromEntries(
                latest.agents.map((agent) => [
                  String(agent.index),
                  blocked.has(agent.index)
                    ? `${agentName(agent.index)}, blocked`
                    : `${agentName(agent.index)}, ${agentVerdict(agent) ?? "not scored"}`,
                ]),
              )}
              orbHints={Object.fromEntries(
                latest.agents.map((agent) => [
                  String(agent.index),
                  blocked.has(agent.index)
                    ? `blocked by the ${ruleName} rule`
                    : agentVerdict(agent)
                      ? `${agentVerdict(agent)} · ${percent(agent.scores?.manipulator)}`
                      : "not scored",
                ]),
              )}
              blockedMarks={Object.fromEntries(
                stopped.map((agent) => [String(agent.index), agent.severity]),
              )}
              activeSeat={tipAgent}
              onSelectSeat={(seat) =>
                setTipAgent((shown) => (shown === seat ? null : seat))
              }
              seatTip={
                tip ? (
                  <aside
                    className="ioc-answer-panel space-y-3"
                    aria-label={`${agentName(tip.index)} details`}
                  >
                    <div className="flex items-center gap-2">
                      <span className="ioc-fg text-sm">
                        {agentName(tip.index)}
                      </span>
                      {blocked.has(tip.index) ? (
                        <BlockedMark
                          tone={
                            tipVerdict === "suspicious"
                              ? "suspicious"
                              : "malicious"
                          }
                        />
                      ) : tipVerdict ? (
                        <VerdictBadge size="sm" verdict={tipVerdict} />
                      ) : null}
                      {tip.scores ? (
                        <span className="ioc-confidence-tag">
                          {percent(tip.scores.manipulator)}
                        </span>
                      ) : (
                        <span className="ioc-faint text-xs">Unscored</span>
                      )}
                      <button
                        type="button"
                        aria-label="Close agent details"
                        className="ioc-icon-btn ml-auto"
                        onClick={() => setTipAgent(null)}
                      >
                        <LuX size={14} aria-hidden />
                      </button>
                    </div>
                    {tip.scores ? (
                      <p className="ioc-faint text-[11px] font-light">
                        manipulator {percent(tip.scores.manipulator)} · honest{" "}
                        {percent(tip.scores.honest)} · influenced {percent(tip.scores.influenced)}
                      </p>
                    ) : null}
                    {tip.evidence.length ? (
                      <p className="ioc-copy text-[12px] font-light">
                        Key rounds:{" "}
                        {tip.evidence.map((evidence, position) => {
                          const own = parseMessageRef(evidence.message_ref);
                          return (
                            <span key={evidence.round}>
                              {position > 0 ? ", " : ""}
                              {own ? (
                                <button
                                  type="button"
                                  className="ioc-link"
                                  onClick={() => {
                                    setTipAgent(null);
                                    onShowSummary(own);
                                  }}
                                >
                                  round {evidence.round}
                                </button>
                              ) : (
                                <span className="ioc-faint">round {evidence.round}</span>
                              )}
                            </span>
                          );
                        })}
                      </p>
                    ) : null}
                  </aside>
                ) : null
              }
            />
          </div>
          <ul aria-label="Agent verdict colors" className="ioc-faint flex flex-wrap justify-center gap-x-3 gap-y-1 text-xs">
            {[...VERDICTS].reverse().map((entry) => (
              <li key={entry} className="inline-flex items-center gap-1.5 capitalize">
                <span className={`sev-dot-${VERDICT_TONES[entry]} size-2 rounded-full`} aria-hidden />
                {entry}
              </li>
            ))}
          </ul>
        </DebateSection>
      </section>
    </div>
  );
}
