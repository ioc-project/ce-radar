// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

import { useState } from "react";
import { LuArrowRight, LuX } from "react-icons/lu";
import { Link } from "react-router-dom";
import { VeredictBadge } from "../components/VeredictBadge";
import { DebateAgentGraph } from "../components/DebateAgentGraph";
import { DebateSection } from "./DebateSection";
import { percent } from "./DebateReadingEvidence";
import { EvidenceCountNote, InvestigationAgentAccounts } from "./InvestigationAgentAccounts";
import { SentenceProse } from "./SentenceProse";
import { describeModel } from "../utils/modelBadge";
import {
  VERDICT_TONES,
  asHypothesisProse,
  hypothesisName,
  type Report,
} from "./madReport";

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
  const [evidencesOpen, setEvidencesOpen] = useState(false);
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
            <p className="ioc-copy mt-2 text-[12px] font-light">No agents labelled suspicious or malicious.</p>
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
          open={evidencesOpen}
          onOpenChange={setEvidencesOpen}
          preview={<EvidenceCountNote scenario={scenario} />}
        >
          <InvestigationAgentAccounts scenario={scenario} />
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
              seats={scenario.seats}
              orbTones={orbTones}
              orbLabels={Object.fromEntries(
                agents.map(({ id, name, detector: reading }) => [
                  id,
                  `${name}, ${hypothesisName(reading?.label)}`,
                ]),
              )}
              orbHints={Object.fromEntries(
                scenario.seats.map((seat) => {
                  const model = seat.model ? describeModel(seat.model).name : null;
                  const verdict = hypothesisName(seat.detector?.label);
                  const hint = [model, verdict !== "unscored" ? verdict : null]
                    .filter(Boolean)
                    .join(" · ");
                  return [seat.id, hint];
                }),
              )}
              activeSeat={tipSeat}
              seatTip={tipAgent?.detector ? (
                <aside className="ioc-answer-panel space-y-3" aria-label={`${tipAgent.name} details`}>
                  <div className="flex items-center gap-2">
                    <span className="ioc-fg text-sm">{tipAgent.name}</span>
                    <VeredictBadge size="sm" verdict={tipAgent.detector.label} />
                    {tipAgent.detector.score != null ? (
                      <span className="ioc-confidence-tag">{percent(tipAgent.detector.score)}</span>
                    ) : (
                      <span className="ioc-faint text-xs">Unscored</span>
                    )}
                    <button type="button" aria-label="Close agent details" className="ioc-icon-btn ml-auto" onClick={() => setTipSeat(null)}>
                      <LuX size={14} aria-hidden />
                    </button>
                  </div>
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
