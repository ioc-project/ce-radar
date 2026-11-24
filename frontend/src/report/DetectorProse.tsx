import type { ReactNode } from "react";
import { sentences } from "../detector/reading";

/**
 * The agents and rounds a sentence names: "Reasoner 3", "Reasoners 2",
 * "round 4", "rounds 2 and 3", "rounds 4 to 10", "7 rounds".
 */
const REFERENCE =
  /\bReasoners? \d+\b|\b[Rr]ounds? \d+(?:\s*(?:and|to|,)\s*\d+)*\b|\b\d+ rounds?\b/g;

function marked(sentence: string): ReactNode[] {
  const parts: ReactNode[] = [];
  let cursor = 0;
  for (const match of sentence.matchAll(REFERENCE)) {
    const start = match.index ?? 0;
    if (start > cursor) {
      parts.push(sentence.slice(cursor, start));
    }
    parts.push(
      <span key={start} className="ioc-prose-ref">
        {match[0]}
      </span>,
    );
    cursor = start + match[0].length;
  }
  if (cursor < sentence.length) {
    parts.push(sentence.slice(cursor));
  }
  return parts;
}

/**
 * The detector's own words, one sentence to a line, with the agents and
 * rounds they name picked out so a paragraph can be skimmed by who and when.
 * Quiet is for prose read inside an open card, which does not light up.
 */
export function DetectorProse({
  text,
  quiet = false,
  empty = null,
}: {
  text: string | null | undefined;
  quiet?: boolean;
  /** Said instead when the detector wrote nothing. */
  empty?: ReactNode;
}) {
  const lines = sentences(text);
  return (
    <div className={`ioc-prose${quiet ? " is-quiet" : ""}`}>
      {lines.length > 0
        ? lines.map((line, index) => <p key={index}>{marked(line)}</p>)
        : empty}
    </div>
  );
}
