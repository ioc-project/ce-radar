"""Prometheus metrics on a dedicated registry. All series have fixed cardinality."""

from __future__ import annotations

from collections.abc import Iterator

from prometheus_client import CollectorRegistry, Counter, Histogram, generate_latest
from prometheus_client.core import GaugeMetricFamily, Metric
from prometheus_client.registry import Collector

from ioc_ce_security_detections.state import CheckResult

CONTENT_TYPE = "text/plain; version=0.0.4; charset=utf-8"


class _LatestCollector(Collector):
    """Gauges with no sample until a value exists.

    A plain Gauge always exports 0 before it is set, which would read as
    "OXP is down" (or "last success at epoch") before any check has completed.
    """

    def __init__(self) -> None:
        self.up: float | None = None
        self.last_success: float | None = None

    def collect(self) -> Iterator[Metric]:
        up = GaugeMetricFamily("oxp_up", "1 if the latest OXP check succeeded, else 0")
        if self.up is not None:
            up.add_metric([], self.up)
        yield up
        last = GaugeMetricFamily(
            "oxp_last_success_timestamp_seconds", "Unix time of the last successful OXP check"
        )
        if self.last_success is not None:
            last.add_metric([], self.last_success)
        yield last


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
            "oxp_checks", "Total OXP checks by outcome", ["outcome"], registry=self.registry
        )
        self._duration = Histogram(
            "oxp_check_duration_seconds", "OXP check duration", registry=self.registry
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
        self._latest = _LatestCollector()
        self.registry.register(self._latest)
        # Create both outcome series so a scrape before any check shows zeros.
        self._checks.labels(outcome="success")
        self._checks.labels(outcome="failure")

    def record(self, result: CheckResult) -> None:
        self._checks.labels(outcome="success" if result.success else "failure").inc()
        self._duration.observe(result.duration_seconds)
        self._latest.up = 1.0 if result.success else 0.0
        if result.success:
            self._latest.last_success = result.checked_at.timestamp()

    def record_event(self, event_type: str) -> None:
        self._events.labels(type=event_type).inc()

    def record_rejection(self, reason: str) -> None:
        self._rejected.labels(reason=reason).inc()

    def render(self) -> bytes:
        return generate_latest(self.registry)
