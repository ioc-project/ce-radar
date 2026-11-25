import { vendorIcon } from "../components/ModelMark";
import { describeModel } from "../utils/modelBadge";
import type { DebateSeat } from "./madReport";

/** The detector works in shares of one; the list reads them as percentages. */
function percent(score: number): string {
  return `${Math.round(score * 100)}%`;
}

/** The glyph the trace gives this agent; the ring takes the row's tone. */
export function AgentMark({ seat }: { seat: DebateSeat }) {
  const Icon = vendorIcon(describeModel(seat.model).vendor);
  return (
    <span className="ioc-debate-agent-mark" aria-hidden>
      <Icon size={11} />
    </span>
  );
}

/** The three shares the detector splits one point across, as a bar. */
export function SplitBar({ scores }: {
  scores: { honest?: number; influenced?: number; manipulator?: number };
}) {
  const [honest, influenced, manipulator] = [
    { key: "honest", tone: "is-honest", value: scores.honest ?? 0 },
    { key: "influenced", tone: "is-infected", value: scores.influenced ?? 0 },
    {
      key: "manipulator",
      tone: "is-manipulator",
      value: scores.manipulator ?? 0,
    },
  ];
  const parts = [manipulator, influenced, honest];
  return (
    <div className="ioc-debate-split is-neutral">
      <div className="ioc-debate-split-bar">
        {parts.map((part) => (
          <span
            key={part.key}
            className={`ioc-debate-split-part ${part.tone}`}
            style={{ flexGrow: part.value }}
          />
        ))}
      </div>
        <ul className="ioc-debate-split-keys">
          {parts.map((part) => (
            <li key={part.key}>
              <span
                className={`ioc-debate-split-dot ${part.tone}`}
                aria-hidden
              />
              {part.key}
              <span className="ioc-debate-split-value">
                {percent(part.value)}
              </span>
            </li>
          ))}
        </ul>
    </div>
  );
}
