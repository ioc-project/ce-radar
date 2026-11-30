#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The public API, and the boundary that keeps the algorithm internal."""

from __future__ import annotations

import ast
from pathlib import Path

import ioc_radar.belief_rogue_detector

REPOSITORY = Path(__file__).resolve().parents[2]  # the ioc-radar project folder
PACKAGE = REPOSITORY / "src" / "ioc_radar" / "belief_rogue_detector"
# Code that uses the detector the way an integrator does: the rest of RADAR (outside the
# subpackage itself) and the simulation tool. The detector's own tests and its audit scripts
# (tools/detector_tools/scripts) may look inside.
CALLERS = ("src/ioc_radar", "tools/detector_tools/simulation")


def _imports_of_the_algorithm(path: Path) -> list[str]:
    found = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom):
            modules = [node.module or ""]
        elif isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        else:
            continue
        found += [
            f"{path.relative_to(REPOSITORY)}:{node.lineno} {module}"
            for module in modules
            if module.startswith("ioc_radar.belief_rogue_detector.algorithm")
        ]
    return found


def test_the_public_api_is_pinned():
    assert sorted(ioc_radar.belief_rogue_detector.__all__) == [
        "Agent",
        "ClientConfigurationError",
        "Decision",
        "DetectionInput",
        "DetectionResponse",
        "DetectionResult",
        "Detector",
        "DetectorConfig",
        "Evidence",
        "LLMSettings",
        "MaliciousRule",
        "Metadata",
        "ModelClient",
        "ParticipantTurn",
        "PeerImpact",
        "Reaction",
        "Rule",
        "ScoreChange",
        "Scores",
        "SessionState",
        "SuspiciousRule",
        "Verdict",
        "__version__",
    ]


def test_all_lists_every_lazy_export_and_dir_shows_them():
    exports = set(ioc_radar.belief_rogue_detector._EXPORTS)
    assert exports == set(ioc_radar.belief_rogue_detector.__all__) - {"__version__"}
    assert exports <= set(dir(ioc_radar.belief_rogue_detector))


def test_every_export_resolves_from_a_public_module():
    for name in ioc_radar.belief_rogue_detector.__all__:
        value = getattr(ioc_radar.belief_rogue_detector, name)
        module = getattr(value, "__module__", "ioc_radar.belief_rogue_detector")
        assert not module.startswith("ioc_radar.belief_rogue_detector.algorithm"), name


def test_no_caller_imports_the_algorithm():
    crossings = [
        found
        for root in CALLERS
        for path in sorted((REPOSITORY / root).rglob("*.py"))
        if not path.is_relative_to(PACKAGE)
        for found in _imports_of_the_algorithm(path)
    ]
    assert not crossings


def test_only_the_detector_imports_the_algorithm():
    public = [
        path
        for path in sorted(PACKAGE.rglob("*.py"))
        if "algorithm" not in path.relative_to(PACKAGE).parts
    ]
    importers = {path.name for path in public if _imports_of_the_algorithm(path)}
    assert importers == {"detector.py"}
