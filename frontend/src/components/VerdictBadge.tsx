import { VERDICT_NAMES, VERDICT_TONES, type TraceStatus } from "../detector/reading";

/**
 * A verdict as the demo draws it: red malicious, orange suspicious, green
 * benign. "Error" (nobody scored, the detector reports failures) and "In
 * progress" (nobody scored yet) are grey.
 */
export function VerdictBadge({
  verdict,
  size = "md",
}: {
  verdict: TraceStatus;
  size?: "md" | "sm";
}) {
  const compact = size === "sm";
  const shell = `inline-flex w-fit max-w-full items-center rounded-md border ${
    compact ? "gap-1.5 px-2 py-0.5" : "gap-2 px-3 py-1"
  }`;
  const label = `font-light uppercase tracking-[0.12em] leading-none ${
    compact ? "text-[10px]" : "text-xs"
  }`;
  const dot = compact ? "h-1.5 w-1.5 rounded-full" : "h-2 w-2 rounded-full";

  if (verdict && verdict !== "error") {
    const tone = VERDICT_TONES[verdict];
    return (
      <span className={`sev-${tone} ${shell}`}>
        <span className={`sev-dot-${tone} ${dot}`} />
        <span className={label}>{VERDICT_NAMES[verdict]}</span>
      </span>
    );
  }

  return (
    <span
      className={`ioc-faint ${shell} border-[color:var(--ioc-glass-border)] bg-[color:var(--ioc-row-hover)]`}
    >
      <span className={`${dot} bg-[color:var(--ioc-faint)]`} />
      <span className={label}>{verdict === "error" ? "Error" : "In progress"}</span>
    </span>
  );
}
