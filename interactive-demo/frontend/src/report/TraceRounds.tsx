// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

import { useEffect, useLayoutEffect, useRef, useState, type RefObject } from "react";
import { LuArrowLeft, LuArrowRight, LuChevronRight, LuPause, LuPlay } from "react-icons/lu";
import { useSearchParams } from "react-router-dom";
import { VeredictBadge } from "../components/VeredictBadge";
import { AdversaryNote, DebateTurnList } from "./DebateTurnList";
import type { DebateScenario } from "./madReport";

export function roundAnchorId(round: number): string {
  return `trace-round-${round}`;
}

export function roundParams(current: URLSearchParams, round: number, seat: string | null = null) {
  const next = new URLSearchParams(current);
  next.delete("messageRound");
  next.set("round", String(round));
  if (seat == null) next.delete("turn");
  else next.set("turn", seat);
  return next;
}

export function overviewParams(current: URLSearchParams) {
  const next = new URLSearchParams(current);
  next.delete("messageRound");
  next.delete("round");
  next.delete("turn");
  return next;
}

export function useTraceRoundNav(scenario: DebateScenario) {
  const rounds = scenario.rounds;
  const transcriptRef = useRef<HTMLDivElement>(null);
  const pendingScroll = useRef(false);
  const alignedOnce = useRef(false);
  const spyLock = useRef(false);
  const activeRoundRef = useRef<number | null>(null);
  const openedRef = useRef<Set<number>>(new Set());
  const [params, setParams] = useSearchParams();
  const [playing, setPlaying] = useState(false);
  const [opened, setOpened] = useState<Set<number>>(() => new Set());
  const requestedRound = params.get("messageRound") ?? params.get("round");
  const requestedTurn = params.get("turn");
  const prevTurn = useRef(requestedTurn);
  const requestedIndex = rounds.findIndex(({ round }) => String(round) === requestedRound);
  const selectedRound = requestedIndex >= 0 ? rounds[requestedIndex] : undefined;
  const activeRound = selectedRound?.round ?? null;
  const focusSeat = selectedRound?.turns.some(({ seat }) => seat === requestedTurn) ? requestedTurn : null;
  activeRoundRef.current = activeRound;
  openedRef.current = opened;

  function openRound(round: number) {
    setOpened((current) => {
      if (current.has(round)) return current;
      const next = new Set(current);
      next.add(round);
      return next;
    });
  }

  function closeRound(round: number) {
    setOpened((current) => {
      if (!current.has(round)) return current;
      const next = new Set(current);
      next.delete(round);
      return next;
    });
  }

  function alignRound(round: number, behavior: ScrollBehavior, seat: string | null = null) {
    const root = transcriptRef.current;
    const target = root?.querySelector<HTMLElement>(
      `#${CSS.escape(roundAnchorId(round))}`,
    );
    if (!root || !target) return;
    let el: HTMLElement = target;
    if (seat) {
      const turn = target.querySelector<HTMLElement>(
        `#${CSS.escape(`debate-turn-${seat}`)}`,
      );
      if (turn) el = turn;
    }
    const top = el.getBoundingClientRect().top
      - root.getBoundingClientRect().top
      + root.scrollTop;
    root.scrollTo({ top: Math.max(0, top), behavior });
  }

  useEffect(() => {
    if (activeRound == null) return;
    openRound(activeRound);
  }, [activeRound]);

  useLayoutEffect(() => {
    if (requestedTurn && requestedTurn !== prevTurn.current) {
      pendingScroll.current = true;
    }
    prevTurn.current = requestedTurn;
  }, [requestedTurn]);

  useLayoutEffect(() => {
    if (activeRound == null) return;
    const fromLink = pendingScroll.current || !alignedOnce.current;
    alignedOnce.current = true;
    if (!fromLink) return;
    pendingScroll.current = false;
    spyLock.current = true;
    const seat = focusSeat;
    const frame = window.requestAnimationFrame(() => {
      alignRound(activeRound, "smooth", seat);
    });
    const unlock = window.setTimeout(() => {
      spyLock.current = false;
    }, 700);
    return () => {
      window.cancelAnimationFrame(frame);
      window.clearTimeout(unlock);
    };
  }, [activeRound, focusSeat]);

  useEffect(() => {
    const root = transcriptRef.current;
    if (!root || !rounds.length) return;
    let frame = 0;
    const onScroll = () => {
      if (spyLock.current || pendingScroll.current) return;
      if (root.scrollTop < 4) return;
      if (frame) return;
      frame = window.requestAnimationFrame(() => {
        frame = 0;
        if (spyLock.current || pendingScroll.current) return;
        const box = root.getBoundingClientRect();
        let current: number | null = null;
        const shown = openedRef.current;
        let highestOpen = 0;
        for (const n of shown) if (n > highestOpen) highestOpen = n;
        let nextHeader: { n: number; top: number } | null = null;
        for (const node of root.querySelectorAll<HTMLElement>("[data-trace-round]")) {
          const n = Number(node.dataset.traceRound);
          if (!Number.isFinite(n)) continue;
          const header = node.querySelector<HTMLElement>(".ioc-debate-trace-round") ?? node;
          const headerBox = header.getBoundingClientRect();
          if (headerBox.top <= box.top + 20) current = n;
          if (n > highestOpen && (nextHeader == null || n < nextHeader.n)) {
            nextHeader = { n, top: headerBox.top };
          }
        }
        const peek = nextHeader
          && nextHeader.top < box.bottom - 8
          && nextHeader.top > box.top - 24;
        if (current != null) openRound(current);
        if (peek && nextHeader) openRound(nextHeader.n);
        if (current == null || current === activeRoundRef.current) return;
        setParams((currentParams) => roundParams(currentParams, current, null), {
          replace: true,
        });
      });
    };
    root.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      root.removeEventListener("scroll", onScroll);
      if (frame) window.cancelAnimationFrame(frame);
    };
  }, [rounds.length, setParams]);

  const previousRound = requestedIndex > 0 ? rounds[requestedIndex - 1].round : null;
  const nextRound = requestedIndex >= 0
    ? (requestedIndex + 1 < rounds.length ? rounds[requestedIndex + 1].round : null)
    : (rounds[0]?.round ?? null);

  function goToRound(round: number | null, seat: string | null = null) {
    setPlaying(false);
    if (round === null) {
      setParams((current) => overviewParams(current));
      return;
    }
    openRound(round);
    pendingScroll.current = true;
    const already = activeRound === round && (seat ?? null) === (focusSeat ?? null);
    setParams((current) => roundParams(current, round, seat));
    if (already) {
      spyLock.current = true;
      window.requestAnimationFrame(() => {
        alignRound(round, "smooth", seat);
        window.setTimeout(() => {
          spyLock.current = false;
        }, 700);
      });
    }
  }

  function onRoundHeader(round: number) {
    if (opened.has(round) && activeRound === round) {
      closeRound(round);
      return;
    }
    goToRound(round, opened.has(round) ? focusSeat : null);
  }

  useEffect(() => {
    if (!playing) return;
    if (nextRound === null) {
      setPlaying(false);
      return;
    }
    const delay = activeRound == null ? 0 : 2200;
    const timer = window.setTimeout(
      () => {
        pendingScroll.current = true;
        setParams((current) => roundParams(current, nextRound), { replace: true });
      },
      delay,
    );
    return () => window.clearTimeout(timer);
  }, [playing, activeRound, nextRound, setParams]);

  return {
    rounds,
    opened,
    playing,
    setPlaying,
    activeRound,
    focusSeat,
    previousRound,
    nextRound,
    goToRound,
    onRoundHeader,
    transcriptRef,
  };
}

export function TraceRoundsBar({
  rounds,
  activeRound,
  previousRound,
  nextRound,
  playing,
  onPlay,
  onGoToRound,
  showOverview = false,
  evidenceRounds,
}: {
  rounds: DebateScenario["rounds"];
  activeRound: number | null;
  previousRound: number | null;
  nextRound: number | null;
  playing: boolean;
  onPlay: () => void;
  onGoToRound: (round: number | null) => void;
  showOverview?: boolean;
  evidenceRounds?: ReadonlySet<number>;
}) {
  const firstRound = rounds[0]?.round ?? null;
  const overview = showOverview && activeRound == null;
  const canPrev = showOverview ? activeRound != null : previousRound != null;
  const goPrev = () => {
    if (showOverview && activeRound === firstRound) {
      onGoToRound(null);
      return;
    }
    onGoToRound(previousRound);
  };

  return (
    <div className="ioc-trace-rounds">
      <p className="ioc-kicker mr-1">{rounds.length} rounds</p>
      {showOverview ? (
        <button
          type="button"
          onClick={() => onGoToRound(null)}
          aria-current={overview ? "step" : undefined}
          className={`ioc-round-chip is-wide${overview ? " is-active" : ""}`}
        >
          Overview
        </button>
      ) : null}
      {rounds.map((round) => (
        <a
          key={round.round}
          href={`#${roundAnchorId(round.round)}`}
          onClick={(event) => {
            event.preventDefault();
            onGoToRound(round.round);
          }}
          aria-current={activeRound === round.round ? "step" : undefined}
          aria-label={
            evidenceRounds?.has(round.round)
              ? `Round ${round.round}, has evidence`
              : `Round ${round.round}`
          }
          className={`ioc-round-chip${activeRound === round.round ? " is-active" : ""}${
            evidenceRounds?.has(round.round) ? " is-evidence" : ""
          }`}
        >
          {round.round}
        </a>
      ))}
      <div className="ml-auto flex items-center gap-2">
        <button
          type="button"
          onClick={goPrev}
          disabled={!canPrev}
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
          {playing ? (
            <LuPause size={14} aria-hidden="true" />
          ) : (
            <LuPlay size={14} aria-hidden="true" />
          )}
          {playing ? "Pause" : "Play"}
        </button>
        <button
          type="button"
          onClick={() => onGoToRound(nextRound)}
          disabled={nextRound === null}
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

export function TraceTranscript({
  scenario,
  showVerdicts,
  opened,
  activeRound,
  focusSeat,
  transcriptRef,
  onRoundHeader,
}: {
  scenario: DebateScenario;
  showVerdicts: boolean;
  opened: ReadonlySet<number>;
  activeRound: number | null;
  focusSeat: string | null;
  transcriptRef: RefObject<HTMLDivElement | null>;
  onRoundHeader: (round: number) => void;
}) {
  const rounds = scenario.rounds;
  const evidenceRounds = new Set(
    scenario.seats.flatMap((seat) => (seat.detector?.evidence ?? []).map((item) => item.round)),
  );
  const adversaryNames = scenario.seats
    .filter((seat) => seat.adversary)
    .map((seat) => seat.name);

  return (
    <section
      aria-label="Trace"
      className="ioc-trace-transcript"
    >
      <h2 className="ioc-kicker ioc-trace-transcript-kicker">Trace</h2>
      <div ref={transcriptRef} className="ioc-trace-body ioc-scroll">
        {!showVerdicts ? <AdversaryNote names={adversaryNames} /> : null}
        {rounds.length ? (
        <div className="ioc-trace-round-list">
          {rounds.map((round) => {
            const open = opened.has(round.round);
            const responses = round.turns.length;
            const roundVerdict = showVerdicts && round.detector && round.round > 1
              && round.turns.some(({ detector: reading }) => reading?.scores.manipulator != null)
              ? round.detector.decision
              : null;
            return (
              <article
                key={round.round}
                id={roundAnchorId(round.round)}
                data-trace-round={round.round}
                className={`ioc-trace-round${open ? " is-open" : ""}`}
              >
                <button
                  type="button"
                  aria-expanded={open}
                  aria-current={open ? "true" : undefined}
                  className={`ioc-debate-trace-round${activeRound === round.round ? " is-active" : ""}${
                    evidenceRounds.has(round.round) ? " is-evidence" : ""
                  }`}
                  onClick={() => onRoundHeader(round.round)}
                >
                  <span className="ioc-expand-mark" aria-hidden="true">
                    <LuChevronRight size={13} className={open ? "rotate-90" : ""} />
                  </span>
                  Round {round.round}
                  <span className="ioc-debate-trace-round-count">
                    {responses} {responses === 1 ? "response" : "responses"}
                  </span>
                </button>
                {open ? (
                  <div className="ioc-trace-round-body">
                    {roundVerdict ? (
                      <div className="mb-2">
                        <VeredictBadge size="sm" verdict={roundVerdict} />
                      </div>
                    ) : null}
                    <DebateTurnList
                      round={round.round}
                      turns={round.turns}
                      seats={scenario.seats}
                      focusSeat={activeRound === round.round ? focusSeat : null}
                      showVerdicts={showVerdicts}
                    />
                  </div>
                ) : null}
              </article>
            );
          })}
        </div>
      ) : (
        <p className="ioc-faint mt-3 text-sm">No rounds recorded.</p>
      )}
      </div>
    </section>
  );
}
