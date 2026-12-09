#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Session states held in memory, bounded by the memory they use.

An entry's size is the byte length of the state's JSON: cheap, stable and the same document
that is written to the cognition store. Everything runs on one asyncio loop and no method
awaits, so each call is atomic.
"""

from __future__ import annotations

import logging
from collections import OrderedDict
from typing import Any

from ioc_radar.belief_rogue_detector.contracts.state import StreamingState

logger = logging.getLogger(__name__)


def state_size(state: StreamingState) -> int:
    return len(state.model_dump_json().encode())


class StateCache:
    """Least recently used states, evicted until the total size is within ``max_bytes``."""

    def __init__(self, max_bytes: float) -> None:
        self._max_bytes = max_bytes
        self._items: OrderedDict[str, tuple[Any, int]] = OrderedDict()
        self.bytes = 0
        self.evictions = 0

    @property
    def entries(self) -> int:
        return len(self._items)

    def get(self, session_id: str) -> Any | None:
        item = self._items.get(session_id)
        if item is None:
            logger.debug("State cache miss: session=%r", session_id)
            return None
        logger.debug("State cache hit: session=%r", session_id)
        self._items.move_to_end(session_id)
        return item[0]

    def discard(self, session_id: str) -> None:
        self._remove(session_id)

    def put(self, session_id: str, state: Any, size: int) -> None:
        """Store ``state``. A state larger than the whole limit is not stored, evicts nothing
        and removes the stale entry of its key."""
        self._remove(session_id)
        if size > self._max_bytes:
            logger.debug(
                "State larger than the cache limit, not cached: session=%r bytes=%d limit=%d",
                session_id,
                size,
                self._max_bytes,
            )
            return
        self._items[session_id] = (state, size)
        self.bytes += size
        while self.bytes > self._max_bytes:
            evicted, (_, evicted_size) = self._items.popitem(last=False)
            self.bytes -= evicted_size
            self.evictions += 1
            logger.debug("State evicted: session=%r bytes=%d", evicted, evicted_size)

    def _remove(self, session_id: str) -> None:
        item = self._items.pop(session_id, None)
        if item is not None:
            self.bytes -= item[1]
