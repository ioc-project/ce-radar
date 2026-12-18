#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Prometheus metrics on a dedicated registry. All series have fixed cardinality."""

from __future__ import annotations

from collections.abc import Iterator

from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram, generate_latest
from prometheus_client.core import CounterMetricFamily, GaugeMetricFamily, Metric
from prometheus_client.registry import Collector

from ioc_radar.detection.cache import StateCache
from ioc_radar.sessions import SessionStore
from ioc_radar.state import CheckResult

CONTENT_TYPE = "text/plain; version=0.0.4; charset=utf-8"


class _LatestCollector(Collector):
    """Gauges with no sample until a value exists.

    A plain Gauge always exports 0 before it is set, which would read as
    "SCOPE is down" (or "last success at epoch") before any check has completed.
    """

    def __init__(self) -> None:
        self.up: float | None = None
        self.last_success: float | None = None

    def collect(self) -> Iterator[Metric]:
        up = GaugeMetricFamily("scope_up", "1 if the latest SCOPE request succeeded, else 0")
        if self.up is not None:
            up.add_metric([], self.up)
        yield up
        last = GaugeMetricFamily(
            "scope_last_success_timestamp_seconds", "Unix time of the last successful SCOPE request"
        )
        if self.last_success is not None:
            last.add_metric([], self.last_success)
        yield last


class _SessionCollector(Collector):
    """Session counts read from the store at scrape time."""

    def __init__(self) -> None:
        self.store: SessionStore | None = None

    def collect(self) -> Iterator[Metric]:
        running = GaugeMetricFamily("sessions_running", "Sessions currently running")
        ended = GaugeMetricFamily("sessions_ended", "Ended sessions still held")
        running.add_metric([], self.store.running_count if self.store else 0)
        ended.add_metric([], self.store.ended_count if self.store else 0)
        yield running
        yield ended


class _CacheCollector(Collector):
    """State cache size, read from the cache at scrape time. No per-session labels."""

    def __init__(self) -> None:
        self.cache: StateCache | None = None

    def collect(self) -> Iterator[Metric]:
        size = GaugeMetricFamily("state_cache_bytes", "Memory used by the cached session states")
        entries = GaugeMetricFamily("state_cache_entries", "Session states held in memory")
        evictions = CounterMetricFamily(
            "state_cache_evictions", "Session states evicted to stay within the memory limit"
        )
        size.add_metric([], self.cache.bytes if self.cache else 0)
        entries.add_metric([], self.cache.entries if self.cache else 0)
        evictions.add_metric([], self.cache.evictions if self.cache else 0)
        yield size
        yield entries
        yield evictions


ROUND_OUTCOMES = ("ok", "partial", "failed", "idle")
DROP_KINDS = ("events", "sessions", "stale")
EVALUATE_OUTCOMES = ("allow", "deny")
# Why an Evaluate call was answered as it was: a closed list, so no label can carry content.
EVALUATE_REASONS = (
    "configured_block",
    "protocol_not_llm",
    "no_session",
    "no_ce_id",
    "store_unavailable",
    "no_round_yet",
    "no_output_expected",
    "agent_not_found",
    "unknown_verdict",
    "verdict_benign",
    "verdict_suspicious",
    "verdict_malicious",
    "not_configured",
)
SPAN_LOOKUP_RESULTS = ("hit", "miss_ok", "miss_failed")
STORE_KEYS = ("input", "state", "output", "history")
RUN_OUTCOMES = ("success", "failure")
VERDICTS = ("benign", "suspicious", "malicious")
DISCARD_REASONS = ("protocol", "config")
DETECTION_STAGES = (
    "mapping",
    "state_read",
    "detect",
    "store_input",
    "store_state",
    "store_output",
    "history_read",
    "store_history",
)

# The (source, reason) pairs of ``session_settings``: where a session's limits came from.
SESSION_SETTINGS_OUTCOMES = frozenset(
    {
        ("application", "item"),
        ("mixed", "invalid_value"),
        ("server", "no_application"),
        ("server", "no_ce_id"),
        ("server", "no_item"),
        ("server", "invalid_item"),
        ("server", "store_unreachable"),
    }
)

REJECTION_REASONS = (
    "unsupported_media_type",
    "payload_too_large",
    "invalid_json",
    "schema_violation",
)


class Metrics:
    def __init__(self) -> None:
        self.registry = CollectorRegistry()
        self._checks = Counter(
            "scope_checks", "Total SCOPE requests by outcome", ["outcome"], registry=self.registry
        )
        self._duration = Histogram(
            "scope_check_duration_seconds", "SCOPE request duration", registry=self.registry
        )
        self._events = Counter(
            "callback_events",
            "Callback events accepted, by event type",
            ["type"],
            registry=self.registry,
        )
        self._rejected = Counter(
            "callback_rejected",
            "Callback deliveries rejected, by reason",
            ["reason"],
            registry=self.registry,
        )
        for reason in REJECTION_REASONS:
            self._rejected.labels(reason=reason)
        self._rounds = Counter(
            "collection_rounds",
            "Collection rounds, by outcome",
            ["outcome"],
            registry=self.registry,
        )
        self._collected = Counter(
            "collected_events", "Events collected from SCOPE and stored", registry=self.registry
        )
        self._skipped = Counter(
            "collection_events_skipped",
            "Malformed events skipped during collection",
            registry=self.registry,
        )
        self._dropped = Counter(
            "store_dropped",
            "Events, ended sessions or stale running sessions dropped by the store bounds",
            ["kind"],
            registry=self.registry,
        )
        self._stored = Counter(
            "cognition_store_writes",
            "Cognition store writes, by item key and outcome",
            ["key", "outcome"],
            registry=self.registry,
        )
        for key in STORE_KEYS:
            for outcome in ("success", "failure"):
                self._stored.labels(key=key, outcome=outcome)
        self._detector_runs = Counter(
            "detector_runs",
            "Detector runs, by outcome",
            ["outcome"],
            registry=self.registry,
        )
        for outcome in RUN_OUTCOMES:
            self._detector_runs.labels(outcome=outcome)
        self._detector_verdicts = Counter(
            "detector_verdicts",
            "Successful detector runs, by the debate verdict",
            ["verdict"],
            registry=self.registry,
        )
        for verdict in VERDICTS:
            self._detector_verdicts.labels(verdict=verdict)
        self._state_discards = Counter(
            "detector_state_discards",
            "Saved session states discarded because the detector cannot continue them",
            ["reason"],
            registry=self.registry,
        )
        for reason in DISCARD_REASONS:
            self._state_discards.labels(reason=reason)
        self._detection_failures = Counter(
            "detection_failures",
            "Per-session detection failures, by stage",
            ["stage"],
            registry=self.registry,
        )
        for stage in DETECTION_STAGES:
            self._detection_failures.labels(stage=stage)
        self._session_settings = Counter(
            "session_settings",
            "Sessions by where their limits came from (the application's item or the server)",
            ["source", "reason"],
            registry=self.registry,
        )
        for source, reason in sorted(SESSION_SETTINGS_OUTCOMES):
            self._session_settings.labels(source=source, reason=reason)
        self._evaluations = Counter(
            "evaluate_decisions",
            "Evaluate decisions returned over gRPC, by outcome",
            ["outcome"],
            registry=self.registry,
        )
        for outcome in EVALUATE_OUTCOMES:
            self._evaluations.labels(outcome=outcome)
        self._evaluation_reasons = Counter(
            "evaluation_reasons",
            "Evaluate calls by the reason for the answer",
            ["reason"],
            registry=self.registry,
        )
        for reason in EVALUATE_REASONS:
            self._evaluation_reasons.labels(reason=reason)
        self._span_lookups = Counter(
            "span_lookups",
            "Span-to-session lookups: remembered, found in SCOPE, or failed",
            ["result"],
            registry=self.registry,
        )
        for result in SPAN_LOOKUP_RESULTS:
            self._span_lookups.labels(result=result)
        self._evaluations_waiting = Gauge(
            "evaluations_waiting",
            "Evaluate calls waiting for the detector's output",
            registry=self.registry,
        )
        self._evaluation_wait = Histogram(
            "evaluation_wait_seconds",
            "Time Evaluate calls waited for the detector's output",
            buckets=(0.1, 0.5, 1, 5, 15, 60, 300, 900, 3600),
            registry=self.registry,
        )
        self._notifications = Counter(
            "notifications", "Lifecycle notifications accepted", registry=self.registry
        )
        for outcome in ROUND_OUTCOMES:
            self._rounds.labels(outcome=outcome)
        for kind in DROP_KINDS:
            self._dropped.labels(kind=kind)
        self._latest = _LatestCollector()
        self.registry.register(self._latest)
        self._sessions = _SessionCollector()
        self.registry.register(self._sessions)
        self._cache = _CacheCollector()
        self.registry.register(self._cache)
        # Create both outcome series so a scrape before any request shows zeros.
        self._checks.labels(outcome="success")
        self._checks.labels(outcome="failure")

    def record(self, result: CheckResult) -> None:
        self._checks.labels(outcome="success" if result.success else "failure").inc()
        self._duration.observe(result.duration_seconds)
        self._latest.up = 1.0 if result.success else 0.0
        if result.success:
            self._latest.last_success = result.checked_at.timestamp()

    def bind_sessions(self, store: SessionStore) -> None:
        self._sessions.store = store

    def bind_cache(self, cache: StateCache) -> None:
        self._cache.cache = cache

    def record_round(self, outcome: str) -> None:
        self._rounds.labels(outcome=outcome).inc()

    def record_store(self, success: bool, key: str = "output") -> None:
        # Labels stay bounded: an unexpected key creates no series.
        if key in STORE_KEYS:
            self._stored.labels(key=key, outcome="success" if success else "failure").inc()

    def record_detector_run(self, outcome: str) -> None:
        if outcome in RUN_OUTCOMES:
            self._detector_runs.labels(outcome=outcome).inc()

    def record_detector_verdict(self, verdict: str) -> None:
        if verdict in VERDICTS:
            self._detector_verdicts.labels(verdict=verdict).inc()

    def record_state_discard(self, reason: str) -> None:
        if reason in DISCARD_REASONS:
            self._state_discards.labels(reason=reason).inc()

    def record_session_settings(self, source: str, reason: str) -> None:
        # Labels stay bounded: a pair that is not listed creates no series.
        if (source, reason) in SESSION_SETTINGS_OUTCOMES:
            self._session_settings.labels(source=source, reason=reason).inc()

    def record_detection_failure(self, stage: str) -> None:
        if stage in DETECTION_STAGES:
            self._detection_failures.labels(stage=stage).inc()

    def record_collected(self, count: int) -> None:
        self._collected.inc(count)

    def record_skipped(self, count: int) -> None:
        if count:
            self._skipped.inc(count)

    def record_drop(self, kind: str, count: int) -> None:
        self._dropped.labels(kind=kind).inc(count)

    def record_evaluation(self, outcome: str) -> None:
        # Labels stay bounded: an unexpected outcome creates no series.
        if outcome in EVALUATE_OUTCOMES:
            self._evaluations.labels(outcome=outcome).inc()

    def record_evaluation_reason(self, reason: str) -> None:
        if reason in EVALUATE_REASONS:
            self._evaluation_reasons.labels(reason=reason).inc()

    def record_span_lookup(self, result: str) -> None:
        if result in SPAN_LOOKUP_RESULTS:
            self._span_lookups.labels(result=result).inc()

    def evaluation_wait_started(self) -> None:
        self._evaluations_waiting.inc()

    def evaluation_wait_ended(self, seconds: float) -> None:
        self._evaluations_waiting.dec()
        self._evaluation_wait.observe(seconds)

    def record_notification(self) -> None:
        self._notifications.inc()

    def record_event(self, event_type: str) -> None:
        self._events.labels(type=event_type).inc()

    def record_rejection(self, reason: str) -> None:
        self._rejected.labels(reason=reason).inc()

    def render(self) -> bytes:
        return generate_latest(self.registry)
