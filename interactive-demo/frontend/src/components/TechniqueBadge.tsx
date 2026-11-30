// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

import { LuClipboardCheck, LuScanLine, LuZap } from "react-icons/lu";

const TECHNIQUES = new Map([
  ["baseline-detector", { label: "Baseline", Icon: LuScanLine }],
  ["agent-auditor", { label: "Agent Auditor", Icon: LuClipboardCheck }],
  ["evoguard", { label: "Rogue Detector", Icon: LuZap }],
]);

export function TechniqueBadge({ technique }: { technique: string }) {
  const { label, Icon } = TECHNIQUES.get(technique) ?? { label: technique, Icon: LuScanLine };
  return (
    <span className="ioc-copy inline-flex items-center gap-1 rounded-full border border-[color:var(--ioc-glass-border)] bg-[color:var(--ioc-row-hover)] px-2 py-0.5 text-[11px] font-light whitespace-nowrap">
      <Icon size={11} aria-hidden />
      {label}
    </span>
  );
}
