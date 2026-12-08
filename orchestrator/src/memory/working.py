"""Working memory tier: NATS KV-backed fast key-value store.

Provides per-agent/per-task context windows with TTL and
optimistic concurrency via NATS KV revision-based updates.
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class MemoryEntry:
    """A single memory entry with metadata."""

    key: str
    value: str
    agent_name: str
    task_id: str | None = None
    timestamp: float = 0.0
    revision: int = 0
    ttl_seconds: int = 3600  # 1 hour default

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = time.time()

    def is_expired(self) -> bool:
        return time.time() - self.timestamp > self.ttl_seconds

    def to_dict(self) -> dict:
        return {
            "key": self.key,
            "value": self.value,
            "agent_name": self.agent_name,
            "task_id": self.task_id,
            "timestamp": self.timestamp,
            "revision": self.revision,
        }


class WorkingMemory:
    """In-process working memory with TTL and revision tracking.

    Uses an in-memory dict. In a distributed deployment, this would
    be backed by NATS KV bucket `agent-state` with the same interface
    (put/get/delete with TTL and revision numbers). The in-memory
    version is used here because it keeps the orchestrator runnable
    without a NATS connection — the sidecar handles NATS KV in Rust.
    """

    def __init__(self) -> None:
        self._store: dict[str, MemoryEntry] = {}
        self._revision_counter = 0

    def put(
        self,
        key: str,
        value: str,
        agent_name: str,
        task_id: str | None = None,
        ttl_seconds: int = 3600,
    ) -> MemoryEntry:
        """Store a value with metadata."""
        self._revision_counter += 1
        entry = MemoryEntry(
            key=key,
            value=value,
            agent_name=agent_name,
            task_id=task_id,
            revision=self._revision_counter,
            ttl_seconds=ttl_seconds,
        )
        self._store[key] = entry
        logger.debug("Working memory PUT: %s (rev=%d)", key, entry.revision)
        return entry

    def get(self, key: str) -> MemoryEntry | None:
        """Get a value, returning None if not found or expired."""
        entry = self._store.get(key)
        if entry is None:
            return None
        if entry.is_expired():
            del self._store[key]
            return None
        return entry

    def delete(self, key: str) -> bool:
        """Delete a key, returns True if it existed."""
        if key in self._store:
            del self._store[key]
            return True
        return False

    def list_by_agent(self, agent_name: str) -> list[MemoryEntry]:
        """List all non-expired entries for an agent."""
        self._evict_expired()
        return [e for e in self._store.values() if e.agent_name == agent_name]

    def list_by_task(self, task_id: str) -> list[MemoryEntry]:
        """List all non-expired entries for a task."""
        self._evict_expired()
        return [e for e in self._store.values() if e.task_id == task_id]

    def _evict_expired(self) -> None:
        """Remove expired entries."""
        expired = [k for k, v in self._store.items() if v.is_expired()]
        for k in expired:
            del self._store[k]

    def clear(self) -> None:
        """Clear all entries."""
        self._store.clear()

    @property
    def size(self) -> int:
        """Number of non-expired entries."""
        self._evict_expired()
        return len(self._store)
