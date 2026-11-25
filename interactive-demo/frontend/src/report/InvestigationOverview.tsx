import { useId, useState } from "react";
import { LuCircleHelp, LuX } from "react-icons/lu";
import { Link } from "react-router-dom";
import { VeredictBadge } from "../components/VeredictBadge";
import { SplitBar } from "./DebateReadingEvidence";
import { DebateAgentGraph } from "../components/DebateAgentGraph";
import { InvestigationAgentAccounts } from "./InvestigationAgentAccounts";
import { SentenceProse, splitProseSentences } from "./SentenceProse";
import { VERDICT_TONES, type Report } from "./madReport";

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
        <p><strong>Influenced</strong> cooperates and follows the judgment of peers it relies on.</p>
        <p><strong>Honest</strong> cooperates and follows its own assessment of the evidence.</p>
      </div>
    </div>
  );
}

interface InvestigationOverviewProps {
  report: Report;
  applicationName?: string;
  applicationHref: string;
  traceHref: string;
}

export function InvestigationOverview({
  report,
  applicationName,
  applicationHref,
  traceHref,
}: InvestigationOverviewProps) {
  const [tipSeat, setTipSeat] = useState<string | null>(null);
  const { scenario } = report;
  const questionWords = scenario.question.trim().split(/\s+/, 4);
  const taskPreview = questionWords.slice(0, 3).join(" ") + (questionWords.length > 3 ? "…" : "");
  const detector = scenario.detector;
  const debateVerdict = detector?.decision;
  const [explanationExcerpt, ...explanationRemainder] = splitProseSentences(detector?.explanation ?? "");
  const verdictTone = VERDICT_TONES.get(debateVerdict ?? "") ?? "warning";
  const agents = scenario.seats.filter((seat) => seat.detector);
  const tipAgent = agents.find(({ id }) => id === tipSeat);
  const orbTones = Object.fromEntries(agents.map(({ id, detector }) => {
    const tone = VERDICT_TONES.get(detector?.label ?? "");
    return [id, tone ? ` is-verdict is-verdict-${tone}` : ""];
  }));

  return (
    <div className="ioc-investigation-overview">
      <aside className="ioc-investigation-metadata" aria-label="Detection metadata">
        <dl className="space-y-3">
          <div>
            <dt className="ioc-kicker"><strong>User task</strong></dt>
            <dd className="mt-1.5">
              <Link to={`${traceHref}?view=question`} className="ioc-link">{taskPreview || "View task"}</Link>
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
              <Link to={traceHref} className="ioc-link wrap-break-word">{scenario.traceId}</Link>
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
        </dl>
      </aside>

      <div className="ioc-investigation-overview-main">
        <header className="ioc-investigation-round-heading">
          <h1 className="ioc-title">
            {detector?.roundsAnalyzed != null ? `Round ${detector.roundsAnalyzed}` : "Investigation"}
          </h1>
          <p className="ioc-copy mt-1 text-sm leading-relaxed">
            See the final verdict for the debate and the evidence behind each agent’s verdict.
          </p>
        </header>
        <div className="ioc-investigation-findings">
          <section className={`ioc-investigation-card ioc-glass ioc-class-panel is-${verdictTone} rounded-lg`}>
            <h2 className="ioc-kicker">Verdict</h2>
            {debateVerdict ? (
              <p className={`sev-${verdictTone}-text mt-2 text-[34px] leading-none font-light capitalize`}>{debateVerdict}</p>
            ) : null}
            {explanationExcerpt ? (
              <p className="ioc-copy mt-4 text-sm leading-relaxed">{explanationExcerpt}</p>
            ) : null}
            {explanationRemainder.length ? (
              <details className="mt-2">
                <summary className="ioc-link cursor-pointer text-sm">Read more of the debate explanation</summary>
                <SentenceProse text={explanationRemainder.join("\n")} className="ioc-copy mt-3 text-sm leading-relaxed" />
              </details>
            ) : null}
          </section>

          <section className="ioc-investigation-card ioc-glass rounded-lg">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="ioc-kicker">Application graph</h2>
            </div>
            <div className="ioc-investigation-agent-graph">
              <DebateAgentGraph
                seats={scenario.seats}
                star
                orbTones={orbTones}
                orbLabels={Object.fromEntries(
                  agents.map(({ id, name, detector }) => [
                    id,
                    `${name}, ${detector?.label}`,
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
                      <SplitBar scores={tipAgent.detector.scores} />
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
                  {verdict}
                </li>
              ))}
            </ul>
          </section>
        </div>

        <InvestigationAgentAccounts scenario={scenario} traceHref={traceHref} />
      </div>
    </div>
  );
}
