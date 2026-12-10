"""Counterfactual Replay — time travel debugging for agent runs.

Provides:
- Checkpoint capture and storage
- Fork from any checkpoint with modified parameters
- Compare original vs. forked run outcomes
"""

from src.replay.engine import ReplayEngine
from src.replay.types import Checkpoint, ReplayResult, ComparisonReport

__all__ = ["ReplayEngine", "Checkpoint", "ReplayResult", "ComparisonReport"]
