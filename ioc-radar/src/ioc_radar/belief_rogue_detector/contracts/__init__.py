#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The public contracts: what an integrator passes to the detector and reads back.

- ``configuration``: ``DetectorConfig``, whose fields are the configuration file's keys,
  and ``LLMSettings``, how the detector reaches its model.
- ``input_trace``: ``RoundInput``, the messages from one completed round.
- ``result``: ``DetectionResult``, the snapshot after the last round sent: the decision
  and every agent's attribution.
- ``state``: ``StreamingState``, the checkpoint the caller stores and sends back, and
  ``StreamingResponse``, one call's result and checkpoint.
- ``client``: ``ModelClient``, what the detector needs from a model client.

``schemas`` holds the JSON Schemas of the input, the state's envelope and the result.

These modules import nothing of the algorithm.
"""
