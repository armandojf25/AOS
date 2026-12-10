"""Tests for counterfactual replay system."""

from src.replay.engine import ReplayEngine
from src.replay.types import Checkpoint, ComparisonReport, ReplayResult


def test_capture_checkpoint():
    engine = ReplayEngine()
    state = {"query": "test query", "assigned_agents": ["researcher"]}
    cp = engine.capture("run-1", "supervisor", state)
    assert cp.run_id == "run-1"
    assert cp.node_name == "supervisor"
    assert cp.state_snapshot == state
    assert engine.checkpoint_count == 1


def test_checkpoint_isolation():
    """Modifying original state doesn't affect checkpoint."""
    engine = ReplayEngine()
    state = {"query": "test", "agents": ["a"]}
    cp = engine.capture("run-1", "node", state)
    state["query"] = "modified"
    state["agents"].append("b")
    assert cp.state_snapshot["query"] == "test"
    assert cp.state_snapshot["agents"] == ["a"]


def test_list_checkpoints_by_run():
    engine = ReplayEngine()
    engine.capture("run-1", "supervisor", {"step": 1})
    engine.capture("run-1", "researcher", {"step": 2})
    engine.capture("run-2", "supervisor", {"step": 1})
    assert len(engine.list_checkpoints("run-1")) == 2
    assert len(engine.list_checkpoints("run-2")) == 1
    assert len(engine.list_checkpoints()) == 3


def test_fork_from_checkpoint():
    engine = ReplayEngine()
    state = {"query": "original", "assigned_agents": ["researcher"]}
    cp = engine.capture("run-1", "supervisor", state)

    result = engine.fork(cp.checkpoint_id, {"query": "modified query"})
    assert result.success
    assert "query" in result.modifications
    assert engine.replay_count == 1


def test_fork_nonexistent_checkpoint():
    engine = ReplayEngine()
    result = engine.fork("nonexistent-id", {})
    assert not result.success
    assert "not found" in result.error


def test_compare_runs():
    engine = ReplayEngine()
    state = {"query": "test", "assigned_agents": ["researcher", "coder"]}
    cp = engine.capture("run-1", "supervisor", state)

    replay = engine.fork(cp.checkpoint_id, {"query": "different"})

    report = engine.compare(
        original_run_id="run-1",
        replay_id=replay.replay_id,
        original_output="Research about Python programming language",
        original_agents=["researcher", "coder"],
    )
    assert report.original_run_id == "run-1"
    assert isinstance(report.output_similarity, float)
    assert report.analysis  # has some analysis text


def test_comparison_agent_match():
    report = ComparisonReport(
        original_run_id="r1",
        replay_id="r2",
        modifications={},
        original_output="hello world",
        replay_output="hello world different",
        original_agents=["researcher"],
        replay_agents=["researcher"],
    )
    assert report.agent_match
    assert report.output_similarity > 0


def test_comparison_agent_mismatch():
    report = ComparisonReport(
        original_run_id="r1",
        replay_id="r2",
        modifications={},
        original_output="output a",
        replay_output="output b",
        original_agents=["researcher"],
        replay_agents=["coder"],
    )
    assert not report.agent_match


def test_checkpoint_serialization():
    engine = ReplayEngine()
    cp = engine.capture("run-1", "supervisor", {"query": "test", "data": [1, 2, 3]})
    data = cp.to_dict()
    assert data["run_id"] == "run-1"
    assert data["node_name"] == "supervisor"
    assert "query" in data["state_keys"]


def test_replay_result_serialization():
    result = ReplayResult(
        replay_id="r1",
        source_checkpoint_id="cp1",
        modifications={"query": "new"},
        output="Long output " * 100,
        assigned_agents=["researcher"],
        duration_ms=42.123,
    )
    data = result.to_dict()
    assert len(data["output"]) <= 500
    assert data["duration_ms"] == 42.12


def test_engine_clear():
    engine = ReplayEngine()
    engine.capture("r1", "node", {})
    cp = engine.capture("r2", "node", {"assigned_agents": []})
    engine.fork(cp.checkpoint_id, {})
    engine.clear()
    assert engine.checkpoint_count == 0
    assert engine.replay_count == 0
