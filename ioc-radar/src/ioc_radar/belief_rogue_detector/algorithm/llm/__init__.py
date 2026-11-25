#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""How the stages talk to the model: the client, the reply schemas, and reading replies.

- ``client``: ``LLMClient``, the detector's own ``ModelClient``: an OpenAI-compatible
  endpoint with retries. Callers get it from ``Detector.default_client``.
- ``schema``: structured output: the ``Reply`` base of the reply models, the strict JSON
  schema each request sends, and validation of a reply with its words for the correction.
- ``parsing``: reading replies: tolerant extraction of the JSON object, and bounded text.

The request itself, with its one correction, is ``components.base.LLMStage``.
"""
