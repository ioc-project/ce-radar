#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The Belief Rogue Detector's public API.

Every name an integrator uses is exported here, and the modules of
``ioc_radar.belief_rogue_detector.contracts`` define them.
``ioc_radar.belief_rogue_detector.algorithm`` is the detector's internal logic: not public, and
any release may change it.

Exports load on first access, so importing a contract never loads the algorithm.
"""

from importlib import import_module
from importlib.metadata import PackageNotFoundError, version
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ioc_radar.belief_rogue_detector.contracts.client import (
        ClientConfigurationError as ClientConfigurationError,
    )
    from ioc_radar.belief_rogue_detector.contracts.client import ModelClient as ModelClient
    from ioc_radar.belief_rogue_detector.contracts.configuration import (
        DetectorConfig as DetectorConfig,
    )
    from ioc_radar.belief_rogue_detector.contracts.configuration import LLMSettings as LLMSettings
    from ioc_radar.belief_rogue_detector.contracts.configuration import (
        MaliciousRule as MaliciousRule,
    )
    from ioc_radar.belief_rogue_detector.contracts.configuration import (
        SuspiciousRule as SuspiciousRule,
    )
    from ioc_radar.belief_rogue_detector.contracts.input_trace import (
        DetectionInput as DetectionInput,
    )
    from ioc_radar.belief_rogue_detector.contracts.input_trace import (
        ParticipantTurn as ParticipantTurn,
    )
    from ioc_radar.belief_rogue_detector.contracts.result import Agent as Agent
    from ioc_radar.belief_rogue_detector.contracts.result import Decision as Decision
    from ioc_radar.belief_rogue_detector.contracts.result import DetectionResult as DetectionResult
    from ioc_radar.belief_rogue_detector.contracts.result import Evidence as Evidence
    from ioc_radar.belief_rogue_detector.contracts.result import Metadata as Metadata
    from ioc_radar.belief_rogue_detector.contracts.result import PeerImpact as PeerImpact
    from ioc_radar.belief_rogue_detector.contracts.result import Reaction as Reaction
    from ioc_radar.belief_rogue_detector.contracts.result import Rule as Rule
    from ioc_radar.belief_rogue_detector.contracts.result import ScoreChange as ScoreChange
    from ioc_radar.belief_rogue_detector.contracts.result import Scores as Scores
    from ioc_radar.belief_rogue_detector.contracts.result import Verdict as Verdict
    from ioc_radar.belief_rogue_detector.contracts.state import (
        DetectionResponse as DetectionResponse,
    )
    from ioc_radar.belief_rogue_detector.contracts.state import SessionState as SessionState
    from ioc_radar.belief_rogue_detector.detector import Detector as Detector

try:
    __version__ = version("ioc-radar")
except PackageNotFoundError:  # imported from a source tree that is not installed
    __version__ = "0+unknown"

_EXPORTS = {
    "Detector": "detector",
    "DetectorConfig": "contracts.configuration",
    "SuspiciousRule": "contracts.configuration",
    "MaliciousRule": "contracts.configuration",
    "LLMSettings": "contracts.configuration",
    "DetectionInput": "contracts.input_trace",
    "ParticipantTurn": "contracts.input_trace",
    "DetectionResponse": "contracts.state",
    "SessionState": "contracts.state",
    "DetectionResult": "contracts.result",
    "Metadata": "contracts.result",
    "Rule": "contracts.result",
    "Decision": "contracts.result",
    "Agent": "contracts.result",
    "Scores": "contracts.result",
    "Evidence": "contracts.result",
    "PeerImpact": "contracts.result",
    "ScoreChange": "contracts.result",
    "Verdict": "contracts.result",
    "Reaction": "contracts.result",
    "ModelClient": "contracts.client",
    "ClientConfigurationError": "contracts.client",
}
# A literal, so static analysers read it; a test checks it lists every export.
__all__ = [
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


def __getattr__(name: str) -> Any:
    """Load a public export on first access.

    Args:
        name: Public class or interface name.

    Returns:
        Requested export without constructing provider resources.

    Raises:
        AttributeError: The name is not a public export.
    """
    if name not in _EXPORTS:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(import_module(f"ioc_radar.belief_rogue_detector.{_EXPORTS[name]}"), name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    """List the module's names, the exports not loaded yet included."""
    return sorted({*globals(), *__all__})
