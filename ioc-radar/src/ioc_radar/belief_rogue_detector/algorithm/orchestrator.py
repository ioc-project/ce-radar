#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The main executor: run the components in order, one checkpoint at a time.

Per round the order is fixed. From round 2, the revision check compares each agent's message
with its previous one, the forecasts for the new round are scored with its verdicts, and the
explainer explains the conclusion; then the contexts are updated and whether each agent's next
message keeps its position is forecast. ``Orchestrator`` reveals only the new rounds of each
prefix and has the reporter decide on the prefix as a whole; it is what ``Detector.detect``
runs.
"""

from __future__ import annotations

from ioc_radar.belief_rogue_detector.algorithm.components.claims import ClaimsChecker
from ioc_radar.belief_rogue_detector.algorithm.components.contexts.update import ContextUpdater
from ioc_radar.belief_rogue_detector.algorithm.components.explainer.stage import Explainer
from ioc_radar.belief_rogue_detector.algorithm.components.forecaster import Forecaster
from ioc_radar.belief_rogue_detector.algorithm.components.hypothesizer import Hypothesizer
from ioc_radar.belief_rogue_detector.algorithm.components.reference import Reference
from ioc_radar.belief_rogue_detector.algorithm.components.report import Reporter
from ioc_radar.belief_rogue_detector.algorithm.components.revision import RevisionChecker
from ioc_radar.belief_rogue_detector.algorithm.components.scorer import Scorer
from ioc_radar.belief_rogue_detector.algorithm.models import Trace, TraceRun, TrackingBank
from ioc_radar.belief_rogue_detector.contracts.client import ModelClient
from ioc_radar.belief_rogue_detector.contracts.configuration import DetectorConfig
from ioc_radar.belief_rogue_detector.contracts.input_trace import DetectionInput
from ioc_radar.belief_rogue_detector.contracts.result import DetectionResult


class Orchestrator:
    """Run pipeline stages incrementally and decide on each prefix as a whole.

    Reveal each checkpoint's new rounds, then decide each agent's verdict after the prefix's
    last round from its scored rounds so far, under ``config.suspicious`` and
    ``config.malicious``. The result depends only on the prefix, not on how it was sent.
    """

    def __init__(self, config: DetectorConfig, *, client: ModelClient) -> None:
        """Configure incremental pipeline execution and its decision rule.

        Args:
            config: Model, decision rule, forecast samples, and ``claims`` and ``judge``
                switches.
            client: The detector's model client.
        """
        self._config = config
        self._reference = Reference(client, config.model)
        self._hypothesizer = Hypothesizer(client, config.model)
        self._revision = (ClaimsChecker if config.claims else RevisionChecker)(
            client, config.model
        )
        self._scorer = Scorer()
        self._explainer = Explainer(client, config.model)
        self._contexts = ContextUpdater(client, config.model)
        self._forecaster = Forecaster(client, config.model)
        self._reporter = Reporter()

    def advance(
        self, request: DetectionInput, run: TraceRun | None
    ) -> tuple[DetectionResult, TraceRun]:
        """Reveal the request's new rounds and decide on the prefix.

        Args:
            request: Cumulative completed-round input; it extends the rounds ``run``
                observed, which ``session.restore_state`` checks.
            run: The session's run, restored for this request; None to start one.

        Returns:
            The result for the prefix, and the run, advanced in place.
        """
        trace = Trace.from_public(request)
        if run is None:
            run = self.start_run(trace)
        for round_number in range(run.observed + 1, trace.n_rounds + 1):
            view = trace.prefix(round_number)
            self.reveal_round(run, view)
            run.observed, run.prefix_sha256 = round_number, view.source_sha256()
            self.forecast(run, view)
        return self._reporter.run(trace, run), run

    def start_run(self, trace: Trace) -> TraceRun:
        """Start a run: the task-only reference and the behaviour hypotheses, before round 1."""
        return TraceRun(
            config=self._config,
            session_id=trace.session_id,
            reference=self._reference.run(trace),
            models=self._hypothesizer.run(trace),
            tracking=TrackingBank.for_seats(trace.seats),
        )

    def reveal_round(self, run: TraceRun, view: Trace) -> None:
        """Check the new messages against the previous ones, score the forecasts, and explain.

        Nothing runs after round 1, which no message precedes and no forecast targets; the
        explainer runs when it is configured. The revision check is the claims form when the
        claims check is on, and the answer form otherwise.
        """
        if view.n_rounds == 1:
            return
        self._revision.run(view, run)
        self._scorer.run(view, run)
        if run.config.judge:
            run.judgement = self._explainer.run(view, run)

    def forecast(self, run: TraceRun, view: Trace) -> None:
        """Update the contexts after ``view.n_rounds``, then forecast the next positions."""
        context_gaps = self._contexts.run(view, run)
        self._forecaster.run(view, run, context_gaps)
