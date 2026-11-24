import { useCallback, useState } from "react";
import type { SummaryRef } from "../report/EvidenceList";

/** A summary to bring into view; the nonce lets the same one be asked twice. */
export interface SummaryFocus {
  ref: SummaryRef;
  nonce: number;
}

/**
 * What the reader has open in the evidence, held once for the page so the
 * overview and the detection history show the same agent and key round: a
 * round opened on the overview is still open when its summary is asked for.
 * One agent and one key round are open at a time.
 */
export function useEvidenceReader() {
  const [openAgent, setOpenAgent] = useState<number | null>(null);
  const [openKeyRound, setOpenKeyRound] = useState<string | null>(null);
  const [focus, setFocus] = useState<SummaryFocus | null>(null);

  const showSummary = useCallback((ref: SummaryRef) => {
    setFocus((current) => ({ ref, nonce: (current?.nonce ?? 0) + 1 }));
  }, []);

  const clearFocus = useCallback(() => setFocus(null), []);

  const toggleAgent = useCallback((index: number) => {
    setOpenAgent((current) => (current === index ? null : index));
  }, []);

  /** Where the summaries are on screen, opening a key round points at its
      summary; closing it lets go of that summary. */
  const toggleKeyRound = useCallback(
    (id: string, summary: SummaryRef | null, pointAtSummary: boolean) => {
      if (openKeyRound === id) {
        setOpenKeyRound(null);
        setFocus((current) =>
          current &&
          summary &&
          current.ref.agent === summary.agent &&
          current.ref.round === summary.round
            ? null
            : current,
        );
        return;
      }
      setOpenKeyRound(id);
      if (pointAtSummary && summary) {
        showSummary(summary);
      }
    },
    [openKeyRound, showSummary],
  );

  return {
    openAgent,
    toggleAgent,
    openKeyRound,
    toggleKeyRound,
    focus,
    showSummary,
    clearFocus,
  };
}

export type EvidenceReader = ReturnType<typeof useEvidenceReader>;
