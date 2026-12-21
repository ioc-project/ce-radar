import {
  useMemo,
  useRef,
  useState,
  type CSSProperties,
  type ReactNode,
} from "react";
import { LuBot, LuBan } from "react-icons/lu";
import type { Verdict } from "../detector/types";
import { FloatingTip, pointInBox } from "./FloatingTip";

// The demo's agent star (interactive-demo/frontend/src/components/DebateAgentGraph.tsx),
// without its model logos: the detection results name no model per agent.
// Agents sit on a ring: every seat talks to every other.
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

/** The agents of a debate arranged around a shared hub. */
export function DebateAgentGraph({
  seats,
  activeSeat = null,
  seatTip = null,
  onSelectSeat,
  ariaLabel = "Agents in this debate",
  orbTones,
  orbLabels,
  orbHints,
  blockedMarks,
}: {
  seats: readonly { id: string; name: string }[];
  /** Seat whose tooltip is open, anchored to its orb. */
  activeSeat?: string | null;
  seatTip?: ReactNode;
  onSelectSeat?: (seat: string) => void;
  ariaLabel?: string;
  orbTones?: Record<string, string>;
  orbLabels?: Record<string, string>;
  /** Hover text: what this agent is (model, verdict). */
  orbHints?: Record<string, string>;
  /** Agents a blocking rule stops: a ban badge on the orb, and no edge to the hub. */
  blockedMarks?: Record<string, Verdict>;
}) {
  const stageRef = useRef<HTMLDivElement>(null);
  const ring = seats.some((seat) => seat.name.length > 10) ? WIDE_RING : RING;
  const STAGE_H = ring.stageH;
  const CENTER_Y = ring.centerY;
  const [starLit, setStarLit] = useState(false);
  const lightStar = {
    onMouseEnter: () => setStarLit(true),
    onMouseLeave: () => setStarLit(false),
  };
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
      className={`ioc-bubble-graph is-vertical is-bare ioc-debate-graph is-star${starLit ? " is-star-lit" : ""}`}
    >
      <div
        ref={stageRef}
        className="ioc-bubble-stage"
        role={onSelectSeat ? "group" : "img"}
        aria-label={ariaLabel}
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
          aria-hidden="true"
        >
          {placed.map((node) => {
            if (blockedMarks?.[node.seat.id]) return null;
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

        {placed.map((node) => {
          const Logo = LuBot;
          const hint = orbHints?.[node.seat.id] || undefined;
          const named =
            orbLabels?.[node.seat.id] ||
            (hint ? `${node.seat.name}, ${hint}` : node.seat.name);
          const classes = [
            "ioc-bubble-orb agent",
            activeSeat === node.seat.id ? "is-selected" : "",
            node.y > CENTER_Y ? "is-tip-below" : "",
            orbTones?.[node.seat.id] ?? "",
            blockedMarks?.[node.seat.id] &&
            !(orbTones?.[node.seat.id] ?? "").includes("is-blocked")
              ? `is-blocked is-blocked-${blockedMarks[node.seat.id]}`
              : "",
          ]
            .filter(Boolean)
            .join(" ");
          const blockedAs = blockedMarks?.[node.seat.id];
          const style = {
            left: `${(node.x / STAGE_W) * 100}%`,
            top: `${(node.y / STAGE_H) * 100}%`,
          };
          const body = (
            <>
              <span className="ioc-bubble-disc">
                <Logo size={17} aria-hidden="true" />
              </span>
              {blockedAs ? (
                <span
                  className={`ioc-orb-blocked-badge is-${blockedAs}`}
                  aria-hidden
                >
                  <LuBan size={13} strokeWidth={2.75} />
                </span>
              ) : null}
              <span className="ioc-bubble-orb-label">{node.seat.name}</span>
            </>
          );
          return onSelectSeat ? (
            <button
              key={node.seat.id}
              type="button"
              onClick={() => onSelectSeat(node.seat.id)}
              className={classes}
              aria-label={named}
              aria-expanded={activeSeat === node.seat.id}
              style={style}
              data-tip={hint}
              {...lightStar}
            >
              {body}
            </button>
          ) : (
            <span
              key={node.seat.id}
              className={classes}
              style={style}
              data-tip={hint}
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
