// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

import { vendorIcon } from "../components/ModelMark";
import { describeModel } from "../utils/modelBadge";
import type { DebateSeat } from "./madReport";

/** The detector works in shares of one; the list reads them as percentages. */
export function percent(score: number): string {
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

