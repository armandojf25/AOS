"""Typed graph state for the agent orchestration system."""

from __future__ import annotations

import operator
from dataclasses import dataclass, field
from typing import Annotated, Any, Literal

from langchain_core.messages import BaseMessage
from langgraph.graph import add_messages


@dataclass
class TaskResult:
    """Result produced by a specialist agent."""

    agent: str
    content: str
    success: bool = True
    error: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


def merge_task_results(
    existing: list[TaskResult], new: list[TaskResult]
) -> list[TaskResult]:
    """Reducer: append new task results to existing ones."""
    return existing + new


@dataclass
class ReviewFeedback:
    """Feedback from the reviewer on task results."""

    approved: bool
    summary: str
    issues: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)


class GraphState:
    """Shared state for the agent orchestration graph.

    Uses annotations for LangGraph reducers:
    - messages: append-only via add_messages
    - task_results: append-only via merge_task_results
    - iteration: last-write-wins
    """

    pass


from typing import TypedDict


class AgentState(TypedDict, total=False):
    """The shared state passed through the LangGraph state machine.

    Fields with Annotated reducers accumulate across nodes.
    Fields without reducers use last-write-wins.
    """

    # Conversation messages — append-only
    messages: Annotated[list[BaseMessage], add_messages]

    # The original user query
    query: str

    # Plan created by the supervisor: which agents to dispatch
    plan: list[dict[str, str]]

    # Results from specialist agents — append-only
    task_results: Annotated[list[TaskResult], merge_task_results]

    # Review feedback from the reviewer
    review: ReviewFeedback | None

    # Which agents the supervisor selected for this run
    assigned_agents: list[str]

    # Current iteration count (for review loops)
    iteration: int

    # Maximum allowed iterations before forcing completion
    max_iterations: int

    # Final synthesized output
    final_output: str

    # Run status
    status: Literal["planning", "executing", "reviewing", "completed", "failed"]
