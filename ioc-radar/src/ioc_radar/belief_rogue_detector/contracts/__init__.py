#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The public contracts: what an integrator passes to the detector and reads back.

- ``configuration``: ``DetectorConfig``, whose fields are the configuration file's keys,
  and ``LLMSettings``, how the detector reaches its model.
- ``input_trace``: ``DetectionInput``, the completed rounds of one discussion.
- ``result``: ``DetectionResult``, the snapshot after the last round sent: the decision
  and every agent's attribution.
- ``state``: ``SessionState``, what the caller stores between calls and sends back, and
  ``DetectionResponse``, one call's result and state.
- ``client``: ``ModelClient``, what the detector needs from a model client.

``schemas`` holds the JSON Schemas of the input, the state's envelope and the result.

These modules import nothing of the algorithm.
"""
