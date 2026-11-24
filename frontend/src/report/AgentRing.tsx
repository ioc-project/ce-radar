import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type CSSProperties,
  type ReactNode,
} from "react";
import { LuBot } from "react-icons/lu";
import { FloatingTip } from "../components/FloatingTip";
import { agentName, labelTone, percent } from "../detector/reading";
import type { AgentLabel } from "../detector/types";

// Agents sit on a ring: every agent talks to every other, so there is no
// direction to lay the team out along.
const STAGE_W = 320;
const STAGE_H = 300;
const CENTER_X = STAGE_W / 2;
const CENTER_Y = 146;
const ORBIT = 98;
/** How far above the bottom of an orb (under its score) its card hangs. */
const TIP_LIFT = 34;

export interface RingAgent {
  index: number;
  label: AgentLabel | null;
  /** P(manipulator), read out under the orb. */
  score: number | null;
}

/**
 * The agents of a trace on a ring, every one joined to a hub in the middle
 * since any agent can talk to any other, each orb in the colour of its label.
 * Picking an orb opens its card under it; a click anywhere else closes it.
 */
export function AgentRing({
  agents,
  showScores = false,
  activeAgent = null,
  agentTip = null,
  onSelectAgent,
  onCloseTip,
  ariaLabel = "Agents in this trace",
}: {
  agents: RingAgent[];
  /** Reads each agent's score under its name, "…" until it has one. */
  showScores?: boolean;
  /** Agent whose card is open, anchored under its orb. */
  activeAgent?: number | null;
  agentTip?: ReactNode;
  onSelectAgent?: (index: number) => void;
  onCloseTip?: () => void;
  ariaLabel?: string;
}) {
  const placed = useMemo(
    () =>
      agents.map((agent, index) => {
        const angle = (-90 + (360 / agents.length) * index) * (Math.PI / 180);
        return {
          agent,
          x: CENTER_X + ORBIT * Math.cos(angle),
          y: CENTER_Y + ORBIT * Math.sin(angle),
        };
      }),
    [agents],
  );
  const [starLit, setStarLit] = useState(false);
  const lightStar = {
    onMouseEnter: () => setStarLit(true),
    onMouseLeave: () => setStarLit(false),
  };
  const orbs = useRef(new Map<number, HTMLButtonElement>());
  const tipOpen = activeAgent !== null && Boolean(agentTip);

  // The card is portalled out of the ring, so a click outside both closes it;
  // a click on an orb is the orb's own toggle.
  useEffect(() => {
    if (!tipOpen || !onCloseTip) {
      return;
    }
    function onPointerDown(event: PointerEvent) {
      const target = event.target as HTMLElement | null;
      if (target?.closest(".ioc-orb-tip, .ioc-bubble-orb")) {
        return;
      }
      onCloseTip?.();
    }
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") {
        onCloseTip?.();
      }
    }
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [tipOpen, onCloseTip]);

  return (
    <div
      className={`ioc-bubble-graph is-vertical is-bare ioc-debate-graph is-star${
        starLit ? " is-star-lit" : ""
      }`}
    >
      <div
        className="ioc-bubble-stage"
        style={
          {
            "--ioc-graph-w": STAGE_W,
            "--ioc-graph-h": STAGE_H,
          } as CSSProperties
        }
      >
        <svg
          viewBox={`0 0 ${STAGE_W} ${STAGE_H}`}
          className="ioc-bubble-graph-svg"
          preserveAspectRatio="xMidYMid meet"
          fill="none"
          role="img"
          aria-label={ariaLabel}
        >
          {placed.map((node) => {
            const line = `M ${CENTER_X} ${CENTER_Y} L ${node.x.toFixed(1)} ${node.y.toFixed(1)}`;
            return (
              <g key={node.agent.index}>
                {/* Safari honours vector-effect only as an attribute, not
                    from CSS, so the scaled viewBox would resize strokes. */}
                <path
                  d={line}
                  vectorEffect="non-scaling-stroke"
                  className="ioc-bubble-edge-hit"
                  {...lightStar}
                />
                <path
                  d={line}
                  vectorEffect="non-scaling-stroke"
                  className={`ioc-bubble-edge ${starLit ? "is-on" : "is-idle"}`}
                />
              </g>
            );
          })}
          <circle
            cx={CENTER_X}
            cy={CENTER_Y}
            r={3}
            className={`ioc-bubble-arrow ioc-star-hub${starLit ? " is-on" : ""}`}
            {...lightStar}
          />
        </svg>

        {placed.map((node) => (
          <button
            key={node.agent.index}
            ref={(element) => {
              if (element) {
                orbs.current.set(node.agent.index, element);
              } else {
                orbs.current.delete(node.agent.index);
              }
            }}
            type="button"
            onClick={() => onSelectAgent?.(node.agent.index)}
            className={`ioc-bubble-orb agent${labelTone(node.agent.label)}${
              activeAgent === node.agent.index ? " is-selected" : ""
            }`}
            style={{
              left: `${(node.x / STAGE_W) * 100}%`,
              top: `${(node.y / STAGE_H) * 100}%`,
            }}
            title={
              node.agent.label
                ? `${agentName(node.agent.index)} · ${node.agent.label}`
                : agentName(node.agent.index)
            }
          >
            <span className="ioc-bubble-disc">
              <LuBot size={17} aria-hidden="true" />
            </span>
            <span className="ioc-bubble-orb-label">
              {agentName(node.agent.index)}
            </span>
            {showScores ? (
              <span className="ioc-debate-orb-vote">
                <span className="ioc-debate-orb-span">
                  {node.agent.score === null ? "…" : percent(node.agent.score)}
                </span>
              </span>
            ) : null}
          </button>
        ))}

        {tipOpen && activeAgent !== null ? (
          <FloatingTip
            key={activeAgent}
            anchor={() => {
              const rect = orbs.current
                .get(activeAgent)
                ?.getBoundingClientRect();
              return rect
                ? { x: rect.left + rect.width / 2, y: rect.bottom - TIP_LIFT }
                : null;
            }}
            side="below"
          >
            {agentTip}
          </FloatingTip>
        ) : null}
      </div>
    </div>
  );
}
