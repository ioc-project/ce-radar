import { Fragment, useMemo, useState } from "react";
import {
  agentVerdictChanges,
  hypothesisName,
  labelHue,
  type DebateRound,
  type DebateScenario,
} from "./madReport";

const W = 360;
const H = 144;
const THRESHOLD = 0.5;
const METRICS = ["honest", "infected", "manipulator"] as const;

type ScoreMetric = (typeof METRICS)[number];

function across(index: number, count: number): number {
  return count < 2 ? 0.5 : index / (count - 1);
}

function down(score: number): number {
  return 1 - Math.min(1, Math.max(0, score));
}

function percent(score: number): string {
  return `${Math.round(score * 100)}%`;
}

function capitalize(label: string): string {
  return label.charAt(0).toUpperCase() + label.slice(1);
}

function scoreOf(
  scores: Record<string, number> | undefined,
  key: ScoreMetric,
): number | undefined {
  if (!scores) return undefined;
  if (key === "infected") {
    const value = scores.infected ?? scores.influenced;
    return value;
  }
  return scores[key];
}

function changeOf(
  change: Record<string, number> | null | undefined,
  key: ScoreMetric,
): number | undefined {
  if (!change) return undefined;
  if (key === "infected") return change.infected ?? change.influenced;
  return change[key];
}

function tomHue(label: string | null | undefined): string {
  return labelHue(hypothesisName(label));
}

function gradientId(traceId: string, seatId: string, metric: ScoreMetric): string {
  return `ioc-score-${metric}-${traceId}-${seatId}`.replace(/[^\w-]/g, "");
}

function sharedPrior(
  rounds: readonly DebateRound[],
  agentCount: number,
  key: ScoreMetric,
): { round: number; score: number } | undefined {
  const firstScoredIndex = rounds.findIndex(({ turns }) =>
    turns.some((turn) => scoreOf(turn.detector?.scores, key) != null),
  );
  const previous = rounds[firstScoredIndex - 1];
  const firstScored = rounds[firstScoredIndex];
  if (!previous || !firstScored || firstScored.turns.length !== agentCount) return;
  const priors = firstScored.turns.map(({ detector }) => {
    const score = scoreOf(detector?.scores, key);
    const change = changeOf(detector?.change, key);
    return score == null || change == null ? NaN : score - change;
  });
  const score = priors[0];
  if (score >= 0 && score <= 1 && priors.every((prior) => Math.abs(prior - score) < 1e-9)) {
    return { round: previous.round, score };
  }
}

export function DebateScoreChart({
  scenario,
  selectedRound,
  onSelectRound,
  onSelectPoint,
}: {
  scenario: DebateScenario;
  selectedRound?: number;
  onSelectRound: (round: number) => void;
  onSelectPoint: (round: number, seatId: string) => void;
}) {
  const [metric, setMetric] = useState<ScoreMetric>("manipulator");
  const [litSeat, setLitSeat] = useState<string | null>(null);
  const rounds = scenario.rounds;
  const startingPrior = useMemo(
    () => sharedPrior(rounds, scenario.seats.length, metric),
    [rounds, scenario.seats.length, metric],
  );
  const roundNumbers = rounds.map(({ round }) => round);

  const series = useMemo(() => {
    const verdictChanges = agentVerdictChanges(rounds);
    return scenario.seats.flatMap((seat) => {
      const samples = rounds.map((round) => {
        const reading = round.turns.find((entry) => entry.seat === seat.id)?.detector;
        const score = scoreOf(reading?.scores, metric);
        if (score == null) {
          if (startingPrior && round.round === startingPrior.round) {
            return { score: startingPrior.score, label: null, changedFrom: null };
          }
          return null;
        }
        const label = reading?.label || null;
        const changedFrom = verdictChanges.get(round.round)?.get(seat.id) ?? null;
        return { score, label, changedFrom };
      });
      if (samples.every((sample) => sample === null)) return [];
      return [{ seat, samples }];
    });
  }, [scenario.seats, rounds, startingPrior, metric]);

  if (series.length === 0 && !startingPrior) {
    return null;
  }

  const thresholdY = down(THRESHOLD) * H;
  const checkpoint = rounds.find(({ round }) => round === selectedRound)
    ?? rounds[rounds.length - 1];
  const checkpointEvidence = new Map<string, number[]>(
    (checkpoint?.turns ?? []).map((turn) => [turn.seat, turn.detector?.keyRounds ?? []]),
  );
  const isManipulator = metric === "manipulator";

  function emphasis(seatId: string) {
    if (!litSeat) return "";
    return litSeat === seatId ? " is-lit" : " is-dim";
  }

  return (
    <figure className={`ioc-score-chart is-${metric}`}>
      <div className="ioc-score-metrics" role="tablist" aria-label="Score">
        {METRICS.map((id) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={metric === id}
            onClick={() => setMetric(id)}
            className={`ioc-round-chip is-wide${metric === id ? " is-active" : ""}`}
          >
            <span
              className="ioc-score-metric-mark"
              style={{ background: labelHue(id) }}
              aria-hidden
            />
            {capitalize(id)}
          </button>
        ))}
      </div>

      <p className="ioc-score-axis-y">{capitalize(metric)} score</p>
      <div className="ioc-score-chart-plot">
        <svg
          viewBox={`0 0 ${W} ${H}`}
          className="ioc-score-chart-svg"
          preserveAspectRatio="none"
          role="img"
          aria-label={`${capitalize(metric)} score for each agent after each round`}
        >
          {isManipulator ? (
            <>
              <rect x={0} y={0} width={W} height={thresholdY} className="ioc-score-band is-flagged" />
              <rect
                x={0}
                y={thresholdY}
                width={W}
                height={H - thresholdY}
                className="ioc-score-band is-clear"
              />
              <line
                x1={0}
                x2={W}
                y1={thresholdY}
                y2={thresholdY}
                className="ioc-score-flag"
                vectorEffect="non-scaling-stroke"
              />
            </>
          ) : null}

          <defs>
            {series.map(({ seat, samples }) => (
              <linearGradient
                key={`grad-${seat.id}`}
                id={gradientId(scenario.traceId, seat.id, metric)}
                gradientUnits="userSpaceOnUse"
                x1={0}
                x2={W}
                y1={0}
                y2={0}
              >
                {samples.map((sample, index) => {
                  if (!sample) return null;
                  const offset = `${across(index, samples.length) * 100}%`;
                  return (
                    <Fragment key={index}>
                      {sample.changedFrom ? (
                        <stop offset={offset} stopColor={tomHue(sample.changedFrom)} />
                      ) : null}
                      <stop offset={offset} stopColor={tomHue(sample.label)} />
                    </Fragment>
                  );
                })}
              </linearGradient>
            ))}
          </defs>

          {series.map(({ seat, samples }) => {
            const path = samples
              .map((sample, index) => {
                if (!sample) return "";
                const command = index === 0 || samples[index - 1] === null ? "M" : "L";
                const x = (across(index, samples.length) * W).toFixed(1);
                const y = (down(sample.score) * H).toFixed(1);
                return `${command}${x},${y}`;
              })
              .join(" ");
            return (
              <path
                key={seat.id}
                d={path}
                fill="none"
                stroke={`url(#${gradientId(scenario.traceId, seat.id, metric)})`}
                vectorEffect="non-scaling-stroke"
                className={`ioc-score-line${emphasis(seat.id)}`}
              />
            );
          })}
        </svg>

        <span className="ioc-score-axis is-top">100%</span>
        <span className="ioc-score-axis is-bottom">0%</span>

        {startingPrior ? (
          <span
            role="img"
            aria-label={`Round ${startingPrior.round} · Shared starting score · ${capitalize(metric)} ${percent(startingPrior.score)}`}
            className="ioc-score-dot is-prior is-start"
            style={{
              left: "0%",
              top: `${down(startingPrior.score) * 100}%`,
              background: "var(--ioc-text)",
            }}
          />
        ) : null}
        {series.map(({ seat, samples }) =>
          samples.map((sample, index) => {
            if (!sample) return null;
            if (startingPrior && roundNumbers[index] === startingPrior.round && sample.label == null) {
              return null;
            }
            const { score, label, changedFrom } = sample;
            const round = roundNumbers[index];
            const keyEvidence = checkpointEvidence.get(seat.id)?.includes(round);
            const tooltip = [
              seat.name,
              `Round ${round}`,
              `${capitalize(metric)} ${percent(score)}`,
              label ? capitalize(hypothesisName(label)) : null,
              keyEvidence ? "Key evidence" : null,
            ].filter(Boolean).join(" · ");
            const at = across(index, samples.length);
            const edge = at < 0.3 ? " is-start" : at > 0.7 ? " is-end" : "";
            return (
              <button
                key={`${seat.id}-${index}`}
                type="button"
                aria-label={tooltip}
                onClick={() => onSelectPoint(round, seat.id)}
                className={`ioc-score-dot${changedFrom || keyEvidence ? " is-key" : ""}${edge}${emphasis(seat.id)}`}
                data-tip={tooltip}
                style={{
                  left: `${at * 100}%`,
                  top: `${down(score) * 100}%`,
                  background: tomHue(label),
                }}
              />
            );
          }),
        )}
      </div>

      <div className="ioc-score-x">
        <ul className="ioc-score-rounds is-plain is-interactive" aria-label="Round">
          {roundNumbers.map((round, index) => (
            <li key={`${round}-${index}`} style={{ left: `${across(index, roundNumbers.length) * 100}%` }}>
              <button
                type="button"
                className={`ioc-score-xround${round === selectedRound ? " is-active" : ""}`}
                aria-label={`Round ${round}`}
                aria-current={round === selectedRound ? "step" : undefined}
                onClick={() => onSelectRound(round)}
              >
                {round}
              </button>
            </li>
          ))}
        </ul>
        <p className="ioc-score-axis-x">Rounds</p>
      </div>

      <ul className="ioc-score-key">
        {series.map(({ seat, samples }) => {
          const selectedIndex = selectedRound == null
            ? -1
            : roundNumbers.lastIndexOf(selectedRound);
          const shown = (selectedIndex >= 0 ? samples[selectedIndex] : null)
            ?? [...samples].reverse().find(Boolean)
            ?? null;
          if (!shown) return null;
          return (
            <li key={seat.id}>
              <button
                type="button"
                onMouseEnter={() => setLitSeat(seat.id)}
                onMouseLeave={() => setLitSeat(null)}
                onFocus={() => setLitSeat(seat.id)}
                onBlur={() => setLitSeat(null)}
                onClick={() => onSelectPoint(
                  selectedRound ?? roundNumbers[roundNumbers.length - 1] ?? 1,
                  seat.id,
                )}
              >
                <span
                  className="ioc-score-key-mark"
                  style={{ background: tomHue(shown.label) }}
                  aria-hidden
                />
                {seat.name}
                <span className="ioc-score-key-value">{percent(shown.score)}</span>
              </button>
            </li>
          );
        })}
      </ul>
    </figure>
  );
}
