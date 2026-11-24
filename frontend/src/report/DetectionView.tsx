import { useState } from "react";
import { LuBot, LuX } from "react-icons/lu";
import {
  agentName,
  labelFlag,
  parseMessageRef,
  percent,
} from "../detector/reading";
import type { DetectionResult } from "../detector/types";
import type { EvidenceReader } from "../hooks/useEvidenceReader";
import { AgentRing } from "./AgentRing";
import { ClassificationPanel } from "./ClassificationPanel";
import { DebateSection } from "./DebateSection";
import { DetectionFacts } from "./DetectionFacts";
import { DetectorProse } from "./DetectorProse";
import {
  EvidenceCounts,
  EvidenceList,
  type SummaryRef,
} from "./EvidenceList";

/**
 * The trace as the latest response reads it, and only that response: the
 * facts on the left, the agents on a ring in the middle, the call on the
 * right with the detector's reasons and its evidence folded under it. Older
 * responses and the turns' summaries are read in the detection history,
 * which a key round links to.
 */
export function DetectionView({
  latest,
  answeredRounds,
  applicationName,
  applicationHref,
  historyLabel,
  reader,
  onOpenHistory,
}: {
  latest: DetectionResult;
  /** The rounds the detector sent a response for. */
  answeredRounds: Set<number>;
  applicationName: string;
  applicationHref: string;
  /** The name of the history, said on the links into it. */
  historyLabel: string;
  reader: EvidenceReader;
  /** Opens the history on the latest response, on a summary if given. */
  onOpenHistory: (summary?: SummaryRef) => void;
}) {
  const [tipAgent, setTipAgent] = useState<number | null>(null);
  const tipReading = tipAgent === null ? null : latest.agents[tipAgent];
  const summaryPlace = `in ${historyLabel}`;

  const agentTip = tipReading ? (
    <aside className="ioc-answer-panel">
      <div className="ioc-answer-panel-head">
        <span className="ioc-agent-mark" aria-hidden>
          <LuBot size={14} />
        </span>
        <span className="ioc-agent-name">
          {agentName(tipReading.index)}
          {tipReading.label ? (
            <span className={`ioc-debate-flag ${labelFlag(tipReading.label)}`}>
              {tipReading.label}
            </span>
          ) : null}
        </span>
        <button
          type="button"
          onClick={() => setTipAgent(null)}
          aria-label="Close"
          className="ioc-icon-btn"
        >
          <LuX size={14} />
        </button>
      </div>
      <p className="ioc-faint text-[11px] font-light">
        {tipReading.scores
          ? `manipulator ${percent(tipReading.scores.manipulator)} · honest ${percent(tipReading.scores.honest)} · infected ${percent(tipReading.scores.infected)}`
          : "not scored yet"}
      </p>
      {tipReading.evidence.length > 0 ? (
        <p className="ioc-copy mt-1 text-[12px] font-light">
          Key rounds:{" "}
          {tipReading.evidence.map((evidence, position) => {
            const own = parseMessageRef(evidence.message_ref);
            return (
              <span key={evidence.round}>
                {position > 0 ? ", " : ""}
                {own && answeredRounds.has(own.round) ? (
                  <button
                    type="button"
                    onClick={() => {
                      setTipAgent(null);
                      onOpenHistory(own);
                    }}
                    className="ioc-link"
                  >
                    round {evidence.round}
                  </button>
                ) : (
                  <span className="ioc-faint">round {evidence.round}</span>
                )}
              </span>
            );
          })}{" "}
          <span className="ioc-faint">→ summary {summaryPlace}</span>
        </p>
      ) : null}
    </aside>
  ) : null;

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12">
      <DetectionFacts
        latest={latest}
        applicationName={applicationName}
        applicationHref={applicationHref}
      />

      <section className="ioc-hairline min-w-0 border-b lg:col-span-5 lg:border-b-0 lg:border-r">
        <div className="ioc-debate-stack min-w-0 p-4">
          <DebateSection
            label="Agent graph"
            note={`latest response · round ${latest.decision.round}`}
          >
            <AgentRing
              agents={latest.agents.map((agent) => ({
                index: agent.index,
                label: agent.label,
                score: agent.scores?.manipulator ?? null,
              }))}
              showScores
              activeAgent={tipAgent}
              agentTip={agentTip}
              onSelectAgent={(index) =>
                setTipAgent((current) => (current === index ? null : index))
              }
              onCloseTip={() => setTipAgent(null)}
            />
          </DebateSection>
        </div>
      </section>

      <aside className="min-w-0 space-y-3 p-4 lg:col-span-4">
        <ClassificationPanel latest={latest} />
        <DebateSection label="Why this verdict" defaultOpen={false}>
          <DetectorProse
            text={latest.decision.explanation}
            empty={<p>No explanation yet: the detector scores from round 2.</p>}
          />
        </DebateSection>
        <DebateSection
          label="Evidences"
          defaultOpen={false}
          preview={<EvidenceCounts response={latest} />}
        >
          <EvidenceList
            response={latest}
            answeredRounds={answeredRounds}
            openAgent={reader.openAgent}
            onToggleAgent={reader.toggleAgent}
            openRound={reader.openKeyRound}
            // The summaries are in the history, so opening a round here only
            // unfolds it; its link is what opens the history.
            onToggleRound={(id, summary) =>
              reader.toggleKeyRound(id, summary, false)
            }
            summaryPlace={summaryPlace}
            onShowSummary={onOpenHistory}
          />
        </DebateSection>
      </aside>
    </div>
  );
}
