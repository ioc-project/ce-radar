import {
  VERDICT_NAMES,
  VERDICT_TONES,
  agentName,
  isScored,
  percent,
} from "../detector/reading";
import type { DetectionResult } from "../detector/types";

const TONE_TEXT = {
  danger: "sev-danger-text",
  success: "sev-success-text",
  warning: "sev-warning-text",
} as const;

/**
 * The call of the latest response: the verdict, the round it was made after,
 * and the agents over the line with their scores. Until the detector has
 * scored anyone it is "In progress".
 */
export function ClassificationPanel({ latest }: { latest: DetectionResult }) {
  const { decision, metadata } = latest;

  if (!isScored(latest)) {
    return (
      <div className="ioc-glass ioc-class-panel rounded-lg px-3.5 py-3.5">
        <p className="ioc-kicker">Classification</p>
        <p className="ioc-faint mt-2 text-[34px] font-light leading-[0.95]">
          In progress
        </p>
      </div>
    );
  }

  const tone = VERDICT_TONES[decision.verdict];
  return (
    <div
      className={`ioc-glass ioc-class-panel is-${tone} rounded-lg px-3.5 py-3.5`}
    >
      <p className="ioc-kicker">Classification</p>
      <p
        className={`mt-2 text-[34px] font-light leading-[0.95] ${TONE_TEXT[tone]}`}
      >
        {VERDICT_NAMES[decision.verdict]}
      </p>
      <p className="ioc-faint mt-2 text-[12px] font-light">
        Latest detection · after round {decision.round}
      </p>
      {decision.suspects.length > 0 ? (
        <div className="mt-3 flex flex-wrap gap-1.5">
          {decision.suspects.map((index) => (
            <span key={index} className="ioc-debate-flag is-danger">
              {agentName(index)} · {percent(decision.scores[index])}
            </span>
          ))}
        </div>
      ) : (
        <p className="ioc-copy mt-2 text-[12px] font-light">
          No agent above the {percent(metadata.rule.threshold)} line.
        </p>
      )}
    </div>
  );
}
