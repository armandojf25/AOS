"""Tests for graph state types."""

from src.state import AgentState, ReviewFeedback, TaskResult, merge_task_results


def test_task_result_creation():
    r = TaskResult(agent="researcher", content="findings here")
    assert r.agent == "researcher"
    assert r.success is True
    assert r.error is None


def test_task_result_failure():
    r = TaskResult(agent="coder", content="", success=False, error="timeout")
    assert r.success is False
    assert r.error == "timeout"


def test_merge_task_results():
    existing = [TaskResult(agent="a", content="1")]
    new = [TaskResult(agent="b", content="2")]
    merged = merge_task_results(existing, new)
    assert len(merged) == 2
    assert merged[0].agent == "a"
    assert merged[1].agent == "b"


def test_review_feedback_creation():
    f = ReviewFeedback(approved=True, summary="All good")
    assert f.approved is True
    assert f.issues == []
    assert f.suggestions == []
