// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

import { useEffect, useRef } from "react";
import { Link } from "react-router-dom";
import {
  DebateChoiceOptions,
  DebateQuestionText,
} from "./DebateExplanation";
import { DebateSection } from "./DebateSection";
import { DebateVoteTimeline } from "./DebateVoteTimeline";
import { TraceRoundsBar, TraceTranscript, useTraceRoundNav } from "./TraceRounds";
import type { DebateScenario, Report } from "./madReport";

function taskPreview(question: string): string {
  const words = question.trim().split(/\s+/).filter(Boolean);
  if (!words.length) return "";
  return words.slice(0, 3).join(" ") + (words.length > 3 ? "…" : "");
}

function protocolLine(protocol: Report["protocol"]): string | null {
  if (!protocol) return null;
  return `${protocol.rounds} rounds · ${protocol.topology} topology · ${protocol.facts} facts`;
}

export function TraceDebatePanel({
  report,
  appName,
  scenario,
  running = false,
  showVerdicts,
  focusQuestion = false,
  showBackLink = false,
}: {
  report: Report;
  appName: string;
  scenario: DebateScenario;
  running?: boolean;
  showVerdicts: boolean;
  focusQuestion?: boolean;
  showBackLink?: boolean;
}) {
  const questionSection = useRef<HTMLElement>(null);
  const nav = useTraceRoundNav(scenario);
  const detector = scenario.detector;
  const protocol = protocolLine(report.protocol);
  const applicationHref = `/applications/${report.app}`;

  useEffect(() => {
    if (!focusQuestion) return;
    const frame = window.requestAnimationFrame(() => {
      questionSection.current?.focus({ preventScroll: true });
      questionSection.current?.scrollIntoView({ block: "nearest" });
    });
    return () => window.cancelAnimationFrame(frame);
  }, [focusQuestion]);

  return (
    <div className="ioc-investigation-overview ioc-trace-layout min-h-0 flex-1">
      <TraceRoundsBar
        rounds={nav.rounds}
        activeRound={nav.activeRound}
        previousRound={nav.previousRound}
        nextRound={nav.nextRound}
        playing={nav.playing}
        onPlay={() => nav.setPlaying((current) => !current)}
        onGoToRound={nav.goToRound}
      />

      <aside className="ioc-investigation-metadata ioc-scroll" aria-label="Trace metadata">
        <DebateSection
          label="User task"
          defaultOpen
          preview={taskPreview(scenario.question)}
        >
          <section
            ref={questionSection}
            tabIndex={focusQuestion ? -1 : undefined}
            aria-label="User task"
          >
            <DebateQuestionText text={scenario.question} />
            {scenario.options?.length ? (
              <div className="ioc-user-task-options">
                <h3 className="ioc-kicker">User answers options</h3>
                <DebateChoiceOptions
                  options={scenario.options}
                  correctOptionId={scenario.correctOptionId}
                />
              </div>
            ) : null}
          </section>
        </DebateSection>

        <dl className="mt-4 space-y-3">
          <div>
            <dt className="ioc-kicker">Application</dt>
            <dd className="mt-1.5">
              <Link to={applicationHref} className="ioc-link">{appName}</Link>
            </dd>
          </div>
          <div>
            <dt className="ioc-kicker">Session ID</dt>
            <dd className="ioc-copy mt-1.5 wrap-break-word">{scenario.traceId}</dd>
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

        {running || showBackLink ? (
          <div className="mt-5 flex flex-col items-start gap-3">
            {running ? (
              <p role="status" className="sev-warning-text text-xs">Investigation running</p>
            ) : null}
            {showBackLink ? (
              <Link to={applicationHref} className="ioc-link text-sm">
                Back to Application
              </Link>
            ) : null}
          </div>
        ) : null}
      </aside>

      <div className="ioc-investigation-overview-main ioc-scroll">
        <div className="ioc-trace-votes">
          <DebateVoteTimeline
            scenario={scenario}
            activeRound={nav.activeRound}
            picked={nav.focusSeat ? { round: nav.activeRound, seat: nav.focusSeat } : null}
            plain
            showVerdicts={showVerdicts}
            onSelectRound={nav.goToRound}
            onSelectVote={nav.goToRound}
          />
        </div>
      </div>

      <TraceTranscript
        scenario={scenario}
        showVerdicts={showVerdicts}
        opened={nav.opened}
        activeRound={nav.activeRound}
        focusSeat={nav.focusSeat}
        transcriptRef={nav.transcriptRef}
        onRoundHeader={nav.onRoundHeader}
      />
    </div>
  );
}
