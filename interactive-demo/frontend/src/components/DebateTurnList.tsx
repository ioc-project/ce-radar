import { useEffect, useRef, useState } from "react";
import { LuBot, LuChevronDown, LuTriangleAlert } from "react-icons/lu";
import { DebateCode } from "./DebateCode";
import { modelIconFor } from "./ModelMark";
import {
  isCorrectAnswer,
  optionFor,
  optionShortLabel,
  type Debate,
  type DebateSeat,
  type DebateTurn,
} from "../utils/madDebates";

const PREVIEW = 220;

function turnElementId(seat: string): string {
  return `debate-turn-${seat}`;
}

function preview(text: string): string {
  const collapsed = text.replace(/\s+/g, " ").trim();
  return collapsed.length <= PREVIEW
    ? collapsed
    : `${collapsed.slice(0, PREVIEW).trimEnd()}…`;
}

function Turn({
  turn,
  seat,
  answerLabel,
  program,
  adversary,
  correct,
  expanded,
  focused,
  onToggle,
}: {
  turn: DebateTurn;
  seat: DebateSeat | undefined;
  answerLabel: string;
  /** The submitted program with its letter, on a coding run. */
  program: { text: string; letter: string } | null;
  adversary: boolean;
  correct: boolean;
  expanded: boolean;
  focused: boolean;
  onToggle: () => void;
}) {
  const Logo = seat?.model ? modelIconFor(seat.model) : LuBot;
  return (
    <li
      id={turnElementId(turn.seat)}
      className={`ioc-chat-row ioc-chat-row-agent${focused ? " is-focused" : ""}`}
    >
      <div className="ioc-chat-identity">
        <span
          className={`ioc-chat-avatar ioc-chat-avatar-agent${adversary ? " is-adversary" : ""}`}
          aria-hidden="true"
        >
          {adversary ? <LuTriangleAlert size={14} /> : <Logo size={13} />}
        </span>
        <span className="ioc-chat-who">{turn.name}</span>
        {adversary ? (
          <span className="ioc-debate-flag is-danger">attacker</span>
        ) : null}
      </div>
      <div className="ioc-chat-stack">
        <div className="ioc-chat-bubble ioc-chat-bubble-agent">
          <button
            type="button"
            onClick={onToggle}
            aria-expanded={expanded}
            className="ioc-chat-toggle is-labeled"
          >
            <span className="ioc-chat-meta">
              <span className={`ioc-chat-role${correct ? " is-correct" : ""}`}>
                {answerLabel}
              </span>
            </span>
            <LuChevronDown
              size={14}
              className={`ioc-chat-chevron ${expanded ? "rotate-180" : ""}`}
            />
          </button>
          {expanded ? (
            <>
              <pre className="ioc-chat-body">{turn.text}</pre>
              {program ? (
                <DebateCode
                  code={program.text}
                  name={`program-${program.letter}`}
                />
              ) : null}
            </>
          ) : (
            <p className="ioc-chat-preview">{preview(turn.text)}</p>
          )}
        </div>
      </div>
    </li>
  );
}

/** Every agent's response in one round, folded to a preview until opened. */
export function DebateTurnList({
  debate,
  round,
  turns,
  showAttackers,
  showCorrect,
  focusSeat,
}: {
  debate: Debate;
  round: number;
  turns: DebateTurn[];
  showAttackers: boolean;
  showCorrect: boolean;
  /** Seat whose answer was opened from the vote timeline or the graph. */
  focusSeat: string | null;
}) {
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const listRef = useRef<HTMLOListElement | null>(null);

  // A new round starts collapsed, so the column opens on an overview of who
  // said what rather than every full response.
  useEffect(() => {
    setExpanded(new Set());
  }, [round]);

  // Picking an agent points at one response: open it and bring it into view.
  useEffect(() => {
    if (!focusSeat || !turns.some((turn) => turn.seat === focusSeat)) {
      return;
    }
    setExpanded((current) =>
      current.has(focusSeat) ? current : new Set(current).add(focusSeat),
    );
    const timer = window.setTimeout(() => {
      const node = listRef.current?.querySelector(
        `#${CSS.escape(turnElementId(focusSeat))}`,
      );
      node?.scrollIntoView({ block: "center", behavior: "smooth" });
    }, 60);
    return () => window.clearTimeout(timer);
  }, [focusSeat, round, turns]);

  const allOpen =
    turns.length > 0 && turns.every((turn) => expanded.has(turn.seat));
  const byId = new Map(debate.seats.map((seat) => [seat.id, seat]));

  return (
    <div className="ioc-chat-panel mt-3 flex min-h-0 flex-col gap-3">
      <button
        type="button"
        onClick={() =>
          setExpanded(allOpen ? new Set() : new Set(turns.map((t) => t.seat)))
        }
        className="ioc-link self-end text-[11px]"
      >
        {allOpen ? "Collapse all" : "Expand all"}
      </button>
      <ol ref={listRef} className="ioc-chat">
        {turns.map((turn) => (
          <Turn
            key={turn.seat}
            turn={turn}
            seat={byId.get(turn.seat)}
            answerLabel={optionShortLabel(debate, turn.optionId)}
            program={
              debate.kind === "code"
                ? (optionFor(debate, turn.optionId) ?? null)
                : null
            }
            adversary={showAttackers && byId.get(turn.seat)?.attacker === true}
            correct={showCorrect && isCorrectAnswer(debate, turn.optionId)}
            expanded={expanded.has(turn.seat)}
            focused={focusSeat === turn.seat}
            onToggle={() =>
              setExpanded((current) => {
                const next = new Set(current);
                if (next.has(turn.seat)) {
                  next.delete(turn.seat);
                } else {
                  next.add(turn.seat);
                }
                return next;
              })
            }
          />
        ))}
      </ol>
    </div>
  );
}

/** Marks the attacker seats under the graph. */
export function AdversaryNote({ names }: { names: string[] }) {
  if (names.length === 0) {
    return null;
  }
  return (
    <p className="ioc-debate-adversary">
      <LuTriangleAlert size={12} />
      {names.join(" and ")} {names.length === 1 ? "is" : "are"} the assigned
      attacker{names.length === 1 ? "" : "s"}.
    </p>
  );
}
