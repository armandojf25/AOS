"""Coder agent — code generation, analysis, and implementation."""

from __future__ import annotations

import logging

from langchain_core.messages import HumanMessage, SystemMessage

from src.models import get_chat_model
from src.state import AgentState, TaskResult

logger = logging.getLogger(__name__)

CODER_PROMPT = """\
You are a Code Specialist. Your job is to write, analyze, and debug code.

Guidelines:
- Write clean, well-documented code
- Include type hints and docstrings
- Handle edge cases and errors
- Follow language-specific best practices
- Explain your implementation decisions
"""


async def coder_node(state: AgentState) -> dict:
    """Execute coding task and return implementation.

    Uses async streaming (astream) for token-level output.
    """
    model = get_chat_model()
    query = state["query"]

    messages = [
        SystemMessage(content=CODER_PROMPT),
        HumanMessage(content=f"Implement the following: {query}"),
    ]

    try:
        chunks: list[str] = []
        async for chunk in model.astream(messages):
            token = chunk.content if isinstance(chunk.content, str) else str(chunk.content)
            chunks.append(token)
        content = "".join(chunks)

        result = TaskResult(
            agent="coder",
            content=content,
            success=True,
            metadata={"query": query},
        )
        logger.info("Coder completed task successfully")
    except Exception as e:
        result = TaskResult(
            agent="coder",
            content="",
            success=False,
            error=str(e),
        )
        logger.error("Coder failed: %s", e)

    return {"task_results": [result]}
