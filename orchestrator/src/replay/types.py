"""Replay type definitions."""

from __future__ import annotations

import time
from dataclasses import dataclass, field


@dataclass
class Checkpoint:
    """A snapshot of agent state at a point in time."""

    checkpoint_id: str
    run_id: str
    node_name: str
    state_snapshot: dict
    timestamp: float = 0.0
    iteration: int = 0
    metadata: dict = field(default_factory=dict)

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = time.time()

    def to_dict(self) -> dict:
        return {
            "checkpoint_id": self.checkpoint_id,
            "run_id": self.run_id,
            "node_name": self.node_name,
            "iteration": self.iteration,
            "timestamp": self.timestamp,
            "state_keys": list(self.state_snapshot.keys()),
        }


@dataclass
class ReplayResult:
    """Result of a replayed (forked) run."""

    replay_id: str
    source_checkpoint_id: str
    modifications: dict
    output: str = ""
    assigned_agents: list[str] = field(default_factory=list)
    duration_ms: float = 0.0
    success: bool = True
    error: str | None = None

    def to_dict(self) -> dict:
        return {
            "replay_id": self.replay_id,
            "source_checkpoint": self.source_checkpoint_id,
            "modifications": self.modifications,
            "output": self.output[:500],
            "assigned_agents": self.assigned_agents,
            "duration_ms": round(self.duration_ms, 2),
            "success": self.success,
            "error": self.error,
        }


@dataclass
class ComparisonReport:
    """Side-by-side comparison of original vs. replayed run."""

    original_run_id: str
    replay_id: str
    modifications: dict
    original_output: str
    replay_output: str
    original_agents: list[str]
    replay_agents: list[str]
    output_similarity: float = 0.0  # 0 to 1
    agent_match: bool = False
    analysis: str = ""

    def __post_init__(self):
        self.agent_match = set(self.original_agents) == set(self.replay_agents)
        self.output_similarity = self._compute_similarity()

    def _compute_similarity(self) -> float:
        """Simple word overlap similarity."""
        if not self.original_output or not self.replay_output:
            return 0.0
        orig_words = set(self.original_output.lower().split())
        replay_words = set(self.replay_output.lower().split())
        if not orig_words or not replay_words:
            return 0.0
        overlap = len(orig_words & replay_words)
        return overlap / max(len(orig_words | replay_words), 1)

    def to_dict(self) -> dict:
        return {
            "original_run_id": self.original_run_id,
            "replay_id": self.replay_id,
            "modifications": self.modifications,
            "agent_match": self.agent_match,
            "output_similarity": round(self.output_similarity, 4),
            "original_output": self.original_output[:200],
            "replay_output": self.replay_output[:200],
            "analysis": self.analysis,
        }
