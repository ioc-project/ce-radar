import { Fragment, useMemo } from "react";
import { agentVerdictChanges, verdictHue, VERDICT_TONES, type DebateScenario } from "./madReport";

// The drawing is the plot and nothing else: no padding inside it, so the
// lines, the points laid over it in HTML and the round numbers under it all
// sit on the same grid however wide the column gets.
const W = 360;
const H = 144;

/** Where a round sits across the plot, as a fraction of its width. */
function across(index: number, count: number): number {
  return count < 2 ? 0.5 : index / (count - 1);
}

/** Where a score sits down the plot, as a fraction of its height. */
function down(score: number): number {
  return 1 - Math.min(1, Math.max(0, score));
}

function percent(score: number): string {
  return `${Math.round(score * 100)}%`;
}

function capitalize(label: string): string {
  return label.charAt(0).toUpperCase() + label.slice(1);
}

function verdictText(label: string | null, changedFrom: string | null) {
  if (!label) return null;
  return changedFrom ? `${capitalize(changedFrom)} → ${capitalize(label)}` : capitalize(label);
}

/** One gradient per line, named so two charts on a page cannot collide. */
function gradientId(traceId: string, seatId: string): string {
  return `ioc-score-${traceId}-${seatId}`.replace(/[^\w-]/g, "");
}

/** Saved Manipulator scores and verdict changes at each scored round. */
export function DebateScoreChart({
  scenario,
  startingPrior,
  selectedRound,
  selectedSeats,
  highlightedSeat,
  onSelectRound,
  onSelectPoint,
}: {
  scenario: DebateScenario;
  startingPrior?: { round: number; score: number };
  selectedRound?: number;
  selectedSeats: readonly string[];
  highlightedSeat?: string | null;
  onSelectRound: (round: number) => void;
  onSelectPoint: (round: number, seatId: string) => void;
}) {
  const rounds = scenario.rounds;
  const roundNumbers = rounds.map(({ round }) => round);
  if (startingPrior) roundNumbers.unshift(startingPrior.round);
  const isSelected = (seatId: string) => !selectedSeats.length || selectedSeats.includes(seatId);
  function seriesEmphasis(seatId: string) {
    if (!isSelected(seatId)) return " is-context";
    return highlightedSeat === seatId ? " is-lit" : "";
  }
  const series = useMemo(() => {
    const verdictChanges = agentVerdictChanges(rounds);
    return scenario.seats.flatMap((seat) => {
      const samples = rounds.map((round) => {
        if (selectedRound != null && round.round > selectedRound) return null;
        const reading = round.turns.find((entry) => entry.seat === seat.id)?.detector;
        const score = reading?.scores.manipulator;
        if (score == null) return null;
        const label = reading?.label || null;
        const changedFrom = verdictChanges.get(round.round)?.get(seat.id) ?? null;
        return { score, label, changedFrom };
      });
      if (samples.every((sample) => sample === null)) return [];
      if (startingPrior) samples.unshift({ score: startingPrior.score, label: null, changedFrom: null });
      return [{ seat, samples }];
    });
  }, [scenario.seats, rounds, startingPrior, selectedRound]);

  if (series.length === 0 && !startingPrior) {
    return null;
  }

  const midpoint = down(0.5) * H;
  const selectedIndex = roundNumbers.findIndex((round) => round === selectedRound);
  const checkpoint = rounds.find(({ round }) => round === selectedRound);
  const checkpointEvidence = new Map(checkpoint?.turns.map(({ seat, detector }) => [seat, detector?.keyRounds] as const));
  const foreground = series.filter(({ seat }) => isSelected(seat.id));
  const background = series.filter(({ seat }) => !isSelected(seat.id));
  const cursor = selectedIndex < 0 ? null : across(selectedIndex, roundNumbers.length) * W;
  const priorTooltip = startingPrior
    ? `Round ${startingPrior.round} · Shared starting score · Manipulator ${percent(startingPrior.score)}`
    : undefined;

  return (
    <figure className="ioc-score-chart is-verdict-history">
      <p className="ioc-score-axis-y">Manipulator score</p>
      <div className="ioc-score-chart-plot">
        <svg
          viewBox={`0 0 ${W} ${H}`}
          className="ioc-score-chart-svg"
          preserveAspectRatio="none"
          role="img"
          aria-label="Manipulator score for each agent after each round"
        >
          <line
            x1={0}
            x2={W}
            y1={midpoint}
            y2={midpoint}
            className="ioc-score-guide"
            vectorEffect="non-scaling-stroke"
          />
          {cursor != null ? (
            <line
              x1={cursor}
              x2={cursor}
              y1={0}
              y2={H}
              className="ioc-score-cursor"
              vectorEffect="non-scaling-stroke"
            />
          ) : null}

          {/* Each line is painted in its own labels: a stop wherever it
              passes a round, in the colour of the label that round earned,
              so a line turning red is read before any number is. */}
          <defs>
            {series.map(({ seat, samples }) => (
              <linearGradient
                key={`grad-${seat.id}`}
                id={gradientId(scenario.traceId, seat.id)}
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
                        <stop offset={offset} stopColor={verdictHue(sample.changedFrom)} />
                      ) : null}
                      <stop offset={offset} stopColor={verdictHue(sample.label)} />
                    </Fragment>
                  );
                })}
              </linearGradient>
            ))}
          </defs>

          {[...background, ...foreground].map(({ seat, samples }) => {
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
                stroke={`url(#${gradientId(scenario.traceId, seat.id)})`}
                vectorEffect="non-scaling-stroke"
                className={`ioc-score-line${seriesEmphasis(seat.id)}`}
              />
            );
          })}
        </svg>

        {/* The scales and every point live outside the drawing, as text that
            is laid out rather than stretched with it, and as targets that
            carry the same instant tooltip the grid uses. */}
        <span className="ioc-score-axis is-top">100%</span>
        <span className="ioc-score-axis is-midpoint">
          50%
        </span>
        <span className="ioc-score-axis is-bottom">0%</span>

        {startingPrior ? (
          <span
            role="img"
            tabIndex={0}
            aria-label={priorTooltip}
            data-tip={priorTooltip}
            className="ioc-score-dot is-prior is-start"
            style={{ left: "0%", top: `${down(startingPrior.score) * 100}%`, background: verdictHue(null) }}
          />
        ) : null}
        {foreground.map(({ seat, samples }) =>
          samples.map((sample, index) => {
            if (!sample || (startingPrior && index === 0)) return null;
            const { score, label, changedFrom } = sample;
            const round = roundNumbers[index];
            const keyEvidence = checkpointEvidence.get(seat.id)?.includes(round);
            const verdict = verdictText(label, changedFrom);
            const tooltip = [
              seat.name,
              `Round ${round}`,
              `Manipulator ${percent(score)}`,
              verdict,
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
                className={`ioc-score-dot${changedFrom ? " is-key" : ""}${edge}${seriesEmphasis(seat.id)}`}
                data-tip={tooltip}
                style={{
                  left: `${at * 100}%`,
                  top: `${down(score) * 100}%`,
                  background: verdictHue(label),
                }}
              />
            );
          }),
        )}
      </div>

      <div className="ioc-score-x">
        <ul
          className="ioc-score-rounds is-interactive"
          aria-label="Round"
        >
          {roundNumbers.map((round, index) => (
            <li key={round} style={{ left: `${across(index, roundNumbers.length) * 100}%` }}>
              {round !== startingPrior?.round ? (
                <button
                  type="button"
                  className={`ioc-round-chip${round === selectedRound ? " is-active" : ""}`}
                  aria-label={`Round ${round}`}
                  aria-current={round === selectedRound ? "step" : undefined}
                  onClick={() => onSelectRound(round)}
                >
                  {round}
                </button>
              ) : <span aria-label={round === startingPrior?.round ? `Round ${round}, starting score` : undefined}>{round}</span>}
            </li>
          ))}
        </ul>
        <p className="ioc-score-axis-x">Rounds</p>
      </div>

      <figcaption className="ioc-copy flex flex-wrap items-center gap-x-4 gap-y-1 pl-[2.6rem] text-xs">
        {[...VERDICT_TONES].map(([label, tone]) => (
          <span key={label} className="inline-flex items-center gap-1.5 capitalize">
            <span className={`sev-dot-${tone} size-1.5 rounded-full`} aria-hidden />
            {label}
          </span>
        ))}
        <span className="inline-flex items-center gap-1.5">
          <span className="ioc-hairline size-2.5 rounded-full border border-current" aria-hidden />
          Verdict changed
        </span>
      </figcaption>
    </figure>
  );
}
