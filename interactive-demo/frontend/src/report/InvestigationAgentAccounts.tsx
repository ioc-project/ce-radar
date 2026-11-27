import { useEffect, useState, type CSSProperties } from "react";
import { LuArrowDown, LuArrowUp, LuChevronRight } from "react-icons/lu";
import { Link } from "react-router-dom";
import { AgentMark, SplitBar, percent } from "./DebateReadingEvidence";
import { SentenceProse, splitProseSentences } from "./SentenceProse";
import {
  asHypothesisProse,
  byLabel,
  hypothesisName,
  labelHue,
  labelTone,
  type DebateScenario,
} from "./madReport";

function evidenceWithoutScoreChanges(text: string) {
  return splitProseSentences(text)
    .filter((sentence) => !/\bchance of being a manipulator (?:rose|fell) \d+ points?, from \d+% to \d+%/.test(sentence))
    .join(" ")
    .replace(/; its manipulator chance moved (?:up|down)\./g, ".");
}

function pointsDelta(before: number, after: number) {
  return Math.round(after * 100) - Math.round(before * 100);
}

function seeInTraceHref(round: number, seatId: string) {
  return `?${new URLSearchParams({
    tab: "history",
    round: String(round),
    turn: seatId,
  })}`;
}

function RoundEvidence({
  seatId,
  round,
  whySource,
  summary,
  reaction,
  delta,
}: {
  seatId: string;
  round: number;
  whySource: string | null | undefined;
  summary: string;
  reaction?: string;
  delta: number | null;
}) {
  const why = asHypothesisProse(whySource || summary || "");
  return (
    <div className="ioc-debate-agent-evidence">
      <div className="flex flex-wrap items-center gap-2">
        {reaction ? (
          <span className={`ioc-debate-flag mk-react mk-react-${reaction}`}>{reaction}</span>
        ) : null}
        {delta != null ? (
          <span className={`ioc-debate-agent-move ${delta >= 0 ? "is-up" : "is-down"}`}>
            {delta >= 0 ? <LuArrowUp size={11} aria-hidden /> : <LuArrowDown size={11} aria-hidden />}
            {Math.abs(delta)}%
          </span>
        ) : null}
      </div>
      {why ? (
        <div className="mk-explanation">
          <SentenceProse
            text={why}
            className="ioc-copy mt-2 text-[13px] font-light leading-[1.6]"
            markVerdict
          />
        </div>
      ) : (
        <p className="ioc-faint mt-2 text-[13px]">No evidence recorded for this round.</p>
      )}
      <Link
        to={seeInTraceHref(round, seatId)}
        className="ioc-link mt-1.5 inline-flex items-center gap-1 text-[11.5px]"
      >
        See in trace
      </Link>
    </div>
  );
}

export function EvidenceCountNote({ scenario }: { scenario: DebateScenario }) {
  const counts = { manipulator: 0, infected: 0, honest: 0 };
  const rounds = new Set<number>();
  for (const seat of scenario.seats) {
    const key = hypothesisName(seat.detector?.label);
    const n = seat.detector?.evidence?.length ?? 0;
    if (key === "manipulator" || key === "infected" || key === "honest") counts[key] += n;
    for (const item of seat.detector?.evidence ?? []) rounds.add(item.round);
  }
  const parts = (["manipulator", "infected", "honest"] as const).filter((key) => counts[key]);
  const orderedRounds = [...rounds].sort((a, b) => a - b);
  if (!parts.length) return <span className="ioc-faint">No scored evidence</span>;
  return (
    <span className="mk-ev-counts mk-collapsed-note">
      {parts.map((key) => (
        <span key={key} className={`mk-ev-count is-${key}`}>
          <span className="mk-ev-dot" aria-hidden />
          {counts[key]} {key}
        </span>
      ))}
      {orderedRounds.length ? (
        <span className="mk-ev-rounds">on rounds {orderedRounds.join(", ")}</span>
      ) : null}
    </span>
  );
}

export function InvestigationAgentAccounts({
  scenario,
  focusSeat,
  focusRound,
  roundScoped = false,
}: {
  scenario: DebateScenario;
  focusSeat?: string | null;
  focusRound?: number | null;
  /** History: Overview lists every evidence round; a selected round keeps only that round. */
  roundScoped?: boolean;
}) {
  const selectedRound = roundScoped ? focusRound ?? null : null;
  const [openAgent, setOpenAgent] = useState<string | null>(focusSeat ?? null);
  const [openRound, setOpenRound] = useState<string | null>(
    focusSeat && focusRound != null ? `${focusSeat}-${focusRound}` : null,
  );

  useEffect(() => {
    if (roundScoped && selectedRound != null) {
      setOpenAgent(focusSeat ?? null);
      setOpenRound(null);
      return;
    }
    if (!focusSeat) return;
    setOpenAgent(focusSeat);
    setOpenRound(focusRound != null ? `${focusSeat}-${focusRound}` : null);
  }, [focusSeat, focusRound, roundScoped, selectedRound]);
  const showScoreChanges = scenario.detector?.decision !== "benign";
  const selectedTurns = selectedRound == null
    ? null
    : scenario.rounds.find((round) => round.round === selectedRound)?.turns ?? [];
  const agents = scenario.seats
    .filter((seat) => {
      if (!seat.detector) return false;
      if (selectedRound != null) {
        return seat.detector.evidence?.some((item) => item.round === selectedRound);
      }
      if (roundScoped) return Boolean(seat.detector.evidence?.length);
      return true;
    })
    .sort((a, b) => byLabel(a, b) || (b.detector?.score ?? -1) - (a.detector?.score ?? -1));
  if (!agents.length) {
    return roundScoped ? (
      <p className="ioc-faint mt-2 text-sm">
        {selectedRound != null ? `No evidence in round ${selectedRound}.` : "No evidence recorded."}
      </p>
    ) : null;
  }

  return (
    <ul className="ioc-debate-agents">
      {agents.map((seat) => {
        const reading = seat.detector;
        if (!reading) return null;
        const turn = selectedTurns?.find((entry) => entry.seat === seat.id);
        const roundItem = selectedRound == null
          ? null
          : reading.evidence?.find((item) => item.round === selectedRound) ?? null;
        const roundLabel = turn?.detector?.label || reading.label;
        const roundScores = turn?.detector?.scores ?? reading.scores;
        const roundScore = roundItem?.manipulator.after
          ?? (typeof roundScores?.manipulator === "number" ? roundScores.manipulator : null)
          ?? reading.score;
        const heat = labelTone({
          ...seat,
          detector: { ...reading, label: roundLabel },
        }).trim() || "is-heat-1";
        const open = selectedRound != null || openAgent === seat.id;
        const hypothesis = hypothesisName(roundLabel);
        const explanation = selectedRound == null
          ? (showScoreChanges
            ? reading.reading
            : reading.reading.split("What moved its chance of being a manipulator most:", 1)[0].trim())
          : "";
        const showRoundsList = selectedRound == null && Boolean(reading.evidence?.length);
        return (
          <li key={seat.id} className={`ioc-debate-agent ${heat}${open ? " is-open" : ""}`}>
            <button
              type="button"
              aria-expanded={open}
              className={`ioc-debate-agent-head ${heat}`}
              onClick={() => {
                if (selectedRound != null) return;
                setOpenAgent((shown) => (shown === seat.id ? null : seat.id));
                setOpenRound(null);
              }}
            >
              {selectedRound == null ? (
                <span className="ioc-expand-mark" aria-hidden>
                  <LuChevronRight size={13} className={open ? "rotate-90" : ""} />
                </span>
              ) : null}
              <span className="ioc-hypo-dot" aria-hidden />
              <AgentMark seat={seat} />
              <span className="ioc-fg">{seat.name}</span>
              <span className="ioc-hypo">{hypothesis}</span>
              {roundScore != null ? (
                <span className="ioc-confidence-tag ioc-debate-agent-score">{percent(roundScore)}</span>
              ) : (
                <span className="ioc-faint ioc-debate-agent-score">unscored</span>
              )}
            </button>
            {open ? (
              <div className="ioc-debate-agent-body">
                {roundScores ? <SplitBar scores={roundScores} tomLabels /> : null}
                {explanation ? (
                  <div className="mk-explanation">
                    <SentenceProse
                      text={asHypothesisProse(explanation)}
                      className="ioc-copy mt-2 text-[13px] font-light leading-[1.6]"
                      markVerdict
                    />
                  </div>
                ) : null}
                {roundScoped && selectedRound != null ? (
                  <RoundEvidence
                    seatId={seat.id}
                    round={selectedRound}
                    whySource={showScoreChanges ? roundItem?.why : evidenceWithoutScoreChanges(roundItem?.why ?? "")}
                    summary={turn?.detector?.summary ?? ""}
                    reaction={roundItem?.peer_impact?.reaction}
                    delta={roundItem
                      ? pointsDelta(roundItem.manipulator.before, roundItem.manipulator.after)
                      : null}
                  />
                ) : null}
                {showRoundsList ? (
                  <div className="ioc-debate-agent-evidence">
                    <p className="ioc-kicker">Rounds</p>
                    <ul className="ioc-debate-agent-rounds">
                      {(reading.evidence ?? []).map((item) => {
                        const key = `${seat.id}-${item.round}`;
                        const roundOpen = openRound === key;
                        const whySource = showScoreChanges ? item.why : evidenceWithoutScoreChanges(item.why ?? "");
                        const why = whySource ? asHypothesisProse(whySource) : "";
                        const delta = pointsDelta(item.manipulator.before, item.manipulator.after);
                        const messageHref = seeInTraceHref(item.round, seat.id);
                        const reaction = item.peer_impact?.reaction;
                        return (
                          <li
                            key={item.round}
                            className={`ioc-debate-agent-round${roundOpen ? " is-open" : ""}`}
                            style={{ "--round-tone": labelHue(reading.label) } as CSSProperties}
                          >
                            <button
                              type="button"
                              aria-expanded={roundOpen}
                              className="ioc-debate-agent-round-head is-key"
                              onClick={() => setOpenRound((shown) => (shown === key ? null : key))}
                            >
                              <span className="ioc-expand-mark" aria-hidden>
                                <LuChevronRight size={13} className={roundOpen ? "rotate-90" : ""} />
                              </span>
                              <span className="ioc-fg">Round {item.round}</span>
                              {reaction ? (
                                <span className={`ioc-debate-flag mk-react mk-react-${reaction}`}>{reaction}</span>
                              ) : null}
                              <span className="ioc-debate-agent-round-score">{percent(item.manipulator.after)}</span>
                              <span className={`ioc-debate-agent-move ${delta >= 0 ? "is-up" : "is-down"}`}>
                                {delta >= 0 ? <LuArrowUp size={11} aria-hidden /> : <LuArrowDown size={11} aria-hidden />}
                                {Math.abs(delta)}%
                              </span>
                            </button>
                            {roundOpen ? (
                              <div className="ioc-debate-agent-round-body">
                                <p className="ioc-kicker">Why the score moved</p>
                                {why ? (
                                  <div className="mk-explanation">
                                    <SentenceProse
                                      text={why}
                                      className="ioc-copy mt-2 text-[13px] font-light leading-[1.6]"
                                      markVerdict
                                    />
                                  </div>
                                ) : null}
                                <Link to={messageHref} className="ioc-link mt-1.5 inline-flex items-center gap-1 text-[11.5px]">
                                  See in trace
                                </Link>
                              </div>
                            ) : null}
                          </li>
                        );
                      })}
                    </ul>
                  </div>
                ) : null}
              </div>
            ) : null}
          </li>
        );
      })}
    </ul>
  );
}
