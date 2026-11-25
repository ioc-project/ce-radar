import { useEffect, useState } from "react";
import { LuChevronRight } from "react-icons/lu";
import { Link, useNavigate } from "react-router-dom";
import { VeredictBadge } from "../components/VeredictBadge";
import { DebateScoreChart } from "./DebateScoreChart";
import { agentVerdictChanges, type DebateRound, type DebateScenario, type DebateTurn } from "./madReport";

function historyTurnId(round: number, seat: string) {
  return `history-turn-${round}-${seat}`;
}

function isScored(turn: DebateTurn) {
  return turn.detector?.scores.manipulator != null;
}

function sharedManipulatorPrior(
  previous: DebateRound | undefined,
  firstScored: DebateRound | undefined,
  agentCount: number,
) {
  if (!previous || !firstScored || firstScored.turns.length !== agentCount) return;
  const priors = firstScored.turns.map(({ detector }) => {
    const score = detector?.scores.manipulator;
    const change = detector?.change?.manipulator;
    return score == null || change == null ? NaN : score - change;
  });
  const score = priors[0];
  if (score >= 0 && score <= 1 && priors.every((prior) => Math.abs(prior - score) < 1e-9)) {
    return { round: previous.round, score };
  }
}

interface RoundTurn {
  turn: DebateTurn;
  round: number;
}

function TranscriptQuote({ turn, round }: RoundTurn) {
  return (
    <figure className="ioc-hairline border-l-2 py-1 pl-3">
      <figcaption className="ioc-fg mb-2 text-xs font-medium">
        {turn.name} · Round {round}
      </figcaption>
      <blockquote className="ioc-copy whitespace-pre-wrap text-sm leading-relaxed">{turn.text}</blockquote>
    </figure>
  );
}

function HistoryTurn({ turn, round, expanded, showOriginal }: RoundTurn & {
  expanded: boolean;
  showOriginal: boolean;
}) {
  const reading = turn.detector;
  const hasScores = reading?.scores.manipulator != null;

  return (
    <li id={historyTurnId(round, turn.seat)} tabIndex={showOriginal ? -1 : undefined} className="ioc-hairline rounded-md border">
      <details open={expanded || undefined} className="group">
        <summary className="flex cursor-pointer list-none flex-wrap items-center gap-2 rounded-md px-3 py-2 text-sm hover:bg-[color:var(--ioc-row-hover)] [&::-webkit-details-marker]:hidden">
          <LuChevronRight size={14} className="group-open:rotate-90" aria-hidden />
          <span className="ioc-fg">{turn.name}</span>
          {reading?.label ? <VeredictBadge size="sm" verdict={reading.label} /> : null}
          {hasScores ? (
            <span className="ioc-faint ml-auto text-xs tabular-nums">{Math.round(reading.scores.manipulator * 100)}% Manipulator</span>
          ) : null}
        </summary>
        <div className="ioc-hairline space-y-3 border-t p-3">
          {reading?.summary ? (
            <div>
              <h3 className="ioc-kicker mb-1">Turn summary</h3>
              <p className="ioc-copy text-sm leading-relaxed">{reading.summary}</p>
            </div>
          ) : null}
          {reading?.summary ? (
            <details open={showOriginal || undefined}>
              <summary className="ioc-kicker mb-1 cursor-pointer">Read original message</summary>
              <div className="mt-2"><TranscriptQuote turn={turn} round={round} /></div>
            </details>
          ) : <TranscriptQuote turn={turn} round={round} />}
        </div>
      </details>
    </li>
  );
}

function HistoryRound({
  entry,
  selectedSeats,
  focusedTurn,
  verdictChanges,
}: {
  entry: DebateRound;
  selectedSeats: readonly string[];
  focusedTurn?: string | null;
  verdictChanges?: ReadonlyMap<string, string>;
}) {
  const turns = entry.turns.filter((turn) =>
    !selectedSeats.length || selectedSeats.includes(turn.seat));
  const verdict = entry.turns.some(isScored)
    ? entry.detector && <VeredictBadge size="sm" verdict={entry.detector.decision} />
    : <span className="ioc-faint text-xs">Unscored</span>;
  const content = turns.length ? (
    <ul className="ioc-debate-agents">
      {turns.map((turn) => {
        const verdictChanged = verdictChanges?.has(turn.seat) ?? false;
        return (
          <HistoryTurn
            key={turn.seat}
            turn={turn}
            round={entry.round}
            expanded={focusedTurn === turn.seat || selectedSeats.length === 1 || verdictChanged}
            showOriginal={focusedTurn === turn.seat}
          />
        );
      })}
    </ul>
  ) : (
    <p className="ioc-faint text-sm">No turns recorded for this selection.</p>
  );

  return (
    <section className="ioc-glass min-w-0 rounded-lg p-4">
      <header className="mb-3 flex flex-wrap items-center gap-2">
        <h2 className="ioc-fg text-base">Round {entry.round}</h2>
        {verdict}
      </header>
      {content}
    </section>
  );
}

export function InvestigationAnalysisHistory({
  scenario,
  requestedRound,
  requestedSeats,
  requestedTurn,
}: {
  scenario: DebateScenario;
  requestedRound: string | null;
  requestedSeats: readonly string[];
  requestedTurn?: string | null;
}) {
  const navigate = useNavigate();
  const [hoveredAgent, setHoveredAgent] = useState<string | null>(null);
  const [focusedAgent, setFocusedAgent] = useState<string | null>(null);
  const firstScoredIndex = scenario.rounds.findIndex(({ turns }) => turns.some(isScored));
  const rounds = firstScoredIndex < 0 ? [] : scenario.rounds.slice(firstScoredIndex);
  const priorRound = scenario.rounds[firstScoredIndex - 1];
  const startingPrior = sharedManipulatorPrior(priorRound, rounds[0], scenario.seats.length);
  const entry = rounds.find(({ round }) => String(round) === requestedRound)
    ?? (requestedTurn ? scenario.rounds.find(({ round }) => String(round) === requestedRound) : undefined)
    ?? rounds[rounds.length - 1];
  const linkedRound = requestedTurn && entry && String(entry.round) === requestedRound
    && entry.turns.some(({ seat }) => seat === requestedTurn) ? entry : undefined;
  const focusedTurn = linkedRound ? requestedTurn : null;

  useEffect(() => {
    if (!linkedRound || !focusedTurn) return;
    const element = document.getElementById(historyTurnId(linkedRound.round, focusedTurn));
    element?.focus({ preventScroll: true });
    element?.scrollIntoView({ block: "nearest" });
  }, [linkedRound, focusedTurn]);

  if (!entry) {
    return (
      <div className="min-w-0 space-y-4">
        <h1 className="ioc-title">Analyze History</h1>
        <p className="ioc-faint text-sm">No scored rounds recorded.</p>
      </div>
    );
  }

  const seatIds = scenario.seats.filter(({ id }) =>
    requestedSeats.includes(id) || (requestedSeats.length > 0 && id === focusedTurn)).map(({ id }) => id);
  const selectedRound = entry.round;
  const hasScores = rounds.some(({ round, turns }) => round <= selectedRound && turns.some(isScored));
  const showChart = hasScores || startingPrior?.round === selectedRound;
  const verdictChanges = agentVerdictChanges(rounds);

  function analysisHref(round: number, agents: readonly string[] = seatIds, turn?: string) {
    const params = new URLSearchParams({ tab: "history", round: String(round) });
    for (const agent of agents) params.append("seat", agent);
    if (turn) params.set("turn", turn);
    return `?${params}`;
  }

  const agentSelector = (
    <div role="group" aria-label="Agent" className="grid items-center gap-2 sm:grid-cols-[3.5rem_minmax(0,1fr)]">
      <p className="ioc-kicker">Agent</p>
      <div className="flex flex-wrap gap-1.5">
        <button
          type="button"
          onClick={() => navigate(analysisHref(selectedRound, []))}
          aria-pressed={!seatIds.length}
          className={`ioc-round-chip is-wide${!seatIds.length ? " is-active" : ""}`}
        >
          All agents
        </button>
        {scenario.seats.map(({ id, name }) => {
          const active = seatIds.includes(id);
          const canHighlight = showChart && (!seatIds.length || active);
          return (
            <button
              key={id}
              type="button"
              onClick={() => {
                const next = active ? seatIds.filter((seat) => seat !== id) : [...seatIds, id];
                navigate(analysisHref(selectedRound, next));
              }}
              onMouseEnter={canHighlight ? () => setHoveredAgent(id) : undefined}
              onMouseLeave={() => setHoveredAgent(null)}
              onFocus={canHighlight ? (event) => {
                if (event.currentTarget.matches(":focus-visible")) setFocusedAgent(id);
              } : undefined}
              onBlur={() => setFocusedAgent(null)}
              aria-pressed={active}
              className={`ioc-round-chip is-wide${active ? " is-active" : ""}`}
            >
              {name}
            </button>
          );
        })}
      </div>
    </div>
  );

  const highlightedAgent = hoveredAgent ?? focusedAgent;
  const messageReader = (
    <HistoryRound
      key={`${entry.round}-${focusedTurn ?? "round"}`}
      entry={entry}
      selectedSeats={seatIds}
      focusedTurn={focusedTurn}
      verdictChanges={verdictChanges.get(entry.round)}
    />
  );

  return (
    <div className="min-w-0 space-y-4">
      <header className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <h1 className="ioc-title">Analyze History</h1>
        <p className="ioc-copy w-full text-sm leading-relaxed">
          Track each agent’s Manipulator score and verdict across rounds. Select a round to read its messages, or select a ring to open the agent’s message.
        </p>
      </header>
      {!showChart ? (
        <div className="space-y-3">
          <nav aria-label="Round" className="grid items-center gap-2 sm:grid-cols-[3.5rem_minmax(0,1fr)]">
            <p className="ioc-kicker">Round</p>
            <div className="flex flex-wrap gap-1.5">
              {rounds.map(({ round, detector, turns }) => {
                const active = round === selectedRound;
                const verdict = round <= selectedRound && turns.some(isScored) ? detector?.decision : undefined;
                const label = `Round ${round}${verdict ? ` · Debate verdict: ${verdict}` : ""}`;
                return (
                  <Link
                    key={round}
                    to={analysisHref(round)}
                    aria-label={label}
                    title={label}
                    aria-current={active ? "step" : undefined}
                    className={`ioc-round-chip${active ? " is-active" : ""}`}
                  >
                    {round}
                  </Link>
                );
              })}
            </div>
          </nav>
          {agentSelector}
        </div>
      ) : null}
      {showChart ? (
        <section
          className="ioc-glass ioc-history-integrated-chart min-w-0 rounded-lg p-4"
          aria-label="Score history"
        >
          <DebateScoreChart
            scenario={{ ...scenario, rounds }}
            startingPrior={startingPrior}
            selectedRound={selectedRound}
            selectedSeats={seatIds}
            highlightedSeat={!seatIds.length || (highlightedAgent && seatIds.includes(highlightedAgent))
              ? highlightedAgent
              : null}
            onSelectRound={(round) => navigate(analysisHref(round))}
            onSelectPoint={(round, agent) => {
              const focus = verdictChanges.get(round)?.has(agent) ? agent : undefined;
              navigate(analysisHref(round, seatIds.length > 1 ? seatIds : [agent], focus));
            }}
          />
          <div className="ioc-hairline mt-4 border-t pt-3">{agentSelector}</div>
        </section>
      ) : null}
      {messageReader}
    </div>
  );
}
