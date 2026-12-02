"""Supervisor agent — routes tasks to specialist agents."""

from __future__ import annotations

import json
import logging

from langchain_core.messages import HumanMessage, SystemMessage

from src.models import get_chat_model
from src.state import AgentState

logger = logging.getLogger(__name__)

SUPERVISOR_PROMPT = """\
You are the Supervisor of an agent orchestration system. Your job is to analyze
the user's query and create an execution plan.

Available specialist agents:
- researcher: Web search, information gathering, fact-finding
- coder: Code generation, analysis, debugging, implementation
- writer: Text synthesis, report writing, summarization

Respond with a JSON object containing:
- "agents": list of agent names to dispatch (from the available list)
- "reasoning": brief explanation of your routing decision

Example: {"agents": ["researcher", "writer"], "reasoning": "Need to research the topic first, then synthesize a report."}

Only use the agents that are needed. Be efficient.
"""


async def supervisor_node(state: AgentState) -> dict:
    """Plan which agents to dispatch based on the user query.

    Uses async streaming (astream) for token-level output.
    """
    model = get_chat_model()

    messages = [
        SystemMessage(content=SUPERVISOR_PROMPT),
        HumanMessage(content=f"Create a plan for this query: {state['query']}"),
    ]

    chunks: list[str] = []
    async for chunk in model.astream(messages):
        token = chunk.content if isinstance(chunk.content, str) else str(chunk.content)
        chunks.append(token)
    content = "".join(chunks)

    try:
        plan_data = json.loads(content)
        agents = plan_data.get("agents", ["researcher", "writer"])
        reasoning = plan_data.get("reasoning", "Default routing")
    except (json.JSONDecodeError, KeyError):
        logger.warning("Failed to parse supervisor plan, using defaults. Response: %s", content)
        agents = ["researcher", "writer"]
        reasoning = "Fallback: could not parse plan, using default agents"

    valid_agents = {"researcher", "coder", "writer"}
    agents = [a for a in agents if a in valid_agents] or ["researcher"]

    plan = [{"agent": a, "task": state["query"]} for a in agents]

    logger.info("Supervisor plan: %s (reason: %s)", agents, reasoning)

    return {
        "plan": plan,
        "assigned_agents": agents,
        "status": "executing",
        "iteration": state.get("iteration", 0),
        "max_iterations": state.get("max_iterations", 3),
    }
