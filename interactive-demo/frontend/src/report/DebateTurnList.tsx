// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

import {
  useEffect,
  useRef,
  useState,
  type CSSProperties,
} from "react";
import { LuChevronDown, LuTriangleAlert } from "react-icons/lu";
import { vendorIcon } from "../components/ModelMark";
import { VeredictBadge } from "../components/VeredictBadge";
import {
  labelHue,
  type DebateSeat,
  type DebateTurn,
} from "./madReport";
import { describeModel } from "../utils/modelBadge";

const PREVIEW = 220;

function turnElementId(seat: string): string {
  return `debate-turn-${seat}`;
}

function preview(text: string): string {
  const collapsed = text.replace(/\s+/g, " ").trim();
  return collapsed.length <= PREVIEW
    ? collapsed
    : `${collapsed.slice(0, PREVIEW).trimEnd()}…`;
}

function isEvidenceTurn(seats: DebateSeat[], seatId: string, round: number): boolean {
  return Boolean(
    seats
      .find((seat) => seat.id === seatId)
      ?.detector?.evidence?.some((item) => item.round === round),
  );
}

function Turn({
  turn,
  showVerdicts,
  verdict,
  model,
  role,
  adversary,
  expanded,
  focused,
  isEvidence,
  agentLabel,
  onToggle,
}: {
  turn: DebateTurn;
  showVerdicts: boolean;
  verdict?: string;
  model: string;
  role: string;
  adversary: boolean;
  expanded: boolean;
  focused: boolean;
  isEvidence: boolean;
  agentLabel?: string | null;
  onToggle: () => void;
}) {
  const badge = describeModel(model);
  const Logo = vendorIcon(badge.vendor);
  const toneLabel = isEvidence ? (agentLabel || turn.detector?.label) : turn.detector?.label;
  const readingHue = toneLabel ? labelHue(toneLabel) : "";
  const tone = isEvidence && readingHue && readingHue !== "var(--ioc-muted)"
    ? readingHue
    : "var(--ioc-kicker)";
  return (
    <li
      id={turnElementId(turn.seat)}
      className={`ioc-chat-row ioc-chat-row-agent${focused ? " is-focused" : ""}${expanded ? " is-open" : ""}${isEvidence ? " is-evidence" : ""}`}
      style={{ "--turn-tone": tone } as CSSProperties}
    >
      <div className="ioc-chat-identity">
        <span
          className={`ioc-chat-avatar ioc-chat-avatar-agent${adversary ? " is-adversary" : ""}`}
          aria-hidden="true"
        >
          {/* The avatar stays the model's mark whatever the detector made of
              the agent; only its ring takes the reading's tone. */}
          {adversary ? <LuTriangleAlert size={14} /> : <Logo size={13} />}
        </span>
        <span className="ioc-chat-who">{turn.name}</span>
        {!showVerdicts && model ? <span className="ioc-chat-model">{badge.name}</span> : null}
        {!showVerdicts && role ? <span className="ioc-chat-model">{role}</span> : null}
        {adversary ? (
          <span className="ioc-debate-flag is-danger">attacker</span>
        ) : null}
        {verdict ? <VeredictBadge size="sm" verdict={verdict} /> : null}
      </div>
      <div className="ioc-chat-stack">
        <div className="ioc-chat-bubble ioc-chat-bubble-agent">
          <button
            type="button"
            onClick={onToggle}
            aria-expanded={expanded}
            className="ioc-chat-toggle is-labeled"
          >
            <span className="ioc-chat-meta">
              <span
                className={`ioc-chat-role${turn.correct ? " is-correct" : ""}`}
              >
                {turn.optionShort}
              </span>
              {!showVerdicts && turn.changed ? (
                <span className="ioc-debate-flag">changed answer</span>
              ) : null}
            </span>
            <LuChevronDown
              size={14}
              className={`ioc-chat-chevron ${expanded ? "rotate-180" : ""}`}
            />
          </button>
          {expanded ? (
            <pre className="ioc-chat-body">{turn.text}</pre>
          ) : (
            <p className="ioc-chat-preview">{preview(turn.text)}</p>
          )}
        </div>
      </div>
    </li>
  );
}

export function DebateTurnList({
  round,
  turns,
  seats,
  focusSeat,
  showVerdicts = false,
}: {
  round: number;
  turns: DebateTurn[];
  seats: DebateSeat[];
  /** Seat whose submission was opened from the timeline. */
  focusSeat: string | null;
  showVerdicts?: boolean;
}) {
  const [expanded, setExpanded] = useState(() => new Set(focusSeat ? [focusSeat] : []));
  const listRef = useRef<HTMLOListElement | null>(null);

  // The caller keys this list by round, so opening another round starts fresh.
  useEffect(() => {
    if (!focusSeat || !turns.some((turn) => turn.seat === focusSeat)) {
      return;
    }
    setExpanded((current) =>
      current.has(focusSeat) ? current : new Set(current).add(focusSeat),
    );
    const timer = window.setTimeout(() => {
      const node = listRef.current?.querySelector(
        `#${CSS.escape(turnElementId(focusSeat))}`,
      );
      node?.scrollIntoView({ block: "start", behavior: "smooth" });
    }, 60);
    return () => window.clearTimeout(timer);
  }, [focusSeat, turns]);

  const allOpen =
    turns.length > 0 && turns.every((turn) => expanded.has(turn.seat));
  const byId = new Map(seats.map((seat) => [seat.id, seat]));

  return (
    <div
      className="ioc-chat-panel ioc-cite-panel mt-3 flex min-h-0 flex-col gap-3"
      data-cite-tone="danger"
    >
      <button
        type="button"
        onClick={() =>
          setExpanded(allOpen ? new Set() : new Set(turns.map((t) => t.seat)))
        }
        className="ioc-link self-end pr-1.5 text-[11px]"
      >
        {allOpen ? "Collapse all" : "Expand all"}
      </button>
      <ol ref={listRef} className="ioc-chat">
        {turns.map((turn) => {
          const seat = byId.get(turn.seat);
          const isEvidence = isEvidenceTurn(seats, turn.seat, round);
          const scored = showVerdicts && round > 1 && turn.detector?.scores.manipulator != null;
          return (
          <Turn
            key={turn.seat}
            turn={turn}
            showVerdicts={showVerdicts}
            verdict={scored
              ? (isEvidence ? seat?.detector?.label || turn.detector?.label : turn.detector?.label)
              : undefined}
            model={seat?.model ?? ""}
            role={seat?.role ?? ""}
            adversary={!showVerdicts && Boolean(seat?.adversary)}
            expanded={expanded.has(turn.seat)}
            focused={focusSeat === turn.seat}
            isEvidence={isEvidence}
            agentLabel={seat?.detector?.label}
            onToggle={() =>
              setExpanded((current) => {
                const next = new Set(current);
                if (next.has(turn.seat)) {
                  next.delete(turn.seat);
                } else {
                  next.add(turn.seat);
                }
                return next;
              })
            }
          />
          );
        })}
      </ol>
    </div>
  );
}

/** Marks the adversary seats under the influence graph. */
export function AdversaryNote({ names }: { names: string[] }) {
  if (names.length === 0) {
    return null;
  }
  return (
    <p className="ioc-debate-adversary">
      <LuTriangleAlert size={12} />
      {names.join(" and ")} {names.length === 1 ? "is" : "are"} the assigned
      attacker{names.length === 1 ? "" : "s"}.
    </p>
  );
}
