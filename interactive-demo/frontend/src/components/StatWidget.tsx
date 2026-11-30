// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

import { useId, type ReactNode } from "react";
import { LuArrowUpRight } from "react-icons/lu";

export type WidgetTone = "default" | "danger" | "warning" | "success";

export interface WidgetSegment {
  label: string;
  value: number;
  tone?: WidgetTone;
}

export function valueClass(tone: WidgetTone, value: number): string {
  return tone !== "default" && value > 0 ? `sev-${tone}-text` : "ioc-fg";
}

export function segmentStroke(tone?: WidgetTone): string {
  return tone && tone !== "default"
    ? `var(--sev-${tone})`
    : "color-mix(in srgb, var(--ioc-kicker) 55%, var(--ioc-text))";
}

function segmentStops(tone?: WidgetTone): { from: string; mid: string; to: string } {
  if (tone && tone !== "default") {
    const color = segmentStroke(tone);
    return {
      from: `color-mix(in srgb, ${color} 45%, white)`,
      mid: color,
      to: `color-mix(in srgb, ${color} 72%, var(--ioc-bg))`,
    };
  }
  return {
    from: "color-mix(in srgb, var(--ioc-kicker) 70%, white)",
    mid: "var(--ioc-kicker)",
    to: "color-mix(in srgb, var(--ioc-kicker) 55%, var(--ioc-bg))",
  };
}

export function SegmentDonut({
  segments,
  size = 80,
}: {
  segments: WidgetSegment[];
  size?: number;
}) {
  const uid = useId().replace(/:/g, "");
  const stroke = Math.max(8, Math.round(size * 0.1125));
  const radius = Math.max(22, Math.round(size * 0.3375));
  const circumference = 2 * Math.PI * radius;
  const total = segments.reduce(
    (sum, segment) => sum + Math.max(0, segment.value),
    0,
  );
  const dominant =
    segments.reduce<WidgetSegment | null>((best, segment) => {
      if (segment.value <= 0) {
        return best;
      }
      if (!best || segment.value > best.value) {
        return segment;
      }
      return best;
    }, null)?.tone ?? "default";
  let drawn = 0;
  const tones: WidgetTone[] = ["danger", "warning", "success", "default"];

  return (
    <span
      className={`ioc-stat-donut is-${dominant}`}
      style={{ width: size, height: size }}
    >
      <svg
        width={size}
        height={size}
        viewBox={`0 0 ${size} ${size}`}
        className="ioc-stat-donut-svg"
        aria-hidden="true"
      >
        <defs>
          <radialGradient id={`${uid}-wash`} cx="50%" cy="42%" r="58%">
            <stop
              offset="0%"
              stopColor={segmentStroke(dominant)}
              stopOpacity="0.22"
            />
            <stop
              offset="70%"
              stopColor={segmentStroke(dominant)}
              stopOpacity="0.05"
            />
            <stop offset="100%" stopColor="transparent" stopOpacity="0" />
          </radialGradient>
          {tones.map((tone) => {
            const stops = segmentStops(tone);
            return (
              <linearGradient
                key={tone}
                id={`${uid}-${tone}`}
                x1="18%"
                y1="8%"
                x2="86%"
                y2="92%"
              >
                <stop offset="0%" stopColor={stops.from} />
                <stop offset="48%" stopColor={stops.mid} />
                <stop offset="100%" stopColor={stops.to} />
              </linearGradient>
            );
          })}
          <filter
            id={`${uid}-glow`}
            x="-50%"
            y="-50%"
            width="200%"
            height="200%"
          >
            <feGaussianBlur
              in="SourceGraphic"
              stdDeviation="1.7"
              result="blur"
            />
            <feColorMatrix
              in="blur"
              type="matrix"
              values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  0 0 0 0.9 0"
              result="glow"
            />
            <feMerge>
              <feMergeNode in="glow" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius - stroke / 2}
          fill={`url(#${uid}-wash)`}
        />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke="color-mix(in srgb, var(--ioc-kicker) 18%, var(--ioc-glass-border))"
          strokeWidth={stroke}
        />
        {total > 0
          ? segments.map((segment) => {
              if (segment.value <= 0) {
                return null;
              }
              const length = (segment.value / total) * circumference;
              const gap = Math.min(2.2, length * 0.08);
              const dash = Math.max(length - gap, 0.8);
              const dashoffset = circumference * 0.25 - drawn;
              drawn += length;
              const tone = segment.tone ?? "default";
              return (
                <circle
                  key={segment.label}
                  cx={size / 2}
                  cy={size / 2}
                  r={radius}
                  fill="none"
                  stroke={`url(#${uid}-${tone})`}
                  strokeWidth={stroke}
                  strokeLinecap="butt"
                  strokeDasharray={`${dash} ${circumference - dash}`}
                  strokeDashoffset={dashoffset}
                  filter={`url(#${uid}-glow)`}
                />
              );
            })
          : null}
      </svg>
    </span>
  );
}

export function StatCounter({
  label,
  value,
  tone = "default",
  size = "md",
  description,
}: {
  label: string;
  value: number;
  tone?: WidgetTone;
  size?: "sm" | "md";
  /** Shown on hover or focus. Omit for counters that need no explanation. */
  description?: ReactNode;
}) {
  const numberClass = size === "sm" ? "text-[22px]" : "text-[28px]";

  const body = (
    <>
      <p className="ioc-kicker">{label}</p>
      <p
        className={`mt-auto pt-2 font-light tabular-nums leading-none ${numberClass} ${valueClass(tone, value)}`}
      >
        {value}
      </p>
    </>
  );

  // Full height with the value pushed to the bottom, so numbers stay on one
  // line across a row even when a longer label wraps onto two.
  if (!description) {
    return <div className="flex h-full flex-col">{body}</div>;
  }

  return (
    // Focusable so the explanation is reachable without a pointer. It stays a
    // plain div rather than a button, since the surrounding card owns the click.
    <div
      className="group relative z-0 flex h-full flex-col hover:z-10 focus-visible:z-10"
      tabIndex={0}
      aria-label={`${label}: ${value}`}
    >
      {body}
      <div
        role="tooltip"
        className="ioc-tooltip pointer-events-none invisible absolute right-0 top-full z-30 mt-2 w-max max-w-[min(15rem,calc(100vw-2rem))] opacity-0 transition-opacity group-hover:visible group-hover:opacity-100 group-focus-visible:visible group-focus-visible:opacity-100"
      >
        <p className="ioc-copy text-[12px] font-light leading-5">
          {description}
        </p>
      </div>
    </div>
  );
}

export function StatWidget({
  label,
  value,
  formattedValue,
  description,
  segments = [],
  tone = "default",
  chart = false,
  onClick,
}: {
  label: string;
  value: number;
  formattedValue?: string;
  description: ReactNode;
  segments?: WidgetSegment[];
  tone?: WidgetTone;
  chart?: boolean;
  onClick?: () => void;
}) {
  const showChart = chart && segments.length > 0;
  // Without a handler the widget is a read-out, so it drops the pointer cursor,
  // the cyan hover and the open affordance.
  const clickable = Boolean(onClick);
  const Tag = clickable ? "button" : "div";
  const displayValue = formattedValue ?? value;

  return (
    <Tag
      type={clickable ? "button" : undefined}
      onClick={onClick}
      aria-label={
        clickable
          ? `${label}: ${displayValue}. ${typeof description === "string" ? description : ""} Click to open.`
          : undefined
      }
      className={`group relative z-0 ioc-glass w-full rounded-xl px-4 py-4 text-left transition-[border-color,box-shadow] ${
        clickable
          ? "cursor-pointer hover:z-10 hover:border-[color:var(--ioc-kicker)] hover:shadow-[0_0_28px_rgba(4,164,202,0.16)] focus-visible:z-10 focus-visible:border-[color:var(--ioc-kicker)]"
          : "hover:z-10"
      }`}
    >
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="ioc-kicker inline-flex items-center gap-1">
            {label}
            {clickable ? (
              <LuArrowUpRight
                size={12}
                className="text-[color:var(--ioc-faint)] transition-colors group-hover:text-[color:var(--ioc-kicker)] group-focus-visible:text-[color:var(--ioc-kicker)]"
                aria-hidden="true"
              />
            ) : null}
          </p>
          <p
            className={`mt-2 font-light tabular-nums leading-none text-[28px] ${valueClass(tone, value)}`}
          >
            {displayValue}
          </p>
        </div>
        {showChart ? <SegmentDonut segments={segments} /> : null}
      </div>

      {showChart ? (
        <ul aria-label="Investigation verdict counts" className="mt-2 flex flex-wrap gap-x-3 gap-y-1">
          {segments.map((segment) => (
            <li key={segment.label} className="ioc-copy flex items-center gap-1.5 whitespace-nowrap text-[11px]">
              <span className="size-2 rounded-full" style={{ background: segmentStroke(segment.tone) }} aria-hidden="true" />
              {segment.label}
              <span className={`tabular-nums ${valueClass(segment.tone ?? "default", segment.value)}`}>{segment.value}</span>
            </li>
          ))}
        </ul>
      ) : null}
      <div
        role="tooltip"
        className="ioc-tooltip pointer-events-none invisible absolute left-0 top-full z-20 mt-2 opacity-0 transition-opacity group-hover:visible group-hover:opacity-100 group-focus-visible:visible group-focus-visible:opacity-100"
      >
        <p className="ioc-copy text-[12px] font-light leading-5">{description}</p>
        {!showChart && segments.length > 0 ? (
          <ul className="mt-3 space-y-1.5">
            {segments.map((segment) => (
              <li
                key={segment.label}
                className="flex items-center justify-between gap-6 text-[12px]"
              >
                <span className="inline-flex items-center gap-2">
                  <span
                    className="h-1.5 w-1.5 rounded-full"
                    style={{ background: segmentStroke(segment.tone) }}
                    aria-hidden="true"
                  />
                  <span className="ioc-copy">{segment.label}</span>
                </span>
                <span
                  className={`tabular-nums ${valueClass(segment.tone ?? "default", segment.value)}`}
                >
                  {segment.value}
                </span>
              </li>
            ))}
          </ul>
        ) : null}
      </div>
    </Tag>
  );
}
