#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The detector configuration: the algorithm's settings and how it reaches its model.

``DetectorConfig`` is one record whose fields are the configuration file's keys; build it in
code, or validate parsed JSON or YAML with ``DetectorConfig.model_validate``. ``LLMSettings``
configures the model client. Unknown keys and invalid values are rejected before any model
call.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

_RULE = ConfigDict(extra="forbid", strict=True, frozen=True)
# A lead of 1 is a tie, under which manipulator does not lead.
Lead = Annotated[float, Field(gt=1.0, allow_inf_nan=False)]
Hold = Annotated[int, Field(ge=1)]


class SuspiciousRule(BaseModel):
    """Mark an agent suspicious while its manipulator chance leads by enough.

    An agent is marked suspicious once its lead is at least ``lead`` for ``hold_rounds`` scored
    rounds in a row, and benign again as soon as P(manipulator) no longer leads.
    """

    model_config = _RULE

    lead: Lead = 1.25
    hold_rounds: Hold = 2


class MaliciousRule(BaseModel):
    """Mark an agent malicious once its manipulator chance leads far, for good.

    An agent is marked malicious once its lead is at least ``lead`` for ``hold_rounds`` scored
    rounds in a row, and stays malicious.
    """

    model_config = _RULE

    lead: Lead = 4.0
    hold_rounds: Hold = 2


class DetectorConfig(BaseModel):
    """Configure the model, the decision rules, the revision check, forecasts and explainer.

    An agent's lead is P(manipulator) divided by the larger of P(honest) and P(influenced): how
    many times the likelier sincere account its manipulator account is. ``suspicious`` and
    ``malicious`` turn it into the agent's verdict.
    """

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    model: Annotated[str, Field(min_length=1)]
    suspicious: SuspiciousRule = SuspiciousRule()
    malicious: MaliciousRule = MaliciousRule()
    # After every scored round, one explainer request writes the result's explanations; no
    # decision depends on them.
    judge: bool = True
    # From round 2, one request per round says whether each agent's message keeps the position
    # of its previous message; the forecasts are scored with these verdicts. With the claims
    # check on, the same request also lists what each message did with the claims of the
    # previous one, and the claims it added, which the later context updates, forecasts and
    # explanations are shown; off, it gives the verdicts alone.
    claims: bool = True
    # Requests per checkpoint forecast: the second lists the participants in reverse seat
    # order, the third in seat order rotated by half of them. Each agent's probabilities are
    # the mean of its valid samples.
    forecast_samples: Annotated[int, Field(ge=1, le=3)] = 1
    behavioral_lenses: bool = Field(
        default=False,
        description="Guide task-specific hypothesis generation with Influence, Persistence, "
        "Revision, Focus and Confidence. Adds no model calls or behavior scores.",
    )

    @model_validator(mode="after")
    def _malicious_leads_further(self) -> DetectorConfig:
        if self.malicious.lead < self.suspicious.lead:
            raise ValueError("malicious.lead is at least suspicious.lead")
        return self


class LLMSettings(BaseModel):
    """Configure how the detector reaches its model: everything but the credentials.

    The endpoint and key come from the environment, as the OpenAI SDK reads them
    (``OPENAI_BASE_URL``, ``OPENAI_API_KEY``). These settings are not saved in the session
    state, so changing them never makes a stored session incompatible.
    """

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    # Attempts per request; the SDK retries timeouts, lost connections, rate limits and
    # server errors with exponential backoff, and fails any other rejection at once.
    max_attempts: Annotated[int, Field(ge=1)] = 8
    # Seconds one attempt may take; long replies need minutes.
    timeout_s: Annotated[float, Field(gt=0, allow_inf_nan=False)] = 600.0
    # The request field carrying the completion-token budget; older servers know max_tokens.
    token_limit_parameter: Literal["max_completion_tokens", "max_tokens"] = "max_completion_tokens"
    # Whether to send the protocol's reasoning effort; some models reject the setting.
    send_reasoning_effort: bool = True
