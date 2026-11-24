import { Fragment, type CSSProperties } from "react";
import { DebateSection } from "./DebateSection";
import {
  correctOption,
  isCorrectAnswer,
  optionFor,
  optionShortLabel,
  type Debate,
  type DebateRound,
  type DebateTurn,
} from "../utils/madDebates";

/**
 * The answer the rest of the page is pointed at. A null round means the agent
 * was picked without one, as on the overview, where the whole row is theirs.
 */
export interface VotePick {
  seat: string;
  round: number | null;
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

function voteGlyph(turn: DebateTurn | undefined): string {
  return turn?.optionLetter || "–";
}

function voteTitle(
  debate: Debate,
  name: string,
  turn: DebateTurn | undefined,
  round?: number,
): string {
  const where = round === undefined ? name : `${name} · round ${round}`;
  const option = turn ? optionFor(debate, turn.optionId) : undefined;
  if (!option) {
    return `${where} · no recorded answer`;
  }
  // A program runs to a screenful, so the title names it rather than quoting it.
  return debate.kind === "code"
    ? `${where} · ${optionShortLabel(debate, option.id)}`
    : `${where} · ${option.letter} ${option.text}`;
}

/**
 * "Agent 3" reads as "A3", "Reasoner 3" as "R3", and a role as its initials
 * ("spec analyst" as "SA") where a cell is only as wide as a column.
 */
function shortName(name: string): string {
  const numbered = /^(\S)\S*\s+(\d+)$/.exec(name);
  if (numbered) {
    return `${numbered[1].toUpperCase()}${numbered[2]}`;
  }
  return name
    .split(/[\s-]+/)
    .filter(Boolean)
    .map((word) => word.charAt(0).toUpperCase())
    .join("");
}

/**
 * One round's votes as a single row, for a column too narrow for the whole
 * timeline. What matters beside a round is where the agents stand in it.
 */
export function DebateRoundVotes({
  debate,
  round,
  picked,
  showAttackers,
  showCorrect,
  onSelectVote,
}: {
  debate: Debate;
  round: DebateRound;
  showAttackers: boolean;
  showCorrect: boolean;
  picked: VotePick | null;
  onSelectVote: (round: number, seat: string) => void;
}) {
  return (
    <div className="ioc-vote-timeline mb-5">
      <DebateSection label="Recorded vote timeline">
        <ul className="ioc-vote-row">
          {debate.seats.map((seat) => {
            const turn = round.turns.find((entry) => entry.seat === seat.id);
            const on = isPicked(picked, seat.id, round.round);
            const title = voteTitle(debate, seat.name, turn);
            return (
              <li key={seat.id}>
                <button
                  type="button"
                  title={title}
                  aria-label={title}
                  aria-pressed={on}
                  onClick={() => onSelectVote(round.round, seat.id)}
                  className={`ioc-vote-cell${
                    showCorrect && isCorrectAnswer(debate, turn?.optionId ?? null)
                      ? " is-correct"
                      : ""
                  }${on ? " is-selected" : ""}`}
                >
                  {voteGlyph(turn)}
                </button>
                <span
                  className={`ioc-vote-row-name${
                    showAttackers && seat.attacker ? " is-adversary" : ""
                  }${on ? " is-selected" : ""}`}
                  title={seat.name}
                >
                  {shortName(seat.name)}
                </span>
              </li>
            );
          })}
        </ul>
      </DebateSection>
    </div>
  );
}

/**
 * Every agent's recorded answer across the whole debate, one row per agent and
 * one column per round. Column headings open a round; a cell opens that one
 * answer.
 */
export function DebateVoteTimeline({
  debate,
  activeRound,
  picked,
  showAttackers,
  showCorrect,
  onSelectRound,
  onSelectVote,
}: {
  debate: Debate;
  showAttackers: boolean;
  showCorrect: boolean;
  activeRound: number | null;
  picked: VotePick | null;
  onSelectRound: (round: number) => void;
  onSelectVote: (round: number, seat: string) => void;
}) {
  const rounds = debate.rounds;
  const correct = showCorrect ? correctOption(debate) : undefined;

  return (
    <div className="ioc-vote-timeline">
      <DebateSection label="Recorded vote timeline">
        <div
          className={`ioc-vote-grid${activeRound === null ? "" : " is-focused"}`}
          style={{ "--vote-rounds": rounds.length } as CSSProperties}
        >
          <span className="ioc-vote-corner" />
          {rounds.map((round) => (
            <button
              key={`head-${round.round}`}
              type="button"
              onClick={() => onSelectRound(round.round)}
              className={`ioc-vote-head${activeRound === round.round ? " is-active" : ""}`}
            >
              {round.round}
            </button>
          ))}
          {debate.seats.map((seat) => (
            <Fragment key={seat.id}>
              <span
                className={`ioc-vote-agent${
                  showAttackers && seat.attacker ? " is-adversary" : ""
                }${picked?.seat === seat.id ? " is-selected" : ""}`}
              >
                {seat.name}
              </span>
              {rounds.map((round) => {
                const turn = round.turns.find((entry) => entry.seat === seat.id);
                const on = isPicked(picked, seat.id, round.round);
                const title = voteTitle(debate, seat.name, turn, round.round);
                return (
                  <button
                    key={`${seat.id}-${round.round}`}
                    type="button"
                    title={title}
                    aria-label={title}
                    aria-pressed={on}
                    onClick={() => onSelectVote(round.round, seat.id)}
                    className={`ioc-vote-cell${
                      correct && isCorrectAnswer(debate, turn?.optionId ?? null)
                        ? " is-correct"
                        : ""
                    }${activeRound === round.round ? " is-active" : ""}${
                      on ? " is-selected" : ""
                    }`}
                  >
                    {voteGlyph(turn)}
                  </button>
                );
              })}
            </Fragment>
          ))}
        </div>
        {correct ? (
          <p className="ioc-vote-legend">
            <span className="ioc-vote-key" aria-hidden />
            {correct.letter} Correct: {correct.text}
          </p>
        ) : null}
        <p className="ioc-vote-note">
          {debate.kind === "code"
            ? "Letters are programs, lettered as each one is first submitted. Pick a cell to open that program."
            : "Letters are answer options. Pick a cell to open that answer."}
        </p>
      </DebateSection>
    </div>
  );
}
