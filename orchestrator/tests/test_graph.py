"""End-to-end tests for the orchestration graph."""

import pytest
from langgraph.types import Send

from src.graph import build_graph, compile_graph, route_to_specialists, should_continue_or_complete
from src.state import ReviewFeedback

# --- Unit tests for routing functions ---


def test_route_to_specialists_researcher_writer():
    state = {"assigned_agents": ["researcher", "writer"]}
    result = route_to_specialists(state)
    assert len(result) == 2
    assert all(isinstance(s, Send) for s in result)
    assert result[0].node == "researcher"
    assert result[1].node == "writer"


def test_route_to_specialists_all():
    state = {"assigned_agents": ["researcher", "coder", "writer"]}
    result = route_to_specialists(state)
    assert len(result) == 3
    nodes = [s.node for s in result]
    assert nodes == ["researcher", "coder", "writer"]


def test_route_to_specialists_fallback():
    state = {"assigned_agents": []}
    result = route_to_specialists(state)
    assert len(result) == 1
    assert result[0].node == "researcher"


def test_route_to_specialists_filters_invalid():
    state = {"assigned_agents": ["researcher", "hacker", "writer"]}
    result = route_to_specialists(state)
    assert len(result) == 2
    nodes = [s.node for s in result]
    assert "hacker" not in nodes


def test_should_continue_approved():
    state = {
        "review": ReviewFeedback(approved=True, summary="Good"),
        "iteration": 1,
        "max_iterations": 3,
    }
    assert should_continue_or_complete(state) == "complete"


def test_should_continue_not_approved():
    state = {
        "review": ReviewFeedback(approved=False, summary="Needs work", issues=["incomplete"]),
        "iteration": 1,
        "max_iterations": 3,
    }
    assert should_continue_or_complete(state) == "supervisor"


def test_should_continue_max_iterations():
    state = {
        "review": ReviewFeedback(approved=False, summary="Still bad"),
        "iteration": 3,
        "max_iterations": 3,
    }
    assert should_continue_or_complete(state) == "complete"


# --- Graph construction tests ---


def test_build_graph_creates_valid_graph():
    graph = build_graph()
    assert graph is not None
    assert "supervisor" in graph.nodes
    assert "researcher" in graph.nodes
    assert "coder" in graph.nodes
    assert "writer" in graph.nodes
    assert "reviewer" in graph.nodes
    assert "complete" in graph.nodes


def test_compile_graph_without_checkpointer():
    app = compile_graph()
    assert app is not None


# --- End-to-end integration tests (mock mode, async via ainvoke) ---


@pytest.fixture(autouse=True)
def force_mock_mode(monkeypatch):
    """Force mock mode and reset reviewer counter for each test."""
    monkeypatch.setattr("src.config.settings.mock_mode", True)
    from src.models import MockChatModel

    MockChatModel._review_call_count = 0


async def test_e2e_research_query():
    """Full graph execution for a research query."""
    app = compile_graph()
    result = await app.ainvoke(
        {
            "query": "What are the latest trends in AI agent orchestration?",
            "task_results": [],
            "iteration": 0,
            "max_iterations": 3,
            "status": "planning",
        }
    )

    assert result["status"] == "completed"
    assert result["final_output"]
    assert len(result["final_output"]) > 50
    assert len(result["task_results"]) >= 2


async def test_e2e_coding_query():
    """Full graph execution for a coding query."""
    app = compile_graph()
    result = await app.ainvoke(
        {
            "query": "Implement a function to sort a list",
            "task_results": [],
            "iteration": 0,
            "max_iterations": 3,
            "status": "planning",
        }
    )

    assert result["status"] == "completed"
    assert result["final_output"]
    assert len(result["task_results"]) >= 1


async def test_e2e_has_review():
    """Graph produces review feedback."""
    app = compile_graph()
    result = await app.ainvoke(
        {
            "query": "Research and write about cloud computing",
            "task_results": [],
            "iteration": 0,
            "max_iterations": 3,
            "status": "planning",
        }
    )

    assert result.get("review") is not None
    assert isinstance(result["review"], ReviewFeedback)


async def test_e2e_iteration_count():
    """Verify iteration tracking works."""
    app = compile_graph()
    result = await app.ainvoke(
        {
            "query": "Simple test query",
            "task_results": [],
            "iteration": 0,
            "max_iterations": 1,
            "status": "planning",
        }
    )

    assert result["status"] == "completed"
    assert result["iteration"] >= 1


async def test_e2e_assigned_agents_tracked():
    """Supervisor records which agents were assigned."""
    app = compile_graph()
    result = await app.ainvoke(
        {
            "query": "Research the history of programming languages",
            "task_results": [],
            "iteration": 0,
            "max_iterations": 3,
            "status": "planning",
        }
    )

    assert "assigned_agents" in result
    assert len(result["assigned_agents"]) >= 1
    for agent in result["assigned_agents"]:
        assert agent in {"researcher", "coder", "writer"}


async def test_e2e_review_loop_iterates():
    """The reviewer rejects first, loops, then approves on the second pass."""
    from src.models import MockChatModel

    MockChatModel._review_call_count = 0

    app = compile_graph()
    result = await app.ainvoke(
        {
            "query": "Research quantum computing advances",
            "task_results": [],
            "iteration": 0,
            "max_iterations": 5,
            "status": "planning",
        }
    )

    assert result["status"] == "completed"
    assert result["iteration"] >= 2
    assert len(result["task_results"]) >= 3


async def test_e2e_max_iterations_forces_completion():
    """Max iterations force completion even if reviewer keeps rejecting."""
    from src.models import MockChatModel

    MockChatModel._review_call_count = -1000

    app = compile_graph()
    result = await app.ainvoke(
        {
            "query": "Simple query",
            "task_results": [],
            "iteration": 0,
            "max_iterations": 1,
            "status": "planning",
        }
    )

    assert result["status"] == "completed"
    assert result["iteration"] >= 1


@pytest.mark.skip(reason="needs real postgres for checkpoint resume — #12")
async def test_e2e_checkpoint_resume():
    """Resume a run from a PostgreSQL checkpoint."""
    pass


@pytest.mark.xfail(reason="flaky with concurrent mock reviewer state")
async def test_e2e_parallel_runs_isolated():
    """Two concurrent graph runs should not share reviewer state."""
    import asyncio

    from src.models import MockChatModel

    MockChatModel._review_call_count = 0
    app = compile_graph()
    state = {
        "query": "test isolation",
        "task_results": [],
        "iteration": 0,
        "max_iterations": 2,
        "status": "planning",
    }
    r1, r2 = await asyncio.gather(app.ainvoke(state), app.ainvoke(state))
    # This may fail because _review_call_count is a class var shared between runs
    assert r1["iteration"] == r2["iteration"]
