#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Long-lived HTTP wrapper around the experiment CLI (feature 024).

It reports readiness, lists experiments and starts a run by name. Each run is the CLI itself
(``python -m runners.cli mad``) in a child process, so behaviour and artifacts are the CLI's.
"""
