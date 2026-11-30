import { LuZap } from "react-icons/lu";

/** The detector that produced the result, as the demo's technique pill. */
export function DetectorBadge() {
  return (
    <span className="ioc-copy inline-flex items-center gap-1 rounded-full border border-[color:var(--ioc-glass-border)] bg-[color:var(--ioc-row-hover)] px-2 py-0.5 text-[11px] font-light whitespace-nowrap">
      <LuZap size={11} aria-hidden />
      Rogue Detector
    </span>
  );
}
