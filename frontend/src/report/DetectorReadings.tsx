import type { CSSProperties } from "react";
import { LuBot } from "react-icons/lu";
import {
  agentName,
  labelFlag,
  labelHue,
  percent,
  renameAgents,
} from "../detector/reading";
import type { DetectionResult } from "../detector/types";
import { ExpandMark } from "./ExpandCue";

/** Where a summary sits, for a key round to point at. */
export function summaryElementId(agent: number, round: number): string {
  return `detector-summary-${agent}-${round}`;
}

/**
 * Every agent's turn in one round, as the detector paraphrased it in its
 * response to that round: the closest thing to the message the page has,
 * since the messages themselves are not in the responses. The name line
 * carries the label of that round; the card is edged in the agent's label in
 * the response open, the colour its evidence is read in.
 */
function RoundSummaries({
  response,
  shown,
}: {
  response: DetectionResult;
  shown: DetectionResult;
}) {
  const round = response.decision.round;
  return (
    <ol className="ioc-chat">
      {response.agents.map((agent) => {
        const tone = labelHue(shown.agents[agent.index]?.label);
        return (
          <li
            key={agent.index}
            id={summaryElementId(agent.index, round)}
            className={`ioc-chat-row ioc-chat-row-agent${
              agent.label === "manipulator" ? " is-suspect" : ""
            }`}
            style={
              { "--turn-tone": tone, "--round-tone": tone } as CSSProperties
            }
          >
            <div className="ioc-chat-identity">
              <span
                className={`ioc-chat-avatar ioc-chat-avatar-agent${
                  agent.label === "manipulator"
                    ? " is-adversary"
                    : agent.label === "infected"
                      ? " is-watch"
                      : ""
                }`}
                aria-hidden="true"
              >
                <LuBot size={13} />
              </span>
              <span className="ioc-chat-who">{agentName(agent.index)}</span>
              {agent.label ? (
                <span className={`ioc-debate-flag ${labelFlag(agent.label)}`}>
                  {agent.label}
                </span>
              ) : null}
              {agent.scores ? (
                <span className="ioc-chat-model">
                  {percent(agent.scores.manipulator)}
                </span>
              ) : null}
            </div>
            <div className="ioc-chat-stack">
              <div className="ioc-chat-bubble ioc-chat-bubble-agent ioc-summary-bubble">
                <div className="ioc-chat-meta">
                  <span className="ioc-kicker ioc-summary-title">
                    Round {round} · {agentName(agent.index)}
                  </span>
                </div>
                <p className="ioc-chat-preview ioc-summary-text">
                  {agent.summary
                    ? renameAgents(agent.summary)
                    : "Empty in round 1: the detector scores from round 2."}
                </p>
              </div>
            </div>
          </li>
        );
      })}
    </ol>
  );
}

/**
 * What the detector read, round by round, newest first, up to the response
 * open: one folded section per response it returned. Rounds it did not
 * answer are said as gaps, so the list never reads as if nothing happened in
 * them.
 */
export function DetectorReadings({
  responses,
  shown,
  openRounds,
  onToggleRound,
}: {
  /** The responses up to the one open, in round order. */
  responses: DetectionResult[];
  shown: DetectionResult;
  openRounds: Set<number>;
  onToggleRound: (round: number) => void;
}) {
  const newestFirst = [...responses].reverse();
  return (
    <div>
      {newestFirst.map((response, position) => {
        const round = response.decision.round;
        const below = newestFirst[position + 1]?.decision.round ?? 0;
        const open = openRounds.has(round);
        return (
          <div key={round}>
            <section data-round={round}>
              <button
                type="button"
                onClick={() => onToggleRound(round)}
                aria-expanded={open}
                className="ioc-debate-trace-round"
              >
                <ExpandMark open={open} />
                Round {round}
              </button>
              {open ? (
                <div className="ioc-chat-panel mt-3 flex flex-col gap-3">
                  <RoundSummaries response={response} shown={shown} />
                </div>
              ) : null}
            </section>
            {round - below > 1 ? (
              <p className="ioc-faint ioc-reading-gap">
                {round - below === 2
                  ? `Round ${round - 1}`
                  : `Rounds ${below + 1}–${round - 1}`}{" "}
                · no detection response
              </p>
            ) : null}
          </div>
        );
      })}
    </div>
  );
}
