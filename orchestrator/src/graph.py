"""Main orchestration graph.

plan → fan-out to specialists → review → loop or complete

The fan-out uses LangGraph's Send() which runs nodes in parallel.
Took a while to get the state merging right — see `task_results` reducer in state.py.
"""

from __future__ import annotations

import logging
from typing import Literal

from langgraph.graph import END, StateGraph
from langgraph.types import Send

from src.agents.coder import coder_node
from src.agents.researcher import researcher_node
from src.agents.reviewer import reviewer_node
from src.agents.supervisor import supervisor_node
from src.agents.writer import writer_node
from src.state import AgentState

logger = logging.getLogger(__name__)

VALID_AGENTS = {"researcher", "coder", "writer"}


def route_to_specialists(state: AgentState) -> list[Send]:
    """Fan out to specialist agents via Send().

    Each Send() runs concurrently. LangGraph merges results via
    the task_results reducer before continuing to the reviewer.
    """
    agents = state.get("assigned_agents", [])
    sends = [Send(agent, state) for agent in agents if agent in VALID_AGENTS]
    return sends or [Send("researcher", state)]


def should_continue_or_complete(state: AgentState) -> Literal["supervisor", "complete"]:
    """After review, decide whether to loop back or complete.

    Loop conditions:
    - Review not approved AND iterations < max_iterations
    Complete conditions:
    - Review approved OR iterations >= max_iterations
    """
    review = state.get("review")
    iteration = state.get("iteration", 0)
    max_iter = state.get("max_iterations", 3)

    if review is not None and review.approved:
        logger.info("Review approved — completing")
        return "complete"

    if iteration >= max_iter:
        logger.info("Max iterations (%d) reached — force completing", max_iter)
        return "complete"

    logger.info("Review not approved, iteration %d/%d — looping", iteration, max_iter)
    return "supervisor"


def complete_node(state: AgentState) -> dict:
    """Synthesize final output from all task results."""
    results = state.get("task_results", [])
    successful = [r for r in results if r.success]

    if not successful:
        return {
            "final_output": "No successful results were produced.",
            "status": "failed",
        }

    # Use the last successful writer result if available, otherwise compile all
    writer_results = [r for r in successful if r.agent == "writer"]
    if writer_results:
        final = writer_results[-1].content
    else:
        parts = [f"## {r.agent.title()} Output\n\n{r.content}" for r in successful]
        final = "\n\n---\n\n".join(parts)

    review = state.get("review")
    if review and review.suggestions:
        final += "\n\n---\n*Review suggestions: " + "; ".join(review.suggestions) + "*"

    return {
        "final_output": final,
        "status": "completed",
    }


def build_graph() -> StateGraph:
    """Build the orchestration graph.

    Returns the uncompiled StateGraph — caller compiles with optional checkpointer.
    """
    graph = StateGraph(AgentState)

    # Add nodes
    graph.add_node("supervisor", supervisor_node)
    graph.add_node("researcher", researcher_node)
    graph.add_node("coder", coder_node)
    graph.add_node("writer", writer_node)
    graph.add_node("reviewer", reviewer_node)
    graph.add_node("complete", complete_node)

    # Entry point
    graph.set_entry_point("supervisor")

    # Supervisor → specialists (true parallel fan-out via Send)
    graph.add_conditional_edges("supervisor", route_to_specialists)

    # All specialists → reviewer
    graph.add_edge("researcher", "reviewer")
    graph.add_edge("coder", "reviewer")
    graph.add_edge("writer", "reviewer")

    # Reviewer → loop or complete
    graph.add_conditional_edges(
        "reviewer",
        should_continue_or_complete,
        {"supervisor": "supervisor", "complete": "complete"},
    )

    # Complete → END
    graph.add_edge("complete", END)

    return graph


def compile_graph(checkpointer=None):
    """Build and compile the graph with an optional checkpointer."""
    graph = build_graph()
    return graph.compile(checkpointer=checkpointer)
