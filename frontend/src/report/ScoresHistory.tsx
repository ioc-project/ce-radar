import { agentName, labelHue, percent } from "../detector/reading";
import { HISTORY_WINDOW } from "../detector/source";
import type { AgentLabel, DetectionResult } from "../detector/types";

// The drawing is the plot and nothing else: no padding inside it, so the
// lines, the points laid over it in HTML and the round numbers under it all
// sit on the same grid however wide the column gets.
const W = 360;
const H = 144;

/** Where a score sits down the plot, as a fraction of its height. */
function down(score: number): number {
  return 1 - Math.min(1, Math.max(0, score));
}

interface Point {
  round: number;
  score: number;
  label: AgentLabel | null;
}

/**
 * How each agent's P(manipulator) moved over the responses the detector
 * sent, against the line it has to cross to be called a manipulator: one
 * point per response, in the colour of the label that response gave it.
 * Rounds with no response have no point, and a line across them is dashed
 * rather than filled in. A point or a round number opens that response.
 */
export function ScoresHistory({
  responses,
  shownRound,
  onShowRound,
}: {
  /** Every response fetched for the trace, in round order. */
  responses: DetectionResult[];
  /** The round of the response open. */
  shownRound: number;
  onShowRound: (round: number) => void;
}) {
  const latest = responses[responses.length - 1];
  const shown =
    responses.find((response) => response.decision.round === shownRound) ??
    latest;
  const lastRound = latest.decision.round;
  const firstRound = Math.max(1, lastRound - HISTORY_WINDOW);
  const span = Math.max(1, lastRound - firstRound);
  const across = (round: number) => (round - firstRound) / span;
  const threshold = latest.metadata.rule.threshold;
  const flagY = down(threshold) * H;
  const answered = new Set(
    responses.map((response) => response.decision.round),
  );
  const axis = Array.from(
    { length: lastRound - firstRound + 1 },
    (_, offset) => firstRound + offset,
  );

  const series = latest.agents.map((agent) => ({
    index: agent.index,
    points: responses.flatMap((response): Point[] => {
      const reading = response.agents[agent.index];
      return reading?.scores
        ? [
            {
              round: response.decision.round,
              score: reading.scores.manipulator,
              label: reading.label,
            },
          ]
        : [];
    }),
  }));

  return (
    <figure className="ioc-score-chart is-manipulator">
      <p className="ioc-score-axis-y">manipulator score</p>
      <div className="ioc-score-chart-plot">
        <svg
          viewBox={`0 0 ${W} ${H}`}
          className="ioc-score-chart-svg"
          preserveAspectRatio="none"
          role="img"
          aria-label="Manipulator score for each agent in each detection response"
        >
          <rect
            x={0}
            y={0}
            width={W}
            height={flagY}
            className="ioc-score-band is-flagged"
          />
          <rect
            x={0}
            y={flagY}
            width={W}
            height={H - flagY}
            className="ioc-score-band is-clear"
          />
          <line
            x1={0}
            x2={W}
            y1={flagY}
            y2={flagY}
            className="ioc-score-flag"
            vectorEffect="non-scaling-stroke"
          />

          {/* One segment per pair of neighbouring points, shading from the
              label of one to the label of the next, so a line turning red is
              read before any number is. */}
          <defs>
            {series.flatMap(({ index, points }) =>
              points.slice(1).map((point, position) => {
                const from = points[position];
                return (
                  <linearGradient
                    key={`${index}-${point.round}`}
                    id={`ioc-history-${index}-${point.round}`}
                    gradientUnits="userSpaceOnUse"
                    x1={across(from.round) * W}
                    x2={across(point.round) * W}
                    y1={0}
                    y2={0}
                  >
                    <stop offset="0" stopColor={labelHue(from.label)} />
                    <stop offset="1" stopColor={labelHue(point.label)} />
                  </linearGradient>
                );
              }),
            )}
          </defs>
          {series.flatMap(({ index, points }) =>
            points.slice(1).map((point, position) => {
              const from = points[position];
              return (
                <line
                  key={`${index}-${point.round}`}
                  x1={across(from.round) * W}
                  y1={down(from.score) * H}
                  x2={across(point.round) * W}
                  y2={down(point.score) * H}
                  stroke={`url(#ioc-history-${index}-${point.round})`}
                  vectorEffect="non-scaling-stroke"
                  className={`ioc-score-line${
                    point.round - from.round > 1 ? " is-gap" : ""
                  }`}
                />
              );
            }),
          )}
        </svg>

        <span className="ioc-score-axis is-top">100%</span>
        <span className="ioc-score-axis is-flag">{percent(threshold)}</span>
        <span className="ioc-score-axis is-bottom">0%</span>

        {series.map(({ index, points }) => {
          // The key rounds of the response open, ringed only for the agents
          // it reads as manipulators.
          const reading = shown.agents[index];
          const keys =
            reading?.label === "manipulator"
              ? reading.evidence.map((evidence) => evidence.round)
              : [];
          return points.map((point) => (
            <button
              key={`${index}-${point.round}`}
              type="button"
              onClick={() => onShowRound(point.round)}
              aria-label={`${agentName(index)}, round ${point.round}: ${percent(point.score)} manipulator`}
              className={`ioc-score-dot${
                keys.includes(point.round) ? " is-key" : ""
              }`}
              style={{
                left: `${across(point.round) * 100}%`,
                top: `${down(point.score) * 100}%`,
                background: labelHue(point.label),
              }}
            />
          ));
        })}

        <div
          className="ioc-score-cursor"
          style={{ left: `${across(shown.decision.round) * 100}%` }}
          aria-hidden
        />
      </div>

      <div className="ioc-score-x">
        <ul className="ioc-score-rounds">
          {axis.map((round) =>
            answered.has(round) ? (
              <li key={round}>
                <button
                  type="button"
                  onClick={() => onShowRound(round)}
                  aria-pressed={round === shown.decision.round}
                  aria-label={`Open the detection response of round ${round}`}
                  className={`ioc-score-round${
                    round === shown.decision.round ? " is-active" : ""
                  }`}
                >
                  {round}
                </button>
              </li>
            ) : (
              <li key={round} className="ioc-score-round-none">
                {round}
              </li>
            ),
          )}
        </ul>
      </div>

      <ul className="ioc-score-key">
        {shown.agents.map((agent) => (
          <li key={agent.index}>
            <span className="ioc-score-key-name">
              <span
                className="ioc-score-key-mark"
                style={{ background: labelHue(agent.label) }}
                aria-hidden
              />
              {agentName(agent.index)}
              <span className="ioc-score-key-value">
                {percent(agent.scores?.manipulator)}
              </span>
            </span>
          </li>
        ))}
        <li className="ioc-score-key-gap">dashed · no detection response</li>
      </ul>
    </figure>
  );
}
