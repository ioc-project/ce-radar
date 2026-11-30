// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

import { Fragment, type ReactNode } from "react";

export function splitProseSentences(text: string): string[] {
  return text
    .split(/\n+/)
    .flatMap((paragraph) =>
      paragraph
        .split(/(?<=[.!?])\s+(?=[A-Z“"'])/)
        .map((part) => part.trim())
        .filter(Boolean),
    );
}

const VERDICT_MARK =
  /(\b(?:Agent|Reasoner)s? \d+\b|\b[Rr]ounds? \d+(?:\s*(?:and|to|,)\s*\d+)*\b|\b\d+ rounds?\b)/g;

/** Light up agent names and round refs the way the detection mock does. */
export function markVerdictText(text: string): ReactNode {
  return text.split(VERDICT_MARK).map((part, index) => {
    if (!part) return null;
    if (/^(?:Agent|Reasoner)s? \d+$/.test(part)) {
      return <span key={index} className="mk-agent-name">{part}</span>;
    }
    if (/\d/.test(part) && /round/i.test(part)) {
      return <span key={index} className="mk-round-ref">{part}</span>;
    }
    return <Fragment key={index}>{part}</Fragment>;
  });
}

export function SentenceProse({
  text,
  className,
  markVerdict = false,
}: {
  text: string;
  className?: string;
  markVerdict?: boolean;
}) {
  const sentences = splitProseSentences(text);
  if (sentences.length === 0) {
    return null;
  }
  const body = (sentence: string) => (markVerdict ? markVerdictText(sentence) : sentence);
  if (sentences.length === 1) {
    return <p className={className}>{body(sentences[0])}</p>;
  }
  return (
    <div>
      {sentences.map((sentence, index) => (
        <p
          key={`${index}-${sentence.slice(0, 32)}`}
          className={index === 0 ? className : [className, "mt-3"].filter(Boolean).join(" ")}
        >
          {body(sentence)}
        </p>
      ))}
    </div>
  );
}
