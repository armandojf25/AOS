"""Counterfactual Replay Engine.

Captures checkpoints during runs and enables forking from any point
with modified parameters to explore alternative outcomes.
"""

from __future__ import annotations

import copy
import logging
import time
import uuid

from src.replay.types import Checkpoint, ComparisonReport, ReplayResult

logger = logging.getLogger(__name__)


class ReplayEngine:
    """Engine for checkpoint capture and counterfactual replay."""

    def __init__(self) -> None:
        self._checkpoints: dict[str, Checkpoint] = {}
        self._replays: dict[str, ReplayResult] = {}

    def capture(
        self,
        run_id: str,
        node_name: str,
        state: dict,
        iteration: int = 0,
    ) -> Checkpoint:
        """Capture a checkpoint of the current state."""
        cp = Checkpoint(
            checkpoint_id=str(uuid.uuid4()),
            run_id=run_id,
            node_name=node_name,
            state_snapshot=copy.deepcopy(state),
            iteration=iteration,
        )
        self._checkpoints[cp.checkpoint_id] = cp
        logger.debug("Checkpoint captured: %s at %s (run=%s)", cp.checkpoint_id, node_name, run_id)
        return cp

    def get_checkpoint(self, checkpoint_id: str) -> Checkpoint | None:
        return self._checkpoints.get(checkpoint_id)

    def list_checkpoints(self, run_id: str | None = None) -> list[Checkpoint]:
        """List checkpoints, optionally filtered by run."""
        cps = list(self._checkpoints.values())
        if run_id:
            cps = [c for c in cps if c.run_id == run_id]
        return sorted(cps, key=lambda c: c.timestamp)

    def fork(
        self,
        checkpoint_id: str,
        modifications: dict,
    ) -> ReplayResult:
        """Fork from a checkpoint with modified state and re-execute.

        Applies the modifications to a deep copy of the checkpoint state,
        then runs the pipeline from that point. Currently executes the
        full graph from the modified state; a future optimisation would
        resume from the checkpoint node using LangGraph's thread-based
        checkpointer.
        """
        start = time.time()
        cp = self.get_checkpoint(checkpoint_id)
        if cp is None:
            return ReplayResult(
                replay_id=str(uuid.uuid4()),
                source_checkpoint_id=checkpoint_id,
                modifications=modifications,
                success=False,
                error=f"Checkpoint not found: {checkpoint_id}",
            )

        # Fork the state with modifications
        forked_state = copy.deepcopy(cp.state_snapshot)
        forked_state.update(modifications)

        # Try to run the real graph; fall back to description if import fails
        try:
            from src.graph import compile_graph

            forked_state.setdefault("task_results", [])
            forked_state.setdefault("iteration", 0)
            forked_state.setdefault("max_iterations", 3)
            forked_state.setdefault("status", "planning")
            result_state = compile_graph().invoke(forked_state)
            output = result_state.get("final_output", "")
            agents = result_state.get("assigned_agents", [])
        except Exception as e:
            logger.warning("Could not re-run graph for replay (%s), using descriptive output", e)
            output = f"[Replay from {cp.node_name}] Modified: {list(modifications.keys())}."
            agents = forked_state.get("assigned_agents", [])

        replay = ReplayResult(
            replay_id=str(uuid.uuid4()),
            source_checkpoint_id=checkpoint_id,
            modifications=modifications,
            output=output,
            assigned_agents=agents,
            duration_ms=(time.time() - start) * 1000,
        )
        self._replays[replay.replay_id] = replay
        logger.info("Replay completed: %s from checkpoint %s", replay.replay_id, checkpoint_id)
        return replay

    def compare(
        self,
        original_run_id: str,
        replay_id: str,
        original_output: str = "",
        original_agents: list[str] | None = None,
    ) -> ComparisonReport:
        """Compare original run with a replay."""
        replay = self._replays.get(replay_id)
        if replay is None:
            return ComparisonReport(
                original_run_id=original_run_id,
                replay_id=replay_id,
                modifications={},
                original_output=original_output,
                replay_output="",
                original_agents=original_agents or [],
                replay_agents=[],
                analysis="Replay not found",
            )

        report = ComparisonReport(
            original_run_id=original_run_id,
            replay_id=replay_id,
            modifications=replay.modifications,
            original_output=original_output,
            replay_output=replay.output,
            original_agents=original_agents or [],
            replay_agents=replay.assigned_agents,
        )

        # Generate analysis
        parts = []
        if report.agent_match:
            parts.append("Same agents were assigned in both runs.")
        else:
            parts.append("Different agents were assigned.")
        if report.output_similarity > 0.8:
            parts.append("Outputs are very similar.")
        elif report.output_similarity > 0.5:
            parts.append("Outputs have moderate overlap.")
        else:
            parts.append("Outputs are significantly different.")
        report.analysis = " ".join(parts)

        return report

    @property
    def checkpoint_count(self) -> int:
        return len(self._checkpoints)

    @property
    def replay_count(self) -> int:
        return len(self._replays)

    def clear(self) -> None:
        self._checkpoints.clear()
        self._replays.clear()
