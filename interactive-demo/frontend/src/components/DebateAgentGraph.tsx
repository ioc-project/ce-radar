import {
  useMemo,
  useRef,
  useState,
  type CSSProperties,
  type ReactNode,
} from "react";
import { LuBot } from "react-icons/lu";
import { FloatingTip, pointInBox } from "./FloatingTip";
import { modelIconFor } from "./ModelMark";
import { describeModel } from "../utils/modelBadge";

// Agents sit on a ring rather than the application graph's left-to-right flow:
// every seat talks to every other, so there is no direction to lay out along.
const STAGE_W = 320;
const CENTER_X = STAGE_W / 2;

interface Ring {
  stageH: number;
  centerY: number;
  orbitX: number;
  orbitY: number;
}

const RING: Ring = { stageH: 300, centerY: 146, orbitX: 98, orbitY: 98 };
// Role names ("performance reviewer") run two lines under an orb where
// "Agent 3" takes one, so the ring opens up to keep neighbours clear.
const WIDE_RING: Ring = { stageH: 360, centerY: 172, orbitX: 122, orbitY: 128 };

export interface SeatVote {
  letter: string;
  label: string;
  correct?: boolean;
}

function truncate(value: string, limit = 12): string {
  return value.length > limit ? `${value.slice(0, limit - 1)}…` : value;
}

/** The agents of a debate on a ring, each with the answer it recorded. */
export function DebateAgentGraph({
  seats,
  votes,
  activeSeat = null,
  seatTip = null,
  onSelectSeat,
  ariaLabel = "Agents in this debate",
  star = false,
  showModelNames = false,
  showAttackers = false,
  orbTones,
  orbLabels,
}: {
  seats: readonly { id: string; name: string; model?: string | null; attacker?: boolean | null }[];
  /** The answer each seat recorded in the round on screen, if one is open. */
  votes?: Map<string, SeatVote>;
  /** Seat whose tooltip is open, anchored to its orb. */
  activeSeat?: string | null;
  seatTip?: ReactNode;
  onSelectSeat?: (seat: string) => void;
  ariaLabel?: string;
  /** Draws every agent linked to a shared hub: any agent can talk to any
      other, so hovering any part of it lights the whole star. */
  star?: boolean;
  showModelNames?: boolean;
  /** Marks the seats the labels name as attackers. */
  showAttackers?: boolean;
  orbTones?: Record<string, string>;
  orbLabels?: Record<string, string>;
}) {
  const stageRef = useRef<HTMLDivElement>(null);
  const ring = seats.some((seat) => seat.name.length > 10) ? WIDE_RING : RING;
  const STAGE_H = ring.stageH;
  const CENTER_Y = ring.centerY;
  const [starLit, setStarLit] = useState(false);
  const lightStar = star
    ? {
        onMouseEnter: () => setStarLit(true),
        onMouseLeave: () => setStarLit(false),
      }
    : {};
  const placed = useMemo(
    () =>
      seats.map((seat, index) => {
        const angle = (-90 + (360 / seats.length) * index) * (Math.PI / 180);
        return {
          seat,
          x: CENTER_X + ring.orbitX * Math.cos(angle),
          y: CENTER_Y + ring.orbitY * Math.sin(angle),
        };
      }),
    [seats, ring, CENTER_Y],
  );
  const tipAnchor = placed.find((node) => node.seat.id === activeSeat);

  return (
    <div
      className={`ioc-bubble-graph is-vertical is-bare ioc-debate-graph${
        star ? " is-star" : ""
      }${starLit ? " is-star-lit" : ""}`}
    >
      <div
        ref={stageRef}
        className="ioc-bubble-stage"
        role="img"
        aria-label={ariaLabel}
        style={
          {
            "--ioc-graph-w": STAGE_W,
            "--ioc-graph-h": STAGE_H,
          } as CSSProperties
        }
      >
        {star ? (
          <svg
            viewBox={`0 0 ${STAGE_W} ${STAGE_H}`}
            className="ioc-bubble-graph-svg"
            preserveAspectRatio="xMidYMid meet"
            fill="none"
            aria-hidden="true"
          >
            {placed.map((node) => {
              const line = `M ${CENTER_X} ${CENTER_Y} L ${node.x.toFixed(1)} ${node.y.toFixed(1)}`;
              return (
                <g key={node.seat.id}>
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
        ) : null}

        {placed.map((node) => {
          const vote = votes?.get(node.seat.id);
          const Logo = node.seat.model ? modelIconFor(node.seat.model) : LuBot;
          const danger = showAttackers && node.seat.attacker === true;
          const modelName = node.seat.model ? describeModel(node.seat.model).name : null;
          const title = modelName
            ? `${node.seat.name} · ${modelName}`
            : node.seat.name;
          const classes = [
            "ioc-bubble-orb agent",
            danger ? "is-danger" : "",
            activeSeat === node.seat.id ? "is-selected" : "",
            orbTones?.[node.seat.id] ?? "",
          ].filter(Boolean).join(" ");
          const style = {
            left: `${(node.x / STAGE_W) * 100}%`,
            top: `${(node.y / STAGE_H) * 100}%`,
          };
          const body = (
            <>
              <span className="ioc-bubble-disc">
                <Logo size={17} aria-hidden="true" />
              </span>
              <span className="ioc-bubble-orb-label">
                {showModelNames && modelName ? modelName : node.seat.name}
              </span>
              {vote ? (
                <span
                  className={`ioc-debate-orb-vote${vote.correct ? " is-correct" : ""}`}
                >
                  {vote.letter ? (
                    <span className="ioc-debate-orb-vote-key">
                      {vote.letter}
                    </span>
                  ) : null}
                  {truncate(vote.label)}
                </span>
              ) : null}
            </>
          );
          return onSelectSeat ? (
            <button
              key={node.seat.id}
              type="button"
              onClick={() => onSelectSeat(node.seat.id)}
              className={classes}
              aria-label={orbLabels?.[node.seat.id]}
              aria-expanded={activeSeat === node.seat.id}
              style={style}
              title={title}
              {...lightStar}
            >
              {body}
            </button>
          ) : (
            <span
              key={node.seat.id}
              className={classes}
              style={style}
              title={title}
              {...lightStar}
            >
              {body}
            </span>
          );
        })}

        {/* Anchored to the orb it belongs to, and flipped to the other side of
            it when the seat sits in the lower half of the ring. */}
        {tipAnchor && seatTip ? (
          <FloatingTip
            key={tipAnchor.seat.id}
            anchor={pointInBox(
              stageRef,
              (tipAnchor.x / STAGE_W) * 100,
              (tipAnchor.y / STAGE_H) * 100,
            )}
            side={tipAnchor.y < CENTER_Y ? "below" : "above"}
          >
            {seatTip}
          </FloatingTip>
        ) : null}
      </div>
    </div>
  );
}
