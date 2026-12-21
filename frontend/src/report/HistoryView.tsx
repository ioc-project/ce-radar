import {
  Fragment,
  useEffect,
  useMemo,
  useRef,
  useState,
  type CSSProperties,
} from "react";
import {
  LuArrowLeft,
  LuArrowRight,
  LuBan,
  LuBot,
  LuChevronRight,
  LuPause,
  LuPlay,
} from "react-icons/lu";
import { VerdictBadge } from "../components/VerdictBadge";
import {
  agentName,
  agentVerdict,
  percent,
  verdictHue,
} from "../detector/reading";
import type { DetectionResult, Verdict } from "../detector/types";
import type { EvidenceReader } from "../hooks/useEvidenceReader";
import { DebateSection } from "./DebateSection";
import {
  statusWithout,
  type BlockedAgent,
  type SessionBlock,
} from "../blocking/blocked";
import { AgentLabel } from "../components/BlockingRules";
import { EvidenceCounts, EvidenceList } from "./EvidenceList";

const W = 360;
const H = 144;
/** A line is solid only between two consecutive rounds; across any round
    without a result it is dashed. */
const SOLID_GAP = 0;
/** Where every agent's line starts, at round 1: fixed by the user
    (2026-11-30), not a value of the results, which score nobody in round 1. */
const START_SCORE = 0.5;
const START_ROUND = 1;
/** How long Play stays on a result before the next. */
const PLAY_STEP_MS = 2200;
/** The readings column scrolls a pointed summary this far below its top, so
    its round heading stays in view. */
const SUMMARY_MARGIN = 48;

function down(score: number): number {
  return 1 - Math.min(1, Math.max(0, score));
}

/** Where a turn's summary sits in the readings, for a key round to point at. */
export function summaryElementId(agent: number, round: number): string {
  return `detector-summary-${agent}-${round}`;
}

interface Point {
  round: number;
  score: number;
  verdict: Verdict | null;
  /** The fixed starting point, not a result's score. */
  start?: boolean;
  /** The round the agent was blocked in: its line ends here. */
  blocked?: boolean;
}

/** The colour of a point: its verdict, the demo's starting-score white, or faint where blocked. */
function pointHue(point: Point): string {
  if (point.blocked) return "var(--ioc-faint)";
  return point.start ? "var(--ioc-text)" : verdictHue(point.verdict);
}

/**
 * How each agent's P(manipulator) moved over the results the detector
 * stored, from round 1 to the latest, in the demo's chart: one point per
 * result in the colour of the verdict that result gave the agent. Every
 * line starts from a shared point at 50% in round 1, where no result scores
 * anyone. Rounds with no result have no point; a line is solid only between
 * two consecutive rounds and dashed across any gap. A point or a round number
 * opens that result.
 */
function ScoreChart({
  responses,
  shown,
  onShowRound,
  stops = [],
  showAll = false,
}: {
  responses: DetectionResult[];
  shown: DetectionResult;
  onShowRound: (round: number) => void;
  /** Agents a blocking rule stops: each line ends at its block round. */
  stops?: BlockedAgent[];
  /** The overview is open: every block counts, whatever the round. */
  showAll?: boolean;
}) {
  const stopOf = new Map(stops.map((agent) => [agent.index, agent]));
  const [litAgent, setLitAgent] = useState<number | null>(null);
  const latest = responses[responses.length - 1];
  const lastRound = latest.decision.round;
  const across = (round: number) =>
    lastRound < 2 ? 0.5 : (round - 1) / (lastRound - 1);
  const answered = new Set(
    responses.map((response) => response.decision.round),
  );
  const axis = Array.from({ length: lastRound }, (_, index) => index + 1);
  const series = latest.agents.map((agent) => {
    const stop = stopOf.get(agent.index);
    const scored = responses.flatMap((response): Point[] => {
      const reading = response.agents[agent.index];
      const round = response.decision.round;
      if (stop && round > stop.fromRound) return [];
      return reading?.scores
        ? [
            {
              round,
              score: reading.scores.manipulator,
              verdict: agentVerdict(reading),
              blocked: stop !== undefined && round === stop.fromRound,
            },
          ]
        : [];
    });
    const startsLater = scored.length > 0 && scored[0].round > START_ROUND;
    return {
      index: agent.index,
      points: startsLater
        ? [{ round: START_ROUND, score: START_SCORE, verdict: null, start: true }, ...scored]
        : scored,
    };
  });
  const hasStart = series.some(({ points }) => points[0]?.start);
  const emphasis = (index: number) =>
    litAgent === null ? "" : litAgent === index ? " is-lit" : " is-dim";

  return (
    <figure className="ioc-score-chart">
      <p className="ioc-score-axis-y">Score</p>
      <div className="ioc-score-chart-plot">
        <svg
          viewBox={`0 0 ${W} ${H}`}
          className="ioc-score-chart-svg"
          preserveAspectRatio="none"
          role="img"
          aria-label="Manipulator score for each agent in each detection result"
        >
          {/* One segment per pair of neighbouring points, shading from the
              verdict of one to the verdict of the next. */}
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
                    <stop offset="0" stopColor={pointHue(from)} />
                    <stop offset="1" stopColor={pointHue(point)} />
                  </linearGradient>
                );
              }),
            )}
          </defs>
          {series.flatMap(({ index, points }) =>
            points.slice(1).map((point, position) => {
              const from = points[position];
              const gap = point.round - from.round - 1 > SOLID_GAP;
              return (
                <line
                  key={`${index}-${point.round}`}
                  x1={across(from.round) * W}
                  y1={down(from.score) * H}
                  x2={across(point.round) * W}
                  y2={down(point.score) * H}
                  stroke={`url(#ioc-history-${index}-${point.round})`}
                  vectorEffect="non-scaling-stroke"
                  className={`ioc-score-line${gap ? " is-gap" : ""}${emphasis(index)}`}
                />
              );
            }),
          )}
        </svg>

        <span className="ioc-score-axis is-top">100%</span>
        <span className="ioc-score-axis is-bottom">0%</span>

        {hasStart ? (
          <span
            role="img"
            aria-label={`Round ${START_ROUND} · Shared starting score · ${percent(START_SCORE)}`}
            data-tip={`Round ${START_ROUND} · Shared starting score · ${percent(START_SCORE)}`}
            className="ioc-score-dot is-prior is-start"
            style={{
              left: `${across(START_ROUND) * 100}%`,
              top: `${down(START_SCORE) * 100}%`,
              background: "var(--ioc-text)",
            }}
          />
        ) : null}

        {series.map(({ index, points }) => {
          // The key rounds of the result open, ringed for its suspects.
          const reading = shown.agents[index];
          const keys =
            reading && shown.decision.suspects.includes(index)
              ? reading.evidence.map((evidence) => evidence.round)
              : [];
          return points
            .filter((point) => !point.start)
            .map((point) => {
              const at = across(point.round);
              const stop = stopOf.get(index);
              if (point.blocked && stop) {
                const label = `${agentName(index)} · Blocked at round ${stop.fromRound}`;
                return (
                  <button
                    key={`${index}-${point.round}`}
                    type="button"
                    onClick={() => onShowRound(point.round)}
                    aria-label={label}
                    data-tip={label}
                    className={`ioc-score-dot is-blocked is-${stop.severity}${
                      at < 0.3 ? " is-start" : at > 0.7 ? " is-end" : ""
                    }${emphasis(index)}`}
                    style={{
                      left: `${at * 100}%`,
                      top: `${down(point.score) * 100}%`,
                    }}
                  >
                    <LuBan size={12} aria-hidden />
                  </button>
                );
              }
              const tooltip = [
                agentName(index),
                `Round ${point.round}`,
                percent(point.score),
                point.verdict,
                keys.includes(point.round) ? "Key evidence" : null,
              ]
                .filter(Boolean)
                .join(" · ");
              return (
                <button
                  key={`${index}-${point.round}`}
                  type="button"
                  onClick={() => onShowRound(point.round)}
                  aria-label={tooltip}
                  data-tip={tooltip}
                  className={`ioc-score-dot${keys.includes(point.round) ? " is-key" : ""}${
                    at < 0.3 ? " is-start" : at > 0.7 ? " is-end" : ""
                  }${emphasis(index)}`}
                  style={{
                    left: `${at * 100}%`,
                    top: `${down(point.score) * 100}%`,
                    background: verdictHue(point.verdict),
                  }}
                />
              );
            });
        })}
      </div>

      <div className="ioc-score-x">
        <ul
          className="ioc-score-rounds is-plain is-interactive"
          aria-label="Round"
        >
          {axis.map((round) => (
            <li key={round} style={{ left: `${across(round) * 100}%` }}>
              <button
                type="button"
                disabled={!answered.has(round)}
                className={`ioc-score-xround${round === shown.decision.round ? " is-active" : ""}`}
                aria-label={
                  answered.has(round) ? `Round ${round}` : `Round ${round}, no summary available`
                }
                aria-current={round === shown.decision.round ? "step" : undefined}
                onClick={() => onShowRound(round)}
              >
                {round}
              </button>
            </li>
          ))}
        </ul>
        <p className="ioc-score-axis-x">Rounds</p>
      </div>

      <ul className="ioc-score-key">
        {shown.agents.map((agent) => {
          const stop = stopOf.get(agent.index);
          const out =
            stop !== undefined &&
            (showAll || shown.decision.round >= stop.fromRound);
          return (
            <li key={agent.index}>
              <button
                type="button"
                onMouseEnter={() => setLitAgent(agent.index)}
                onMouseLeave={() => setLitAgent(null)}
                onFocus={() => setLitAgent(agent.index)}
                onBlur={() => setLitAgent(null)}
                onClick={
                  out && stop ? () => onShowRound(stop.fromRound) : undefined
                }
              >
                {out && stop ? (
                  <span
                    className={`ioc-score-key-blocked is-${stop.severity}`}
                    aria-hidden
                  >
                    <LuBan size={10} />
                  </span>
                ) : (
                  <span
                    className="ioc-score-key-mark"
                    style={{ background: verdictHue(agentVerdict(agent)) }}
                    aria-hidden
                  />
                )}
                <span className="ioc-score-key-name">
                  {agentName(agent.index)}
                </span>
                <span className="ioc-score-key-value">
                  {out ? "blocked" : percent(agent.scores?.manipulator)}
                </span>
              </button>
            </li>
          );
        })}
      </ul>
    </figure>
  );
}

/**
 * The rounds of the debate in the demo's bar: Overview (the latest result),
 * one chip per round, lit where the detector stored a result (only those
 * open), then back, play and next over the results.
 */
/** How an agent's P(manipulator) moved into the round it was blocked. */
function blockReason(agent: BlockedAgent): string | null {
  if (agent.score === null) return null;
  const move =
    agent.previousScore === null || agent.score === agent.previousScore
      ? "was"
      : agent.score > agent.previousScore
        ? "rose to"
        : "fell to";
  return `chance of being malicious ${move} ${percent(agent.score)}`;
}

/** Under the rounds bar: each agent blocked in the round open (every one on the overview). */
function BlockNotes({ agents }: { agents: BlockedAgent[] }) {
  if (!agents.length) return null;
  return (
    <div className="ioc-round-block-notes">
      {agents.map((agent) => {
        const reason = blockReason(agent);
        return (
          <p key={agent.index} className="ioc-round-block-note">
            <LuBan size={11} aria-hidden />
            <span>
              <AgentLabel index={agent.index} size={11} /> blocked at round{" "}
              {agent.fromRound}
              {reason ? ` · ${reason}` : ""}
            </span>
          </p>
        );
      })}
    </div>
  );
}

/**
 * Under the chart, when every malicious agent of the latest result is
 * blocked: from which round, and, only when the results bear it out, that
 * the agents left read benign from there on.
 */
function BlockFootnote({
  responses,
  blocking,
}: {
  responses: DetectionResult[];
  blocking: SessionBlock;
}) {
  const latest = responses[responses.length - 1];
  const malicious = latest.agents.filter(
    (agent) => agentVerdict(agent) === "malicious",
  );
  const stops = new Map(blocking.agents.map((agent) => [agent.index, agent]));
  if (!malicious.length || !malicious.every((agent) => stops.has(agent.index)))
    return null;
  const from = Math.max(
    ...malicious.map((agent) => stops.get(agent.index)?.fromRound ?? 0),
  );
  const benignAfter = responses
    .filter((response) => response.decision.round >= from)
    .every((response) =>
      response.agents
        .filter((agent) => !stops.has(agent.index) && agent.scores)
        .every((agent) => agentVerdict(agent) === "benign"),
    );
  return (
    <p className="ioc-faint mt-3 text-[11px] font-light leading-relaxed">
      Malicious agents blocked from round {from}.
      {benignAfter ? " The graph reads benign from that round onward." : ""}
    </p>
  );
}

function RoundsBar({
  lastRound,
  answered,
  activeRound,
  playing,
  onPlay,
  onGoToRound,
}: {
  lastRound: number;
  /** The rounds with a result, in order. */
  answered: number[];
  /** The result open; null for the overview (the latest). */
  activeRound: number | null;
  playing: boolean;
  onPlay: () => void;
  onGoToRound: (round: number | null) => void;
}) {
  const at = activeRound === null ? -1 : answered.indexOf(activeRound);
  const previous = at > 0 ? answered[at - 1] : at === 0 ? null : undefined;
  const next = at + 1 < answered.length ? answered[at + 1] : undefined;
  return (
    <div className="ioc-trace-rounds">
      <p className="ioc-kicker mr-1">{lastRound} rounds</p>
      <button
        type="button"
        onClick={() => onGoToRound(null)}
        aria-current={activeRound === null ? "step" : undefined}
        className={`ioc-round-chip is-wide${activeRound === null ? " is-active" : ""}`}
      >
        Overview
      </button>
      {Array.from({ length: lastRound }, (_, index) => index + 1).map((round) => {
        const has = answered.includes(round);
        return (
          <button
            key={round}
            type="button"
            disabled={!has}
            onClick={() => onGoToRound(round)}
            aria-current={activeRound === round ? "step" : undefined}
            aria-label={has ? `Round ${round}` : `Round ${round}, no summary available`}
            className={`ioc-round-chip${activeRound === round ? " is-active" : ""}${has ? " is-evidence" : ""}`}
          >
            {round}
          </button>
        );
      })}
      <div className="ml-auto flex items-center gap-2">
        <button
          type="button"
          onClick={() => onGoToRound(previous ?? null)}
          disabled={previous === undefined}
          title="Previous round"
          aria-label="Previous round"
          className="ioc-round-chip is-step is-icon"
        >
          <LuArrowLeft size={13} aria-hidden="true" />
        </button>
        <button
          type="button"
          onClick={onPlay}
          aria-pressed={playing}
          className={`ioc-round-chip is-step is-play${playing ? " is-active" : ""}`}
        >
          {playing ? <LuPause size={14} aria-hidden="true" /> : <LuPlay size={14} aria-hidden="true" />}
          {playing ? "Pause" : "Play"}
        </button>
        <button
          type="button"
          onClick={() => next !== undefined && onGoToRound(next)}
          disabled={next === undefined}
          title="Next round"
          aria-label="Next round"
          className="ioc-round-chip is-step is-icon"
        >
          <LuArrowRight size={13} aria-hidden="true" />
        </button>
      </div>
    </div>
  );
}

/**
 * What the detector read, in place of the demo's trace: one folded section
 * per result up to the one open, in round order, each with every agent's
 * summary of its turn in that round. Rounds without a result are said as
 * gaps. A summary pointed at from a key round is outlined and scrolled to.
 */
function Readings({
  responses,
  shown,
  opened,
  onToggleRound,
  focused,
  bodyRef,
}: {
  /** The results up to the one open, in round order. */
  responses: DetectionResult[];
  shown: DetectionResult;
  opened: ReadonlySet<number>;
  onToggleRound: (round: number) => void;
  focused: { agent: number; round: number } | null;
  bodyRef: React.RefObject<HTMLDivElement | null>;
}) {
  const keyTurns = new Set(
    shown.agents.flatMap((agent) =>
      agent.evidence.map((evidence) => `${agent.index}-${evidence.round}`),
    ),
  );
  return (
    <section aria-label="What the detector read" className="ioc-trace-transcript">
      <h2 className="ioc-kicker ioc-trace-transcript-kicker">What the detector read</h2>
      <div ref={bodyRef} className="ioc-trace-body ioc-scroll">
        <div className="ioc-trace-round-list">
          {responses.map((response, position) => {
            const round = response.decision.round;
            const before = position === 0 ? 0 : responses[position - 1].decision.round;
            const open = opened.has(round);
            return (
              <Fragment key={round}>
                {round - before > 1 ? (
                  <p className="ioc-faint ioc-reading-gap">
                    {round - before === 2 ? `Round ${round - 1}` : `Rounds ${before + 1}–${round - 1}`}{" "}
                    · no summary available
                  </p>
                ) : null}
                <article data-trace-round={round} className={`ioc-trace-round${open ? " is-open" : ""}`}>
                  <button
                    type="button"
                    aria-expanded={open}
                    className={`ioc-debate-trace-round${round === shown.decision.round ? " is-active" : ""}`}
                    onClick={() => onToggleRound(round)}
                  >
                    <span className="ioc-expand-mark" aria-hidden="true">
                      <LuChevronRight size={13} className={open ? "rotate-90" : ""} />
                    </span>
                    Round {round}
                    <span className="ioc-debate-trace-round-count">
                      {response.agents.length} summaries
                    </span>
                  </button>
                  {open ? (
                    <div className="ioc-trace-round-body">
                      <div className="ioc-chat-panel ioc-cite-panel mt-3 flex min-h-0 flex-col gap-3">
                        <ol className="ioc-chat">
                          {response.agents.map((agent) => {
                            const verdict = agentVerdict(agent);
                            const isKey = keyTurns.has(`${agent.index}-${round}`);
                            const isFocused =
                              focused?.agent === agent.index && focused.round === round;
                            const tone = verdictHue(agentVerdict(shown.agents[agent.index]));
                            return (
                              <li
                                key={agent.index}
                                id={summaryElementId(agent.index, round)}
                                className={`ioc-chat-row ioc-chat-row-agent${
                                  isFocused ? " is-focused" : ""
                                }${isKey ? " is-evidence" : ""}`}
                                style={{ "--turn-tone": isKey ? tone : "var(--ioc-kicker)" } as CSSProperties}
                              >
                                <div className="ioc-chat-identity">
                                  <span className="ioc-chat-avatar ioc-chat-avatar-agent" aria-hidden="true">
                                    <LuBot size={13} />
                                  </span>
                                  <span className="ioc-chat-who">{agentName(agent.index)}</span>
                                  {verdict ? <VerdictBadge size="sm" verdict={verdict} /> : null}
                                  {agent.scores ? (
                                    <span className="ioc-chat-model">{percent(agent.scores.manipulator)}</span>
                                  ) : null}
                                </div>
                                <div className="ioc-chat-stack">
                                  <div className="ioc-chat-bubble ioc-chat-bubble-agent">
                                    <p className="ioc-chat-body ioc-summary-text">
                                      {agent.summary ?? "No summary in this round."}
                                    </p>
                                  </div>
                                </div>
                              </li>
                            );
                          })}
                        </ol>
                      </div>
                    </div>
                  ) : null}
                </article>
              </Fragment>
            );
          })}
        </div>
      </div>
    </section>
  );
}

/**
 * Analyze History: every result stored for the session (its history plus the
 * latest), one open at a time, as the demo's history view. The rounds bar
 * and the chart pick the result; the middle column is its evidence; the
 * right column is what the detector read, where a key round's summary is
 * brought into view.
 */
export function HistoryView({
  responses,
  blocking,
  round,
  onShowRound,
  reader,
  loading,
}: {
  /** Every result on hand, in round order (the latest last). */
  responses: DetectionResult[];
  /** The session's blocking: who its rule stops, and from which round. */
  blocking: SessionBlock;
  /** The round of the result open; null for the latest. */
  round: number | null;
  onShowRound: (round: number | null) => void;
  reader: EvidenceReader;
  loading: boolean;
}) {
  const latest = responses[responses.length - 1];
  const answered = useMemo(
    () => responses.map((response) => response.decision.round),
    [responses],
  );
  const shown =
    (round === null
      ? null
      : responses.find((response) => response.decision.round === round)) ??
    latest;
  const shownRound = shown.decision.round;
  // An agent is out of the result open once it was blocked, as the UX reads it.
  const blocked = new Set(
    blocking.agents
      .filter((agent) => round === null || agent.fromRound <= shownRound)
      .map((agent) => agent.index),
  );
  const [playing, setPlaying] = useState(false);
  const [opened, setOpened] = useState<Set<number>>(
    () => new Set([shownRound]),
  );
  const bodyRef = useRef<HTMLDivElement | null>(null);
  const { focus } = reader;

  // Another result is read from its own round: that round unfolded.
  useEffect(() => {
    setOpened(new Set([shownRound]));
  }, [shownRound]);

  // Play walks the results the detector stored, from the first.
  useEffect(() => {
    if (!playing) return;
    const at = round === null ? -1 : answered.indexOf(round);
    const next = answered[at + 1];
    if (next === undefined) {
      setPlaying(false);
      return;
    }
    const timer = window.setTimeout(() => onShowRound(next), at < 0 ? 0 : PLAY_STEP_MS);
    return () => window.clearTimeout(timer);
  }, [playing, round, answered, onShowRound]);

  // The arrow keys walk the results too.
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
      const at = answered.indexOf(shownRound);
      const next = answered[at + (event.key === "ArrowLeft" ? -1 : 1)];
      if (next !== undefined) {
        event.preventDefault();
        setPlaying(false);
        onShowRound(next);
      }
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [answered, shownRound, onShowRound]);

  // A key round asks for its turn's summary: unfold its round and scroll the
  // readings to it, once the results holding it are on hand.
  const focusRef = focus?.ref ?? null;
  const focusHere = focusRef !== null && answered.includes(focusRef.round);
  useEffect(() => {
    if (!focusRef || !focusHere) return;
    setOpened((current) => new Set(current).add(focusRef.round));
    const timer = window.setTimeout(() => {
      const column = bodyRef.current;
      const target = document.getElementById(summaryElementId(focusRef.agent, focusRef.round));
      if (!column || !target) return;
      const top =
        column.scrollTop +
        target.getBoundingClientRect().top -
        column.getBoundingClientRect().top -
        SUMMARY_MARGIN;
      column.scrollTo({ top: Math.max(0, top), behavior: "smooth" });
    }, 80);
    return () => window.clearTimeout(timer);
    // A new pick, or its round arriving with the history, moves the column.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focus, focusHere]);

  const goTo = (next: number | null) => {
    setPlaying(false);
    reader.clearFocus();
    onShowRound(next);
  };

  return (
    <div className="ioc-investigation-overview ioc-history-layout min-h-0 flex-1">
      <div className="ioc-trace-rounds-block">
        <RoundsBar
          lastRound={latest.decision.round}
          answered={answered}
          activeRound={round === null ? null : shownRound}
          playing={playing}
          onPlay={() => setPlaying((current) => !current)}
          onGoToRound={goTo}
        />
        <BlockNotes
          agents={blocking.agents.filter(
            (agent) => round === null || agent.fromRound === shownRound,
          )}
        />
      </div>

      <section
        className="ioc-investigation-graph ioc-scroll"
        aria-label="Score after each round"
      >
        <DebateSection label="Score after each round" defaultOpen>
          <ScoreChart
            responses={responses}
            shown={shown}
            onShowRound={goTo}
            stops={blocking.agents}
            showAll={round === null}
          />
          <BlockFootnote responses={responses} blocking={blocking} />
        </DebateSection>
      </section>

      <div className="ioc-investigation-overview-main ioc-scroll">
        <p className="ioc-history-shown">
          <span className="ioc-faint">Detection after round {shownRound}</span>
          <VerdictBadge size="sm" verdict={statusWithout(shown, blocked)} />
          {loading ? (
            <span className="ioc-faint">· loading earlier results…</span>
          ) : null}
        </p>
        <DebateSection
          label="Evidences"
          defaultOpen
          preview={<EvidenceCounts response={shown} hidden={blocked} />}
        >
          <EvidenceList
            hidden={blocked}
            response={shown}
            answeredRounds={new Set(answered)}
            openAgent={reader.openAgent}
            onToggleAgent={reader.toggleAgent}
            openRound={reader.openKeyRound}
            onToggleRound={(id, summary) =>
              reader.toggleKeyRound(id, summary, true)
            }
            onShowSummary={reader.showSummary}
          />
        </DebateSection>
      </div>

      <Readings
        responses={responses.filter(
          (response) => response.decision.round <= shownRound,
        )}
        shown={shown}
        opened={opened}
        onToggleRound={(picked) =>
          setOpened((current) => {
            const next = new Set(current);
            if (!next.delete(picked)) next.add(picked);
            return next;
          })
        }
        focused={focusHere ? focusRef : null}
        bodyRef={bodyRef}
      />
    </div>
  );
}
