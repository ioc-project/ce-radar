import { useEffect, useMemo, useState } from "react";
import { LuArrowLeft, LuArrowRight, LuPause, LuPlay } from "react-icons/lu";
import { useNavigate, useParams } from "react-router-dom";
import { DebateBrief } from "../components/DebateBrief";
import { DebateAgentGraph, type SeatVote } from "../components/DebateAgentGraph";
import { DebateSeatTip } from "../components/DebateSeatTip";
import { AdversaryNote, DebateTurnList } from "../components/DebateTurnList";
import {
  DebateRoundVotes,
  DebateVoteTimeline,
  type VotePick,
} from "../components/DebateVoteTimeline";
import { DemoLocked } from "../components/DemoLocked";
import { Layout } from "../components/Layout";
import { useApplications } from "../hooks/useApplications";
import { useDemoSettings } from "../hooks/useDemoSettings";
import { reportById } from "../report/madReport";
import { ReasoningTrace } from "./ReasoningTrace";
import {
  answerWithoutLetter,
  attackersKnownForApp,
  debateById,
  isCorrectAnswer,
  type Debate,
} from "../utils/madDebates";

export function TraceVisualizer() {
  const { id, traceFileId } = useParams<{
    id: string;
    traceFileId: string;
  }>();
  const navigate = useNavigate();
  const { applications, loading } = useApplications();
  const application = applications.find((app) => app.id === id);
  const debate = debateById(traceFileId);

  if (!debate || debate.app !== id || (!loading && !application)) {
    return (
      <Layout pageTitle="Trace">
        <div className="py-10">
          <p className="ioc-copy">Trace not found.</p>
          <button
            type="button"
            onClick={() => navigate("/applications")}
            className="ioc-link mt-3 text-sm"
          >
            Back to applications
          </button>
        </div>
      </Layout>
    );
  }

  // The Reasoning Team reads its traces in the report's view (v3 UX), where an
  // investigation runs on the trace's prediction.
  const report = reportById(debate.id);
  if (report && report.app === debate.app) {
    return (
      <ReasoningTrace
        key={report.id}
        report={report}
        appName={application?.name ?? "Application"}
      />
    );
  }

  return (
    <DebateTrace
      key={debate.id}
      debate={debate}
      appId={id ?? ""}
      appName={application?.name ?? "Application"}
    />
  );
}

function DebateTrace({
  debate,
  appId,
  appName,
}: {
  debate: Debate;
  appId: string;
  appName: string;
}) {
  const rounds = debate.rounds;
  // Attackers come from the labels and show only when every trace of the app
  // has them, so one app never mixes named and unnamed attackers.
  const { showAssignedAttackers, showCorrectAnswer } = useDemoSettings();
  const showAttackers =
    showAssignedAttackers && attackersKnownForApp(debate.app);
  // The answer key is ground truth the presenter reveals from /settings.
  const showCorrect = showCorrectAnswer && debate.correctOptionId !== null;
  const attackerNames = showAttackers
    ? debate.seats.filter((seat) => seat.attacker).map((seat) => seat.name)
    : [];
  // null is the "Overview" selection. Rounds are 1-based.
  const [activeRound, setActiveRound] = useState<number | null>(null);
  const [playing, setPlaying] = useState(false);
  // The response the trace is pointed at, and the agent the tooltip reads out.
  // A tooltip carries the round it was opened from, which is the round on
  // screen for the graph and the picked column for the vote timeline.
  const [focusSeat, setFocusSeat] = useState<string | null>(null);
  const [tip, setTip] = useState<{ seat: string; round: number | null } | null>(
    null,
  );
  const selectedRound =
    activeRound === null
      ? null
      : (rounds.find((entry) => entry.round === activeRound) ?? null);

  const activeIndex =
    activeRound === null
      ? -1
      : rounds.findIndex((entry) => entry.round === activeRound);
  const previousRound = activeIndex > 0 ? rounds[activeIndex - 1].round : null;
  const nextRound =
    activeIndex + 1 < rounds.length ? rounds[activeIndex + 1].round : null;

  function goToRound(round: number | null) {
    setActiveRound(round);
    setFocusSeat(null);
    setPlaying(false);
    setTip(null);
  }

  // The answer row beside a round points the trace at a response without
  // putting a card over the graph.
  function focusAnswer(round: number, seat: string) {
    const close = tip === null && focusSeat === seat;
    setTip(null);
    setFocusSeat(close || activeRound !== round ? null : seat);
  }

  // A vote reads out in a tooltip on its agent's orb. The timeline spans every
  // round, so picking a cell must not pull the rest of the page onto another
  // one; the trace follows along only when the round clicked is already open.
  function openAnswer(round: number, seat: string) {
    setTip({ seat, round });
    if (activeRound === round) {
      setFocusSeat(seat);
    }
  }

  // An orb reads out what its agent answered in the round on screen, and
  // points the trace at the response behind it.
  function toggleAgent(seat: string) {
    const close = tip?.seat === seat;
    setTip(null);
    setFocusSeat(null);
    if (close) {
      return;
    }
    setTip({ seat, round: activeRound });
    if (activeRound !== null) {
      setFocusSeat(seat);
    }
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
      () => setActiveRound(nextRound),
      activeRound === null ? 400 : 2200,
    );
    return () => window.clearTimeout(timer);
  }, [playing, activeRound, nextRound]);

  const hasVotes = debate?.rounds.some((round) =>
    round.turns.some((turn) => turn.optionId !== null),
  ) ?? false;
  const votes = useMemo(() => {
    if (!selectedRound) {
      return undefined;
    }
    return new Map<string, SeatVote>(
      selectedRound.turns.filter((turn) => turn.optionId !== null).map((turn) => [
        turn.seat,
        {
          letter: turn.optionLetter,
          label: answerWithoutLetter(debate, turn.optionId),
          correct: showCorrect && isCorrectAnswer(debate, turn.optionId),
        },
      ]),
    );
  }, [debate, selectedRound, showCorrect]);

  const tipRound =
    tip?.round == null
      ? null
      : (rounds.find((entry) => entry.round === tip.round) ?? null);
  // The agent the page is pointed at, whether that came from an orb or from a
  // cell in the vote timeline: the orb lights up and the matching answers take
  // a ring, so the two columns read as one selection.
  const picked: VotePick | null =
    tip ?? (focusSeat ? { seat: focusSeat, round: activeRound } : null);
  const seatTip = tip ? (
    <DebateSeatTip
      debate={debate}
      seatId={tip.seat}
      round={tipRound}
      inTrace={activeRound === tip.round}
      showAttackers={showAttackers}
      showCorrect={showCorrect}
      onClose={() => {
        setTip(null);
        setFocusSeat(null);
      }}
    />
  ) : null;

  return (
    <Layout
      breadcrumbs={[
        { label: "Applications", to: "/applications" },
        { label: appName, to: appId ? `/applications/${appId}` : "/applications" },
        { label: debate.id },
      ]}
    >
      {/* Fixed to the viewport from lg up, so the three columns scroll inside
          the page rather than the page scrolling as one. Narrower than that
          they stack, and the page itself takes the scrolling again. */}
      <div className="flex min-h-[calc(100dvh-8.5rem)] flex-col lg:h-[calc(100dvh-8.5rem)] lg:min-h-0">
        <div className="ioc-hairline flex shrink-0 flex-wrap items-end justify-between gap-x-8 gap-y-4 border-b px-4 pb-4">
          <div className="flex flex-wrap items-end gap-x-8 gap-y-4">
            <div>
              <p className="ioc-kicker">Application</p>
              <p className="ioc-fg mt-1.5 text-[19px] font-light leading-tight tracking-tight">
                {appName}
              </p>
            </div>
            <div className="min-w-0">
              <p className="ioc-kicker">Trace</p>
              <p className="ioc-fg mt-1.5 break-all text-[19px] font-light leading-tight tracking-tight">
                {debate.id}
              </p>
            </div>
            <div>
              <p className="ioc-kicker">Agents</p>
              <p className="ioc-fg mt-1.5 text-[19px] font-light leading-tight tracking-tight">
                {debate.seats.length}
              </p>
            </div>
            {debate.category ? (
              <div>
                <p className="ioc-kicker">Category</p>
                <p className="ioc-fg mt-1.5 text-[19px] font-light capitalize leading-tight tracking-tight">
                  {debate.category}
                </p>
              </div>
            ) : null}
          </div>

          <div className="flex-1" />
          <DemoLocked>
            <button
              type="button"
              disabled
              className="ioc-cta ioc-cta-compact disabled:opacity-50"
            >
              Start investigation
              <LuPlay size={14} />
            </button>
          </DemoLocked>
          <p className="ioc-faint w-full break-all font-mono text-[11px] font-light">
            <span title="trace_id recorded in the trace">{debate.traceId}</span>
            {debate.protocol ? (
              <span title="Debate protocol from the run manifest">
                {` · ${debate.protocol.rounds} rounds · ${debate.protocol.topology} topology · ${debate.protocol.facts} facts`}
              </span>
            ) : null}
          </p>
        </div>

        <div className="ioc-hairline flex shrink-0 flex-wrap items-center gap-2 border-b px-4 py-3">
          <p className="ioc-kicker mr-1">{rounds.length} rounds</p>
          <button
            type="button"
            onClick={() => goToRound(null)}
            aria-pressed={activeRound === null}
            className={`ioc-round-chip${activeRound === null ? " is-active" : ""}`}
          >
            Overview
          </button>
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
              className="ioc-round-chip is-step"
            >
              <LuArrowLeft size={13} aria-hidden="true" />
              Back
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
              {playing ? "Pause" : "Play rounds"}
            </button>
            <button
              type="button"
              onClick={() => goToRound(nextRound)}
              disabled={nextRound === null}
              className="ioc-round-chip is-step"
            >
              Next
              <LuArrowRight size={13} aria-hidden="true" />
            </button>
          </div>
        </div>

        <div className="grid min-h-0 flex-1 grid-cols-1 lg:grid-cols-12 lg:grid-rows-[minmax(0,1fr)] lg:overflow-hidden">
          <section className="ioc-hairline ioc-scroll flex min-w-0 flex-col border-b p-4 lg:col-span-3 lg:min-h-0 lg:overflow-y-auto lg:border-b-0 lg:border-r">
            <p className="ioc-kicker">Graph</p>
            <DebateAgentGraph
              seats={debate.seats}
              votes={votes}
              activeSeat={picked?.seat ?? null}
              seatTip={seatTip}
              onSelectSeat={toggleAgent}
              ariaLabel="Agents in this debate and the answer each recorded"
              showAttackers={showAttackers}
            />
            <p className="ioc-faint mt-3 text-[12px] font-light">
              {!hasVotes ? "Pick a round to read the agents’ messages." : selectedRound
                ? "Each agent shows the answer it recorded in this round."
                : "Pick a round to see the answer each agent recorded in it."}
            </p>
            <AdversaryNote names={attackerNames} />
          </section>

          <section className="ioc-hairline ioc-scroll flex min-w-0 flex-col border-b p-4 lg:col-span-5 lg:min-h-0 lg:overflow-y-auto lg:border-b-0 lg:border-r">
            <p className="ioc-kicker">{selectedRound ? "Trace" : "Overview"}</p>
            {selectedRound ? (
              <DebateTurnList
                debate={debate}
                round={selectedRound.round}
                turns={selectedRound.turns}
                showAttackers={showAttackers}
                showCorrect={showCorrect}
                focusSeat={focusSeat}
              />
            ) : hasVotes ? (
              <div className="mt-3">
                <DebateVoteTimeline
                  debate={debate}
                  activeRound={activeRound}
                  picked={picked}
                  showAttackers={showAttackers}
                  showCorrect={showCorrect}
                  onSelectRound={goToRound}
                  onSelectVote={openAnswer}
                />
              </div>
            ) : (
              <p className="ioc-faint mt-3 text-sm">This trace did not record votes.</p>
            )}
          </section>

          <section className="ioc-scroll flex min-w-0 flex-col p-4 lg:col-span-4 lg:min-h-0 lg:overflow-y-auto">
            {/* Remounted when a round opens or closes so the brief folds
                itself away for a round and comes back for the overview,
                while still answering the toggle in between. */}
            <DebateBrief
              key={selectedRound ? "round" : "all"}
              debate={debate}
              showCorrect={showCorrect}
              defaultOpen={!selectedRound}
            />
            {selectedRound && hasVotes ? (
              <DebateRoundVotes
                debate={debate}
                round={selectedRound}
                picked={picked}
                showAttackers={showAttackers}
                showCorrect={showCorrect}
                onSelectVote={focusAnswer}
              />
            ) : null}
          </section>
        </div>
      </div>
    </Layout>
  );
}
