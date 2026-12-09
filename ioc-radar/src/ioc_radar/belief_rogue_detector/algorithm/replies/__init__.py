#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Reply schemas for task analysis, hypothesis generation and forecasting.

The other streaming stages define their reply models alongside their validators in
``algorithm.streaming``. For per-agent replies, the requested labels define the JSON Schema.
The validator checks each entry independently when it receives the reply.
"""
