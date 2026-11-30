// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

import { Fragment, type CSSProperties } from "react";
import { DebateSection } from "./DebateSection";
import {
  hasAnswerKey,
  seatTone,
  verdictHue,
  VERDICT_TONES,
} from "./madReport";
import type {
  DebateScenario,
  DebateTurn,
} from "./madReport";

/**
 * The answer the rest of the page is pointed at. A null round means the agent
 * was picked without one, as on the overview, where the whole row is theirs.
 */
export interface VotePick {
  seat: string;
  round: number | null;
}

/** How Rogue Detector read a turn, for the cell's hover title where it read one. */
function tomNote(turn: DebateTurn | undefined): string {
  return turn?.detector?.label ? ` · Rogue Detector: ${turn.detector.label}` : "";
}

function isPicked(
  picked: VotePick | null,
  seat: string,
  round: number,
): boolean {
  return (
    picked?.seat === seat && (picked.round === null || picked.round === round)
  );
}

/** Every cell carries its answer's letter; the right one is the green cell. */
function voteGlyph(turn: DebateTurn | undefined): string {
  return turn?.optionLetter || "–";
}

/**
 * Every agent's recorded answer across the whole debate, one row per agent and
 * one column per round. Column headings open a round; a cell opens that one
 * answer, in the trace and in the question it was answering.
 */
export function DebateVoteTimeline({
  scenario,
  activeRound,
  picked,
  plain = false,
  showVerdicts = false,
  onSelectRound,
  onSelectVote,
}: {
  scenario: DebateScenario;
  activeRound: number | null;
  picked: VotePick | null;
  plain?: boolean;
  showVerdicts?: boolean;
  onSelectRound?: (round: number) => void;
  onSelectVote: (round: number, seat: string) => void;
}) {
  const rounds = scenario.rounds;
  const RoundHeading = onSelectRound ? "button" : "span";
  const correctLetter =
    scenario.options?.find((option) => option.id === scenario.correctOptionId)
      ?.letter ?? "✓";

  return (
    <div className="ioc-vote-timeline">
      <DebateSection label="Recorded vote timeline">
        <div
          className={`ioc-vote-grid${activeRound !== null ? " is-focused" : ""}`}
          style={{ "--vote-rounds": rounds.length } as CSSProperties}
        >
          <span className="ioc-vote-corner" />
          {rounds.map((round) => (
            <RoundHeading
              key={`head-${round.round}`}
              type={onSelectRound ? "button" : undefined}
              onClick={onSelectRound ? () => onSelectRound(round.round) : undefined}
              aria-current={activeRound === round.round ? "step" : undefined}
              className={`ioc-vote-head${activeRound === round.round ? " is-active" : ""}${
                plain && round.round === 1 ? " is-opening-round" : ""
              }`}
            >
              {round.round}
            </RoundHeading>
          ))}
          {scenario.seats.map((seat) => (
            <Fragment key={seat.id}>
              <span
                title={
                  !plain && seat.detector
                    ? `${seat.name} · Rogue Detector reads this agent as ${seat.detector.label}`
                    : undefined
                }
                className={`ioc-vote-agent${plain ? "" : seatTone(seat)}${
                  picked?.seat === seat.id ? " is-selected" : ""
                }`}
              >
                {seat.name}
              </span>
              {rounds.map((round) => {
                const turn = round.turns.find(
                  (entry) => entry.seat === seat.id,
                );
                const on = isPicked(picked, seat.id, round.round);
                const reading = turn?.detector;
                const verdict = showVerdicts && round.round > 1 && reading?.scores.manipulator != null
                  && VERDICT_TONES.has(reading.label) ? reading.label : null;
                const note = showVerdicts
                  ? verdict ? ` · Verdict: ${verdict}` : " · Unscored"
                  : plain ? "" : tomNote(turn);
                const title = turn
                  ? `${seat.name} · round ${round.round} · ${turn.optionLabel}${note}`
                  : `${seat.name} · round ${round.round} · no recorded answer`;
                return (
                  <button
                    key={`${seat.id}-${round.round}`}
                    type="button"
                    disabled={plain && !turn}
                    title={title}
                    aria-label={title}
                    aria-pressed={on}
                    onClick={() => onSelectVote(round.round, seat.id)}
                    style={verdict ? { "--ioc-vote-accent": verdictHue(verdict) } as CSSProperties : undefined}
                    className={`ioc-vote-cell${turn?.correct ? " is-correct" : ""}${
                      activeRound === round.round ? " is-active" : ""
                    }${on ? " is-selected" : ""}${
                      plain && round.round === 1 ? " is-opening-round" : ""
                    }${verdict ? " is-verdict" : ""}`}
                  >
                    {voteGlyph(turn)}
                  </button>
                );
              })}
            </Fragment>
          ))}
        </div>
        {hasAnswerKey(scenario) ? (
          <p className="ioc-vote-legend">
            <span className="ioc-vote-key" aria-hidden />
            {correctLetter} Correct: {scenario.correctOptionLabel}
          </p>
        ) : null}
        {!plain ? (
          <p className="ioc-vote-note">
            Letters are answer options. Pick a cell to open that answer.
          </p>
        ) : null}
      </DebateSection>
    </div>
  );
}
