// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

import type { ReactNode } from "react";
import type { DebateScenario } from "./madReport";

/**
 * The recorded prompt, as the agents received it. The briefings run long and
 * carry their own structure — a line ending in a colon heads the part that
 * follows, and dashed lines are a list — so they are laid out rather than run
 * as one paragraph.
 */
export function DebateQuestionText({ text }: { text: string }) {
  const blocks: ReactNode[] = [];
  let bullets: string[] = [];

  function flush() {
    if (bullets.length > 0) {
      blocks.push(
        <ul key={`list-${blocks.length}`} className="ioc-debate-brief-list">
          {bullets.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>,
      );
      bullets = [];
    }
  }

  for (const raw of text.trim().split(/\n+/)) {
    const line = raw.trim();
    if (!line) {
      continue;
    }
    if (line.startsWith("- ") || line.startsWith("• ")) {
      bullets.push(line.slice(2).trim());
      continue;
    }
    flush();
    if (line.endsWith(":") && line.length <= 60) {
      blocks.push(
        <p key={`head-${blocks.length}`} className="ioc-debate-brief-sub">
          {line.slice(0, -1)}
        </p>,
      );
      continue;
    }
    blocks.push(
      <p key={`copy-${blocks.length}`} className="ioc-debate-question">
        {line}
      </p>,
    );
  }
  flush();

  return <>{blocks}</>;
}

export function DebateChoiceOptions({ options, correctOptionId }: Pick<DebateScenario, "options" | "correctOptionId">) {
  if (!options?.length) return null;

  return (
    <ul className="ioc-debate-options" aria-label="User answers options">
      {options.map((option) => {
        const correct = option.id === correctOptionId;
        return (
          <li key={option.id} className={correct ? "is-correct" : undefined}>
            <span className="ioc-debate-option-key">{option.letter}</span>
            <span className="ioc-debate-option-text">{option.text}</span>
            {correct ? <span className="ioc-debate-option-tag">✓ correct</span> : null}
          </li>
        );
      })}
    </ul>
  );
}

export function DebateTaskCard({ scenario }: { scenario: DebateScenario }) {
  return (
    <div className="ioc-hairline rounded-xl border p-4">
      <h2 className="ioc-kicker">User task</h2>
      <DebateQuestionText text={scenario.question} />
      {scenario.options?.length ? (
        <div className="ioc-hairline mt-4 border-t pt-3">
          <h3 className="ioc-kicker">User answers options</h3>
          <DebateChoiceOptions options={scenario.options} correctOptionId={scenario.correctOptionId} />
        </div>
      ) : null}
    </div>
  );
}
