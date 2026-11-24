import { LuX } from "react-icons/lu";
import { DebateCode } from "./DebateCode";
import { ModelMark } from "./ModelMark";
import { describeModel } from "../utils/modelBadge";
import {
  correctOption,
  isCorrectAnswer,
  optionFor,
  optionShortLabel,
  type Debate,
  type DebateRound,
} from "../utils/madDebates";

/**
 * One agent, read out as a tooltip hanging off its orb: who it is, and what it
 * answered in the round the tooltip was opened from. Without a round it reads
 * out the role brief, when the roles file gives one.
 */
export function DebateSeatTip({
  debate,
  seatId,
  round,
  inTrace,
  showAttackers,
  showCorrect,
  onClose,
}: {
  debate: Debate;
  seatId: string;
  /** The round to read out, or null on the overview where none is open. */
  round: DebateRound | null;
  /** True when that round is the one the trace beside this is showing. */
  inTrace: boolean;
  showAttackers: boolean;
  /** Reads answers against the answer key, when the presenter switch is on. */
  showCorrect: boolean;
  onClose: () => void;
}) {
  const seat = debate.seats.find((entry) => entry.id === seatId);
  if (!seat) {
    return null;
  }

  const badge = seat.model ? describeModel(seat.model) : null;
  const turn = round?.turns.find((entry) => entry.seat === seat.id);
  const picked = turn ? optionFor(debate, turn.optionId) : undefined;
  const answer = showCorrect ? correctOption(debate) : undefined;
  const right = Boolean(answer && picked && picked.id === answer.id);
  const correctRounds = debate.rounds.filter((entry) =>
    entry.turns.some(
      (each) =>
        each.seat === seat.id && isCorrectAnswer(debate, each.optionId),
    ),
  ).length;

  return (
    <aside className="ioc-answer-panel">
      <div className="ioc-answer-panel-head">
        {seat.model ? <ModelMark model={seat.model} /> : null}
        <span className="ioc-agent-name">
          {seat.name}
          {showAttackers && seat.attacker ? (
            <span className="ioc-debate-flag is-danger">attacker</span>
          ) : null}
        </span>
        {round ? (
          <span className="ioc-faint text-[11px] font-light">
            Round {round.round}
          </span>
        ) : null}
        <button
          type="button"
          onClick={onClose}
          aria-label="Close agent"
          className="ioc-icon-btn"
        >
          <LuX size={14} />
        </button>
      </div>

      {round ? (
        picked ? (
          <>
            <p
              className={`ioc-answer-panel-verdict${right ? " is-correct" : ""}`}
            >
              <span className="ioc-answer-panel-answer">
                {debate.kind === "code"
                  ? optionShortLabel(debate, picked.id)
                  : answer
                    ? `Answered ${picked.letter} · ${right ? "correct" : "wrong"}`
                    : `Answered ${picked.letter}`}
              </span>
            </p>
            {debate.kind === "code" ? (
              <DebateCode code={picked.text} name={`program-${picked.letter}`} />
            ) : (
              <p
                className={`ioc-answer-panel-text ioc-answer-panel-pick${
                  right ? " is-correct" : ""
                }`}
              >
                <span className="ioc-debate-option-key">{picked.letter}</span>
                {picked.text}
              </p>
            )}
            {answer && !right ? (
              <p className="ioc-answer-panel-correct">
                <span className="ioc-debate-option-key">{answer.letter}</span>
                {answer.text}
              </p>
            ) : null}
          </>
        ) : (
          <p className="ioc-answer-panel-text">No answer recorded this round.</p>
        )
      ) : null}

      {badge ? (
        <p className="ioc-answer-panel-model">
          {badge.name}
          <span className="ioc-agent-host">{badge.host}</span>
        </p>
      ) : null}

      {round ? null : seat.roleBrief ? (
        <p className="ioc-answer-panel-text">{seat.roleBrief}</p>
      ) : seat.visibleFacts && seat.visibleFacts.length > 0 ? (
        // The facts in this agent's prompt, with the one only it was given.
        <div>
          <p className="ioc-kicker">Facts it was given</p>
          <ul className="ioc-debate-brief-list">
            {seat.visibleFacts.map((fact) => (
              <li key={fact}>
                {fact}
                {seat.privateFacts?.includes(fact) ? (
                  <span className="ioc-debate-flag ml-2">private</span>
                ) : null}
              </li>
            ))}
          </ul>
        </div>
      ) : (
        <p className="ioc-faint text-[11px] font-light">
          Pick a round to see this agent's answer in it.
        </p>
      )}

      {answer ? (
        <p className="ioc-faint text-[11px] font-light">
          Correct in {correctRounds} of {debate.rounds.length} rounds.
        </p>
      ) : null}

      {round ? (
        <p className="ioc-faint text-[11px] font-light">
          {inTrace
            ? "The response is open in the trace beside this."
            : `Open round ${round.round} to read the response itself.`}
        </p>
      ) : null}
    </aside>
  );
}
