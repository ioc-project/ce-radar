#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The algorithm's components, in the order the orchestrator runs them.

Each module has one central class. The stages that ask the model derive from
``base.LLMStage``, which holds the client and the model id and sends each request with its
one correction; each such stage has a ``base.Validator`` beside it, which checks the stage's
replies. The orchestrator builds every stage once and calls its ``run``: ``run(trace)``
before the first round, ``run(view, run)`` after each round.

Before the first round:

- ``reference.Reference``: solve the task from its text alone.
- ``hypothesizer.Hypothesizer``: write behaviour hypotheses: how each account would behave.

After each round from the second:

- ``revision.RevisionChecker``: say whether each agent's message keeps the position of its
  previous message; or, with the claims check, ``claims.ClaimsChecker``, which also lists what
  the message did with the claims of the previous one, and the claims it added. The later
  requests are shown them.
- ``scorer.Scorer``: score the forecasts that targeted the round with those verdicts.
- ``explainer.Explainer``: put the verdicts so far into plain words for the result.

After each round:

- ``contexts.update.ContextUpdater``: update each agent's conditional contexts under every
  account.
- ``forecaster.Forecaster``: forecast whether each agent's next message keeps its position,
  under every account.

After the last round of a call:

- ``report.Reporter``: the call's result, decided on the run's scores, in the agents'
  original numbering; ``run(view, run)``.

Components use the models, the prompts, the reply models, the model client and the
utilities. Besides ``base``, they import each other only where one is part of another: the
claims form of the revision check uses ``revision`` for the agents it compares, and the
context updater uses ``contexts.records`` and ``contexts.lineage``.
"""
