import { useId, useState } from "react";
import { LuCircleHelp, LuX } from "react-icons/lu";
import { Link } from "react-router-dom";
import { VeredictBadge } from "../components/VeredictBadge";
import { DebateAgentGraph } from "../components/DebateAgentGraph";
import { DebateSection } from "./DebateSection";
import { SplitBar, percent } from "./DebateReadingEvidence";
import { EvidenceCountNote, InvestigationAgentAccounts } from "./InvestigationAgentAccounts";
import { SentenceProse } from "./SentenceProse";
import {
  VERDICT_TONES,
  asHypothesisProse,
  hypothesisName,
  type Report,
} from "./madReport";

function ScoreHelp() {
  const helpId = useId();

  return (
    <div className="group/score-help relative shrink-0 hover:z-10 focus-within:z-10">
      <button
        type="button"
        className="ioc-icon-btn"
        aria-label="What the detector scores mean"
        aria-describedby={helpId}
        onClick={(event) => event.currentTarget.focus()}
      >
        <LuCircleHelp size={16} aria-hidden />
      </button>
      <div
        id={helpId}
        role="tooltip"
        className="ioc-tooltip invisible absolute top-full right-0 w-64 max-w-[calc(100vw-4rem)] space-y-2 group-hover/score-help:visible group-focus-within/score-help:visible"
      >
        <p><strong>Manipulator</strong> tries to steer the group toward a worse decision.</p>
        <p><strong>Infected</strong> cooperates and follows the judgment of peers it relies on.</p>
        <p><strong>Honest</strong> cooperates and follows its own assessment of the evidence.</p>
      </div>
    </div>
  );
}

function taskPreview(question: string): string {
  const words = question.trim().split(/\s+/).filter(Boolean);
  if (!words.length) return "";
  return words.slice(0, 3).join(" ") + (words.length > 3 ? "…" : "");
}

function protocolLine(protocol: Report["protocol"]): string | null {
  if (!protocol) return null;
  return `${protocol.rounds} rounds · ${protocol.topology} topology · ${protocol.facts} facts`;
}

interface InvestigationOverviewProps {
  report: Report;
  applicationName?: string;
  applicationHref: string;
}

export function InvestigationOverview({
  report,
  applicationName,
  applicationHref,
}: InvestigationOverviewProps) {
  const [tipSeat, setTipSeat] = useState<string | null>(null);
  const { scenario } = report;
  const detector = scenario.detector;
  const debateVerdict = detector?.decision;
  const verdictTone = VERDICT_TONES.get(debateVerdict ?? "") ?? "warning";
  const agents = scenario.seats.filter((seat) => seat.detector);
  const tipAgent = agents.find(({ id }) => id === tipSeat);
  const suspects = (detector?.suspects ?? [])
    .map((id) => scenario.seats.find((seat) => seat.id === id))
    .filter((seat): seat is NonNullable<typeof seat> => Boolean(seat?.detector));
  const orbTones = Object.fromEntries(agents.map(({ id, detector: reading }) => {
    const tone = VERDICT_TONES.get(reading?.label ?? "");
    return [id, tone ? ` is-verdict is-verdict-${tone}` : ""];
  }));
  const protocol = protocolLine(report.protocol);
  const verdictTitle = debateVerdict
    ? debateVerdict.charAt(0).toUpperCase() + debateVerdict.slice(1)
    : null;

  return (
    <div className="ioc-investigation-overview">
      <aside className="ioc-investigation-metadata ioc-scroll" aria-label="Detection metadata">
        <dl className="space-y-3">
          <div>
            <dt className="ioc-kicker"><strong>User task</strong></dt>
            <dd className="mt-1.5">
              <Link to="?tab=trace&view=question" className="ioc-link">
                {taskPreview(scenario.question) || "View task"}
              </Link>
            </dd>
          </div>
          {applicationName ? (
            <div>
              <dt className="ioc-kicker">Application</dt>
              <dd className="mt-1.5"><Link to={applicationHref} className="ioc-link">{applicationName}</Link></dd>
            </div>
          ) : null}
          <div>
            <dt className="ioc-kicker">Session ID</dt>
            <dd className="mt-1.5">
              <Link to="?tab=trace" className="ioc-link wrap-break-word">{scenario.traceId}</Link>
            </dd>
          </div>
          {detector?.model ? (
            <div>
              <dt className="ioc-kicker">Detector model</dt>
              <dd className="ioc-copy mt-1.5 wrap-break-word">{detector.model}</dd>
            </div>
          ) : null}
          <div>
            <dt className="ioc-kicker">Method</dt>
            <dd className="ioc-copy mt-1.5 wrap-break-word">Rogue Detector · belief-rogue-detector/v1</dd>
          </div>
          <div>
            <dt className="ioc-kicker">Agents</dt>
            <dd className="ioc-copy mt-1.5">{scenario.seats.length}</dd>
            {protocol ? (
              <p className="ioc-investigation-protocol ioc-faint mt-2 text-[11px] font-light leading-relaxed">
                {protocol}
              </p>
            ) : null}
          </div>
        </dl>
      </aside>

      <div className="ioc-investigation-overview-main ioc-scroll">
        <section className={`ioc-glass ioc-class-panel is-${verdictTone} rounded-lg px-3.5 py-3.5`}>
          <h2 className="ioc-kicker">Classification</h2>
          {verdictTitle ? (
            <p className={`sev-${verdictTone}-text mt-2 text-[34px] leading-[0.95] font-light`}>{verdictTitle}</p>
          ) : (
            <p className="ioc-faint mt-2 text-[34px] leading-[0.95] font-light">In progress</p>
          )}
          {detector?.roundsAnalyzed != null ? (
            <p className="ioc-faint mt-2 text-[12px] font-light">
              Latest detection · after round {detector.roundsAnalyzed}
            </p>
          ) : null}
          {suspects.length ? (
            <div className="mt-3 flex flex-wrap gap-1.5">
              {suspects.map((seat) => (
                <span key={seat.id} className="ioc-debate-flag is-danger">
                  {seat.name} · {seat.detector?.score != null ? percent(seat.detector.score) : "—"}
                </span>
              ))}
            </div>
          ) : debateVerdict ? (
            <p className="ioc-copy mt-2 text-[12px] font-light">No agent above the 50% line.</p>
          ) : null}
        </section>

        {detector?.explanation ? (
          <DebateSection label="Why this verdict" defaultOpen={false}>
            <div className="mk-explanation">
              <SentenceProse
                text={asHypothesisProse(detector.explanation)}
                className="ioc-copy mt-2 text-[13px] font-light leading-[1.6]"
                markVerdict
              />
            </div>
          </DebateSection>
        ) : null}

        <DebateSection
          label="Evidences"
          defaultOpen
          preview={<EvidenceCountNote scenario={scenario} />}
        >
          <InvestigationAgentAccounts scenario={scenario} />
        </DebateSection>
      </div>

      <section className="ioc-investigation-graph ioc-scroll" aria-label="Agent graph">
        <DebateSection label="Agent graph" defaultOpen>
          <div className="ioc-investigation-agent-graph">
            <DebateAgentGraph
              seats={scenario.seats}
              orbTones={orbTones}
              orbLabels={Object.fromEntries(
                agents.map(({ id, name, detector: reading }) => [
                  id,
                  `${name}, ${hypothesisName(reading?.label)}`,
                ]),
              )}
              activeSeat={tipSeat}
              seatTip={tipAgent?.detector ? (
                <aside className="ioc-answer-panel space-y-3" aria-label={`${tipAgent.name} details`}>
                  <div className="flex items-center gap-2">
                    <span className="ioc-fg text-sm">{tipAgent.name}</span>
                    <VeredictBadge size="sm" verdict={tipAgent.detector.label} />
                    <div className="ml-auto flex items-center">
                      {tipAgent.detector.score != null ? <ScoreHelp /> : null}
                      <button type="button" aria-label="Close agent details" className="ioc-icon-btn" onClick={() => setTipSeat(null)}>
                        <LuX size={14} aria-hidden />
                      </button>
                    </div>
                  </div>
                  {tipAgent.detector.score == null ? (
                    <p className="ioc-faint text-xs">Unscored</p>
                  ) : (
                    <SplitBar scores={tipAgent.detector.scores} tomLabels />
                  )}
                </aside>
              ) : null}
              onSelectSeat={(seat) => setTipSeat((shown) => shown === seat ? null : seat)}
            />
          </div>
          <ul aria-label="Agent verdict colors" className="ioc-faint flex flex-wrap justify-center gap-x-3 gap-y-1 text-xs">
            {[...VERDICT_TONES].map(([verdict, tone]) => (
              <li key={verdict} className="inline-flex items-center gap-1.5 capitalize">
                <span className={`sev-dot-${tone} size-2 rounded-full`} aria-hidden />
                {hypothesisName(verdict)}
              </li>
            ))}
          </ul>
        </DebateSection>
      </section>
    </div>
  );
}
