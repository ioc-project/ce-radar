import { useEffect, useRef, useState } from "react";
import {
  VERDICT_NAMES,
  agentName,
  isScored,
  percent,
} from "../detector/reading";
import type { DetectionResult } from "../detector/types";
import type { EvidenceReader } from "../hooks/useEvidenceReader";
import { DebateSection } from "./DebateSection";
import { DetectorReadings, summaryElementId } from "./DetectorReadings";
import { EvidenceList } from "./EvidenceList";
import { ScoresHistory } from "./ScoresHistory";

/** The history's own sections, kept open or folded across visits. */
export interface HistorySections {
  scores: boolean;
  evidence: boolean;
  readings: boolean;
}

/** How far the column is scrolled past a summary, so its round heading
    stays in view above it. */
const SUMMARY_MARGIN = 60;
/** How much of a summary has to be on screen once it has been pointed at. */
const SUMMARY_SHOWN = 160;
/** Time for the column's smooth scroll to land before checking where it
    left the summary. */
const SCROLL_SETTLE_MS = 450;

const FLAG_TONES = {
  malicious: "is-danger",
  benign: "is-ok",
  error: "",
} as const;

/**
 * Every response the detector sent for a trace, one open at a time: the
 * scores over all of them on top, which also picks the one open; then that
 * response's evidence beside what the detector read in each round up to it.
 * A key round points at its turn's summary, which the readings column
 * unfolds and scrolls to while the rest of the history stays where it was.
 */
export function DetectionHistory({
  responses,
  round,
  onShowRound,
  reader,
  sections,
  onSectionsChange,
}: {
  /** Every response fetched for the trace, in round order. */
  responses: DetectionResult[];
  /** The round of the response open. */
  round: number;
  onShowRound: (round: number) => void;
  reader: EvidenceReader;
  sections: HistorySections;
  onSectionsChange: (sections: HistorySections) => void;
}) {
  const latest = responses[responses.length - 1];
  const shown =
    responses.find((response) => response.decision.round === round) ?? latest;
  const answeredRounds = new Set(
    responses.map((response) => response.decision.round),
  );
  const readingsColumn = useRef<HTMLElement | null>(null);
  const [openReadings, setOpenReadings] = useState<Set<number>>(
    () => new Set([shown.decision.round]),
  );
  const { focus } = reader;

  // Another response is read from its own round down: that round unfolded.
  useEffect(() => {
    setOpenReadings(new Set([round]));
  }, [round]);

  // A key round asks for its turn's summary: unfold its round in the readings
  // and scroll that column to it. The column cannot scroll a summary near
  // its end up to the top, and its lower part can sit under the fold of the
  // history; then the history itself moves, just enough to show it.
  useEffect(() => {
    if (!focus) {
      return;
    }
    const { agent, round: summaryRound } = focus.ref;
    setOpenReadings((open) => new Set(open).add(summaryRound));
    if (!sections.readings) {
      onSectionsChange({ ...sections, readings: true });
    }
    const row = () =>
      document.getElementById(summaryElementId(agent, summaryRound));
    const timer = window.setTimeout(() => {
      const column = readingsColumn.current;
      const target = row();
      if (!column || !target) return;
      const top =
        column.scrollTop +
        target.getBoundingClientRect().top -
        column.getBoundingClientRect().top -
        SUMMARY_MARGIN;
      column.scrollTo({ top, behavior: "smooth" });
    }, 80);
    const settle = window.setTimeout(() => {
      const history = readingsColumn.current?.closest(".ioc-history");
      const target = row()?.getBoundingClientRect();
      if (!history || !target) return;
      const bottom = Math.min(
        history.getBoundingClientRect().bottom,
        window.innerHeight,
      );
      const short =
        target.top + Math.min(target.height, SUMMARY_SHOWN) - bottom;
      if (short > 0) {
        history.scrollBy({ top: short, behavior: "smooth" });
      }
    }, 80 + SCROLL_SETTLE_MS);
    return () => {
      window.clearTimeout(timer);
      window.clearTimeout(settle);
    };
    // Only a new pick moves the column, not a section being folded.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focus]);

  // The arrow keys walk the responses the detector sent.
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") {
        return;
      }
      const rounds = responses.map((response) => response.decision.round);
      const at = rounds.indexOf(round);
      const next = rounds[at + (event.key === "ArrowLeft" ? -1 : 1)];
      if (next !== undefined) {
        event.preventDefault();
        onShowRound(next);
      }
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [responses, round, onShowRound]);

  const { decision } = shown;
  const lastRound = latest.decision.round;

  return (
    <div className="ioc-history">
      <div className="ioc-history-chart">
        <DebateSection
          label="Scores history"
          open={sections.scores}
          onOpenChange={(open) =>
            onSectionsChange({ ...sections, scores: open })
          }
        >
          <ScoresHistory
            responses={responses}
            shownRound={shown.decision.round}
            onShowRound={onShowRound}
          />
        </DebateSection>
      </div>

      <div className="ioc-history-head">
        <span className="ioc-kicker">Rounds</span>
        <div className="ioc-history-picker">
          {responses.map((response) => {
            const entry = response.decision.round;
            return (
              <button
                key={entry}
                type="button"
                onClick={() => onShowRound(entry)}
                aria-pressed={entry === shown.decision.round}
                className={`ioc-round-chip${
                  entry === shown.decision.round ? " is-active" : ""
                }`}
              >
                {entry}
                {entry === lastRound ? (
                  <span className="ioc-history-latest" aria-hidden />
                ) : null}
              </button>
            );
          })}
        </div>
        {isScored(shown) ? (
          <span className={`ioc-debate-flag ${FLAG_TONES[decision.verdict]}`}>
            {VERDICT_NAMES[decision.verdict]}
          </span>
        ) : (
          <span className="ioc-faint">in progress</span>
        )}
        {decision.suspects.map((index) => (
          <span key={index} className="ioc-debate-flag is-danger">
            {agentName(index)} · {percent(decision.scores[index])}
          </span>
        ))}
        {shown === latest ? (
          <span className="ioc-faint">latest</span>
        ) : (
          <button
            type="button"
            onClick={() => onShowRound(lastRound)}
            className="ioc-link text-[12px]"
          >
            Back to latest →
          </button>
        )}
      </div>

      <div className="ioc-history-cols">
        <div className="ioc-history-evidence ioc-debate-stack">
          <DebateSection
            label="Evidences"
            note={`response of round ${shown.decision.round}`}
            noteFlush
            open={sections.evidence}
            onOpenChange={(open) =>
              onSectionsChange({ ...sections, evidence: open })
            }
          >
            <EvidenceList
              response={shown}
              answeredRounds={answeredRounds}
              openAgent={reader.openAgent}
              onToggleAgent={reader.toggleAgent}
              openRound={reader.openKeyRound}
              onToggleRound={(id, summary) =>
                reader.toggleKeyRound(id, summary, true)
              }
              summaryPlace="on the right"
              onShowSummary={reader.showSummary}
            />
          </DebateSection>
        </div>

        <aside ref={readingsColumn} className="ioc-history-readings">
          <DebateSection
            label="What the detector read"
            open={sections.readings}
            onOpenChange={(open) =>
              onSectionsChange({ ...sections, readings: open })
            }
          >
            <DetectorReadings
              responses={responses.filter(
                (response) => response.decision.round <= shown.decision.round,
              )}
              shown={shown}
              openRounds={openReadings}
              onToggleRound={(picked) =>
                setOpenReadings((open) => {
                  const next = new Set(open);
                  if (!next.delete(picked)) next.add(picked);
                  return next;
                })
              }
            />
          </DebateSection>
        </aside>
      </div>
    </div>
  );
}
