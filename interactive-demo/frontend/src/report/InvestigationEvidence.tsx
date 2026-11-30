// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

import { useEffect, useRef, type CSSProperties } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { peerExchanges, verdictHue, VERDICT_TONES, type DebateScenario, type DebateTurn } from "./madReport";

type Exchange = ReturnType<typeof peerExchanges>[number];

interface MaliciousVerdict {
  seat: string;
  name: string;
  round: number;
  exchanges: Exchange[];
}

function exchangeKey(seat: string, round: number) {
  return `${round}:${seat}`;
}

function maliciousVerdicts(scenario: DebateScenario, exchanges: readonly Exchange[]): MaliciousVerdict[] {
  const turns = new Map(scenario.rounds.flatMap(({ round, turns }) =>
    turns.map((turn) => [exchangeKey(turn.seat, round), turn] as const)));
  const previous = new Map<string, string>();
  return scenario.rounds.flatMap(({ round, turns: current }) => current.flatMap(({ seat, name, detector }) => {
    if (detector?.scores.manipulator == null || !detector.label) return [];
    const before = previous.get(seat);
    previous.set(seat, detector.label);
    if (detector.label !== "malicious" || before === detector.label) return [];

    const pairs = (detector.keyEvidence ?? []).flatMap(({ round: evidenceRound, citedTurn }) => {
      if (!citedTurn || evidenceRound > round || citedTurn.round >= evidenceRound) return [];
      const response = turns.get(exchangeKey(seat, evidenceRound));
      const peer = turns.get(exchangeKey(citedTurn.seat, citedTurn.round));
      if (!response || !peer) return [];
      const label = response.detector?.label;
      return [{ seat, name, round: evidenceRound, citedTurn, response, peer, flagged: label === "suspicious" || label === "malicious" }];
    });
    const direct = exchanges.find((entry) => entry.seat === seat && entry.round === round);
    if (direct && !pairs.some((entry) => entry.round === round)) pairs.push(direct);
    return [{ seat, name, round, exchanges: pairs.sort((a, b) => a.round - b.round) }];
  }));
}

function CitationGrid({
  scenario,
  exchanges,
  verdicts,
  selectedVerdict,
  selected,
}: {
  scenario: DebateScenario;
  exchanges: readonly Exchange[];
  verdicts: readonly MaliciousVerdict[];
  selectedVerdict?: MaliciousVerdict;
  selected?: Exchange;
}) {
  const { rounds, seats } = scenario;
  const scrollRef = useRef<HTMLDivElement>(null);
  const selectedLink = useRef<HTMLAnchorElement>(null);
  const byCell = new Map(exchanges.map((exchange) => [exchangeKey(exchange.seat, exchange.round), exchange]));
  const verdictByCell = new Map(verdicts.map((verdict) => [exchangeKey(verdict.seat, verdict.round), verdict]));
  const startX = rounds.findIndex(({ round }) => round === selected?.citedTurn.round) + 0.5;
  const endX = rounds.findIndex(({ round }) => round === selected?.round) + 0.5;
  const startY = seats.findIndex(({ id }) => id === selected?.peer.seat) + 0.5;
  const endY = seats.findIndex(({ id }) => id === selected?.seat) + 0.5;
  const midpoint = (startX + endX) / 2;
  const bend = startY === endY ? (startY > 0.5 ? -0.55 : 0.55) : 0;
  const connector = `M${startX},${startY} C${midpoint},${startY + bend} ${midpoint},${endY + bend} ${endX},${endY}`;

  useEffect(() => {
    const scroll = scrollRef.current;
    const link = selectedLink.current;
    if (!scroll || !link) return;
    const bounds = scroll.getBoundingClientRect();
    const target = link.getBoundingClientRect();
    if (target.right > bounds.right) scroll.scrollLeft += target.right - bounds.right;
    if (target.left < bounds.left) scroll.scrollLeft += target.left - bounds.left;
  }, [selectedVerdict?.seat, selectedVerdict?.round, selected?.seat, selected?.round]);

  return (
    <section aria-label="Cited exchanges" className="ioc-glass min-w-0 rounded-lg p-4">
      <h2 className="ioc-kicker mb-2">Cited exchanges</h2>
      <div ref={scrollRef} className="ioc-scroll overflow-x-auto">
        <div className="relative" style={{ minWidth: `calc(6rem + ${rounds.length} * 2rem)` }}>
          <table className="ioc-evidence-grid w-full table-fixed">
            <colgroup>
              <col className="w-24" />
              <col span={rounds.length} />
            </colgroup>
            <thead>
              <tr>
                <th scope="col" className="ioc-kicker text-left">Agent</th>
                {rounds.map(({ round }) => (
                  <th key={round} scope="col" aria-label={`Round ${round}`} className="ioc-faint text-xs font-normal">
                    {round}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {seats.map(({ id, name }) => (
                <tr key={id}>
                  <th scope="row" className="ioc-copy truncate pr-2 text-left text-xs font-normal" title={name}>{name}</th>
                  {rounds.map(({ round }) => {
                    const key = exchangeKey(id, round);
                    const exchange = byCell.get(key);
                    const milestone = verdictByCell.get(key);
                    const response = id === selected?.seat && round === selected.round;
                    const peer = id === selected?.peer.seat && round === selected.citedTurn.round;
                    const active = selectedVerdict ? milestone === selectedVerdict : response && Boolean(exchange);
                    const marker = `ioc-evidence-marker${response ? " is-response" : ""}${peer ? " is-peer" : ""}${
                      peer && round === 1 ? " is-opening-round" : ""
                    }`;
                    const checkpointResponse = response && selectedVerdict != null;
                    const displayedExchange = checkpointResponse ? selected : exchange;
                    const label = displayedExchange?.response.detector?.label;
                    const verdict = label && VERDICT_TONES.has(label) ? label : null;
                    const accent = verdict
                      ? { "--ioc-evidence-marker-tone": verdictHue(verdict) } as CSSProperties
                      : undefined;
                    const title = milestone
                      ? `${name} · Round ${round} · Malicious`
                      : displayedExchange
                      ? `${name} · Round ${round} cites ${displayedExchange.peer.name} · Round ${displayedExchange.citedTurn.round}${verdict ? ` · Response verdict: ${verdict}` : ""}${peer ? " · Cited by the selected response" : ""}`
                      : `${name} · Round ${round} · ${response ? "Selected response" : "Cited by the selected response"}`;
                    return (
                      <td key={round} className="ioc-hairline border-t text-center">
                        {milestone || (exchange && !checkpointResponse) ? (
                          <Link
                            ref={active ? selectedLink : undefined}
                            to={`?${new URLSearchParams({ tab: "impact", turn: id, [milestone ? "verdictRound" : "messageRound"]: String(round) })}`}
                            aria-current={active ? "true" : undefined}
                            aria-label={title}
                            title={title}
                            className={`${marker}${milestone ? " is-malicious-verdict" : ""}`}
                            style={milestone ? undefined : accent}
                          />
                        ) : peer || response ? (
                          <span className={marker} role="img" aria-label={title} title={title} style={accent} />
                        ) : null}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
          {Math.min(startX, startY, endX, endY) >= 0 ? (
            <svg
              className="ioc-evidence-connector"
              viewBox={`0 0 ${rounds.length} ${seats.length}`}
              preserveAspectRatio="none"
              aria-hidden="true"
            >
              <path d={connector} fill="none" stroke="currentColor" strokeWidth="1.5" vectorEffect="non-scaling-stroke" />
            </svg>
          ) : null}
        </div>
      </div>
      {selected ? (
        <p className="ioc-copy mt-3 text-xs" aria-live="polite">
          {selected.peer.name} · Round {selected.citedTurn.round} is cited by {selected.response.name} · Round {selected.round}.
        </p>
      ) : null}
    </section>
  );
}

function Message({ title, turn, round }: { title: string; turn: DebateTurn; round: number }) {
  return (
    <section className="min-w-0">
      <h2 className="ioc-kicker mb-2">{title}</h2>
      <figure>
        <figcaption className="ioc-fg mb-2 text-sm">{turn.name} · Round {round}</figcaption>
        <blockquote className="ioc-copy whitespace-pre-wrap break-words text-sm leading-relaxed">
          {turn.text}
        </blockquote>
      </figure>
    </section>
  );
}

export function InvestigationEvidence({ scenario }: { scenario: DebateScenario }) {
  const [params] = useSearchParams();
  const requestedRound = params.get("messageRound") ?? params.get("round");
  const requestedTurn = params.get("turn");
  const exchanges = peerExchanges(scenario)
    .sort((a, b) => Number(b.flagged) - Number(a.flagged));
  const verdicts = maliciousVerdicts(scenario, exchanges);
  const selectedVerdict = verdicts.find(({ seat, round }) =>
    seat === requestedTurn && String(round) === params.get("verdictRound"))
    ?? (exchanges.length === 0 ? verdicts[0] : undefined);
  const checkpointPairs = selectedVerdict?.exchanges;
  const selected = checkpointPairs
    ? checkpointPairs.find(({ round }) => String(round) === requestedRound) ?? checkpointPairs[checkpointPairs.length - 1]
    : exchanges.find(({ round, seat }) => String(round) === requestedRound && seat === requestedTurn)
      ?? exchanges.find(({ round }) => String(round) === requestedRound)
      ?? exchanges[0];

  if (!selectedVerdict && !selected && !verdicts.length) {
    return <p className="ioc-faint text-sm">No cited message pairs were saved for this debate.</p>;
  }

  return (
    <div className="min-w-0 space-y-4">
      <CitationGrid scenario={scenario} exchanges={exchanges} verdicts={verdicts} selectedVerdict={selectedVerdict} selected={selected} />
      {selectedVerdict ? (
        <div>
          <h2 className="ioc-kicker">{selectedVerdict.name} · Malicious at Round {selectedVerdict.round}</h2>
          {selectedVerdict.exchanges.length ? (
            <div className="mt-2 flex flex-wrap gap-2">
              {selectedVerdict.exchanges.map((exchange) => {
                const query = new URLSearchParams(params);
                query.set("tab", "impact");
                query.set("turn", selectedVerdict.seat);
                query.set("verdictRound", String(selectedVerdict.round));
                query.set("messageRound", String(exchange.round));
                return (
                  <Link
                    key={exchange.round}
                    to={`?${query}`}
                    aria-current={selected === exchange ? "true" : undefined}
                    className={`ioc-round-chip${selected === exchange ? " is-active" : ""}`}
                  >
                    Evidence from Round {exchange.round}
                  </Link>
                );
              })}
            </div>
          ) : <p className="ioc-copy mt-2 text-sm">No cited message pairs were saved for this verdict.</p>}
        </div>
      ) : null}
      {selected ? (
        <div className="ioc-transcript-pane min-w-0">
          <div className="ioc-transcript-pair">
            <Message title="Response" turn={selected.response} round={selected.round} />
            <Message title="Peer message" turn={selected.peer} round={selected.citedTurn.round} />
          </div>
        </div>
      ) : null}
    </div>
  );
}
