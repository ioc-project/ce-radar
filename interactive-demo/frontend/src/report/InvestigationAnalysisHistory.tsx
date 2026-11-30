// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

import { DebateScoreChart } from "./DebateScoreChart";
import { DebateSection } from "./DebateSection";
import { EvidenceCountNote, InvestigationAgentAccounts } from "./InvestigationAgentAccounts";
import { TraceRoundsBar, TraceTranscript, useTraceRoundNav } from "./TraceRounds";
import type { DebateScenario } from "./madReport";

export function InvestigationAnalysisHistory({
  scenario,
}: {
  scenario: DebateScenario;
  requestedRound?: string | null;
  requestedSeats?: readonly string[];
  requestedTurn?: string | null;
}) {
  const nav = useTraceRoundNav(scenario);
  const selectedRound = nav.activeRound ?? undefined;
  const evidenceRounds = new Set(
    scenario.seats.flatMap((seat) => (seat.detector?.evidence ?? []).map((item) => item.round)),
  );
  const scored = scenario.rounds.some(({ turns }) =>
    turns.some((turn) => turn.detector?.scores.manipulator != null),
  );

  if (!scored) {
    return (
      <div className="min-w-0 space-y-4">
        <p className="ioc-faint text-sm">No scored rounds recorded.</p>
      </div>
    );
  }

  return (
    <div className="ioc-investigation-overview ioc-history-layout min-h-0 flex-1">
      <TraceRoundsBar
        rounds={nav.rounds}
        activeRound={nav.activeRound}
        previousRound={nav.previousRound}
        nextRound={nav.nextRound}
        playing={nav.playing}
        onPlay={() => nav.setPlaying((current) => !current)}
        onGoToRound={nav.goToRound}
        showOverview
        evidenceRounds={evidenceRounds}
      />

      <section className="ioc-investigation-graph ioc-scroll" aria-label="Score after each round">
        <DebateSection label="Score after each round" defaultOpen>
          <DebateScoreChart
            scenario={scenario}
            selectedRound={selectedRound}
            onSelectRound={(round) => nav.goToRound(round)}
            onSelectPoint={(round, agent) => nav.goToRound(round, agent)}
          />
        </DebateSection>
      </section>

      <div className="ioc-investigation-overview-main ioc-scroll">
        <DebateSection
          label="Evidences"
          defaultOpen
          preview={<EvidenceCountNote scenario={scenario} />}
        >
          <InvestigationAgentAccounts
            scenario={scenario}
            focusSeat={nav.focusSeat}
            focusRound={nav.activeRound}
            roundScoped
          />
        </DebateSection>
      </div>

      <TraceTranscript
        scenario={scenario}
        showVerdicts
        opened={nav.opened}
        activeRound={nav.activeRound}
        focusSeat={nav.focusSeat}
        transcriptRef={nav.transcriptRef}
        onRoundHeader={nav.onRoundHeader}
      />
    </div>
  );
}
