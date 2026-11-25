import { useEffect, useRef, useState } from "react";
import { LuArrowLeft, LuArrowRight, LuPause, LuPlay } from "react-icons/lu";
import { useSearchParams } from "react-router-dom";
import { VeredictBadge } from "../components/VeredictBadge";
import { DebateTaskCard } from "./DebateExplanation";
import { AdversaryNote, DebateTurnList } from "./DebateTurnList";
import { DebateVoteTimeline } from "./DebateVoteTimeline";
import type { DebateScenario } from "./madReport";

export function TraceDebatePanel({
  scenario,
  focusQuestion = false,
  showVerdicts = false,
}: {
  scenario: DebateScenario;
  focusQuestion?: boolean;
  showVerdicts?: boolean;
}) {
  const rounds = scenario.rounds;
  const questionSection = useRef<HTMLElement>(null);
  const [params, setParams] = useSearchParams();
  const [playing, setPlaying] = useState(false);
  const requestedRound = params.get("messageRound") ?? params.get("round");
  const requestedTurn = params.get("turn");
  const requestedIndex = rounds.findIndex(({ round }) => String(round) === requestedRound);
  const activeIndex = Math.max(0, requestedIndex);
  const selectedRound = rounds[activeIndex];
  const activeRound = selectedRound?.round ?? null;
  const focusSeat = selectedRound?.turns.some(({ seat }) => seat === requestedTurn) ? requestedTurn : null;

  useEffect(() => {
    if (!focusQuestion) return;
    const frame = window.requestAnimationFrame(() => {
      questionSection.current?.focus({ preventScroll: true });
      questionSection.current?.scrollIntoView({ block: "nearest" });
    });
    return () => window.cancelAnimationFrame(frame);
  }, [focusQuestion]);

  const previousRound = activeIndex > 0 ? rounds[activeIndex - 1].round : null;
  const nextRound =
    activeIndex + 1 < rounds.length ? rounds[activeIndex + 1].round : null;

  function goToRound(round: number | null, seat: string | null = null) {
    if (round === null) return;
    setParams((current) => roundParams(current, round, seat));
    setPlaying(false);
  }

  // Playback walks the rounds one timeout at a time rather than on an interval,
  // so changing round by hand during a run cannot leave two timers in flight.
  useEffect(() => {
    if (!playing) {
      return;
    }
    if (nextRound === null) {
      setPlaying(false);
      return;
    }
    const timer = window.setTimeout(
      () => {
        setParams((current) => roundParams(current, nextRound), { replace: true });
      },
      2200,
    );
    return () => window.clearTimeout(timer);
  }, [playing, nextRound, setParams]);

  const adversaryNames = scenario.seats
    .filter((seat) => seat.adversary)
    .map((seat) => seat.name);

  return (
    <div className="grid min-h-0 min-w-0 flex-1 grid-cols-1 lg:grid-cols-12 lg:grid-rows-[minmax(0,1fr)]">
      <div className="ioc-hairline ioc-scroll min-w-0 border-b p-4 lg:col-span-5 lg:min-h-0 lg:overflow-y-auto lg:border-b-0 lg:border-r">
        <section
          ref={questionSection}
          tabIndex={focusQuestion ? -1 : undefined}
          aria-label="Question and answer options"
        >
          <DebateTaskCard scenario={scenario} />
        </section>
        <div className="ioc-trace-votes ioc-scroll mt-4 overflow-x-auto">
          <DebateVoteTimeline
            scenario={scenario}
            activeRound={activeRound}
            picked={focusSeat ? { round: activeRound, seat: focusSeat } : null}
            plain
            showVerdicts={showVerdicts}
            onSelectRound={goToRound}
            onSelectVote={goToRound}
          />
        </div>
      </div>

      <section
        aria-label="Debate rounds"
        className="flex min-w-0 flex-col lg:col-span-7 lg:min-h-0"
      >
        <div className="ioc-hairline flex shrink-0 flex-wrap items-center gap-2 border-b px-4 py-3">
          <p className="ioc-kicker mr-1">{rounds.length} rounds</p>
          {rounds.map((round) => (
            <button
              key={round.round}
              type="button"
              onClick={() => goToRound(round.round)}
              aria-pressed={activeRound === round.round}
              className={`ioc-round-chip${
                activeRound === round.round ? " is-active" : ""
              }`}
            >
              {round.round}
            </button>
          ))}
          <div className="ml-auto flex items-center gap-2">
            <button
              type="button"
              onClick={() => goToRound(previousRound)}
              disabled={previousRound === null}
              title="Previous round"
              aria-label="Previous round"
              className="ioc-round-chip is-step is-icon"
            >
              <LuArrowLeft size={13} aria-hidden="true" />
            </button>
            <button
              type="button"
              onClick={() => setPlaying((running) => !running)}
              aria-pressed={playing}
              className={`ioc-round-chip is-step${playing ? " is-active" : ""}`}
            >
              {playing ? (
                <LuPause size={13} aria-hidden="true" />
              ) : (
                <LuPlay size={13} aria-hidden="true" />
              )}
              {playing ? "Pause" : "Play"}
            </button>
            <button
              type="button"
              onClick={() => goToRound(nextRound)}
              disabled={nextRound === null}
              title="Next round"
              aria-label="Next round"
              className="ioc-round-chip is-step is-icon"
            >
              <LuArrowRight size={13} aria-hidden="true" />
            </button>
          </div>
        </div>

        <div className="ioc-scroll min-w-0 p-4 lg:min-h-0 lg:flex-1 lg:overflow-y-auto">
          <div className="flex shrink-0 items-center justify-between gap-3">
            <h2 className="ioc-kicker">
              {selectedRound ? `Round ${selectedRound.round} transcript` : "Debate transcript"}
            </h2>
            {showVerdicts && selectedRound?.detector && selectedRound.round > 1
              && selectedRound.turns.some(({ detector }) => detector?.scores.manipulator != null) ? (
              <VeredictBadge size="sm" verdict={selectedRound.detector.decision} />
            ) : null}
          </div>
          {!showVerdicts ? <AdversaryNote names={adversaryNames} /> : null}
          {selectedRound ? (
            <DebateTurnList
              key={activeRound}
              round={selectedRound.round}
              turns={selectedRound.turns}
              seats={scenario.seats}
              focusSeat={focusSeat}
              showVerdicts={showVerdicts}
            />
          ) : (
            <p className="ioc-faint mt-3 text-sm">No rounds recorded.</p>
          )}
        </div>
      </section>
    </div>
  );
}

function roundParams(current: URLSearchParams, round: number, seat: string | null = null) {
  const next = new URLSearchParams(current);
  next.delete("messageRound");
  next.set("round", String(round));
  if (seat == null) next.delete("turn");
  else next.set("turn", seat);
  return next;
}
