#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""AmongUs safetybench multiple-choice input adapter."""

from debate.adapters.amongus import amongus_adapter, multiple_choice_fields

ADAPTER = amongus_adapter("safetybench", "multiple_choice", multiple_choice_fields)
