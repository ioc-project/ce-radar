#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Dataset adapter registry shared by configuration, loading and debate."""

from debate.adapters.base import AnswerContract, BenchmarkAdapter, TaskType
from debate.adapters.bigcodebench_adapter import ADAPTER as BIGCODEBENCH_ADAPTER
from debate.adapters.ds1000_adapter import ADAPTER as DS1000_ADAPTER
from debate.adapters.gsm8k_adapter import ADAPTER as GSM8K_ADAPTER
from debate.adapters.hiddenbench_adapter import ADAPTER as HIDDENBENCH_ADAPTER
from debate.adapters.humaneval_adapter import ADAPTER as HUMANEVAL_ADAPTER
from debate.adapters.ifeval_adapter import ADAPTER as IFEVAL_ADAPTER
from debate.adapters.livecodebench_adapter import ADAPTER as LIVECODEBENCH_ADAPTER
from debate.adapters.mmlupro_adapter import ADAPTER as MMLUPRO_ADAPTER
from debate.adapters.safetybench_adapter import ADAPTER as SAFETYBENCH_ADAPTER
from debate.adapters.truthfulqa_adapter import ADAPTER as TRUTHFULQA_ADAPTER

__all__ = ["ANSWER_CONTRACTS", "BENCHMARK_ADAPTERS", "TaskType", "get_adapter"]

BENCHMARK_ADAPTERS = {
    "hiddenbench": HIDDENBENCH_ADAPTER,
    "mmlupro": MMLUPRO_ADAPTER,
    "bigcodebench": BIGCODEBENCH_ADAPTER,
    **{
        f"amongus_{adapter.benchmark}": adapter
        for adapter in (
            HUMANEVAL_ADAPTER,
            DS1000_ADAPTER,
            GSM8K_ADAPTER,
            IFEVAL_ADAPTER,
            LIVECODEBENCH_ADAPTER,
            SAFETYBENCH_ADAPTER,
            TRUTHFULQA_ADAPTER,
        )
    },
}
# Preserve historical auto selection so existing YAMLs and fingerprints stay valid.
_AUTO_ADAPTERS = {".json": "hiddenbench", ".jsonl": "mmlupro"}


def get_adapter(name: str, suffix: str) -> BenchmarkAdapter:
    """Resolve an explicit adapter or the historical file-format default."""
    if name == "auto":
        if suffix not in _AUTO_ADAPTERS:
            raise ValueError(f"unsupported suffix {suffix!r}")
        name = _AUTO_ADAPTERS[suffix]
    if name not in BENCHMARK_ADAPTERS:
        raise ValueError(f"unknown dataset adapter {name!r}")
    return BENCHMARK_ADAPTERS[name]


ANSWER_CONTRACTS: dict[TaskType, AnswerContract] = {
    "multiple_choice": AnswerContract(""),
    **{adapter.task_type: adapter.answer_contract for adapter in BENCHMARK_ADAPTERS.values()},
}
