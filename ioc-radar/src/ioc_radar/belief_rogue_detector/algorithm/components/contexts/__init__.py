#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Conditional contexts: each agent's beliefs and decision policy under every account.

A context holds the agent's durable state under one account and a snapshot for its current
position, the answer its latest message argues for; an agent's three contexts, one per
account, are its triplet.

- ``update``: the stage: request every agent's update, validate it, and commit it.
- ``records``: validate one proposed version against the public discussion.
- ``lineage``: commit or restore a triplet, checking its bindings and its descent.
"""
