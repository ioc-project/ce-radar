#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The reply models: the exact shape in which each LLM stage must reply.

Each module defines one stage's reply as ``Reply`` models, and the strict JSON schema built
from them that the stage sends as its ``response_schema``. A model checks only the shape:
the fields, their types, the allowed values and the number ranges. What a reply says is
checked by its stage's validator.

- ``reference``: ``ReferenceReply`` and ``REFERENCE_SCHEMA``.
- ``hypotheses``: ``HypothesesReply`` and ``HYPOTHESES_SCHEMA``.
- ``revision``: ``RevisionReply``, each agent's ``RevisionEntry``, and ``revision_schema``.
- ``claims``: ``ClaimsReply``, each agent's ``ClaimsEntry``, and ``claims_schema``.
- ``contexts``: ``ContextReply``, each agent's ``ContextRecord`` under every account, and
  ``context_schema``.
- ``forecast``: ``ForecastReply``, each agent's ``ForecastEntry``, and ``forecast_schema``.
- ``explanation``: ``ExplainerReply``, each agent's ``AgentExplanation``, and
  ``explainer_schema``.

A per-agent reply holds one entry under each asked agent's label, so its schema is built
for the request's agents. Its model reads any labels and keeps the entries unparsed; the
validator parses each with the reply's ``entry`` model, so a malformed entry fails only its
agent, and checks the labels.
"""
