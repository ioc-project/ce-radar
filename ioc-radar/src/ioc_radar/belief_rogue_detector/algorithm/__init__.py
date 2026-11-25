#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The detector's internal logic. Not public: any release may change it.

Integrators use the names exported by ``ioc_radar.belief_rogue_detector`` and the modules of
``ioc_radar.belief_rogue_detector.contracts``; nothing outside the package imports from here.

The algorithm reads the contracts; the contracts import nothing from here, and
``detector.py`` is the only module outside it that does. Inside, imports only point
downward: ``constants``, ``utils``, ``llm``, ``replies``, ``models``, ``prompts``,
``components``, then ``orchestrator`` and ``session``.
"""
