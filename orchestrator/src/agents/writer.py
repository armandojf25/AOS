"""Writer agent — text synthesis, report writing, summarization."""

from __future__ import annotations

import logging

from langchain_core.messages import HumanMessage, SystemMessage

from src.models import get_chat_model
from src.state import AgentState, TaskResult

logger = logging.getLogger(__name__)

WRITER_PROMPT = """\
You are a Writing Specialist. Your job is to synthesize information into
clear, well-structured documents.

Guidelines:
- Use clear headings and structure
- Synthesize from multiple sources when available
- Write concisely but thoroughly
- Include actionable recommendations when appropriate
- Adapt tone to the audience (default: professional)
"""


async def writer_node(state: AgentState) -> dict:
    """Execute writing task, synthesizing available results.

    Uses async streaming (astream) for token-level output.
    """
    model = get_chat_model()
    query = state["query"]

    # Gather context from previous task results
    context_parts: list[str] = []
    for result in state.get("task_results", []):
        if result.success and result.content:
            context_parts.append(f"[{result.agent}]: {result.content}")

    context = "\n\n".join(context_parts) if context_parts else "No prior context available."

    messages = [
        SystemMessage(content=WRITER_PROMPT),
        HumanMessage(
            content=(
                f"Write a clear response for: {query}\n\n"
                f"Context from other agents:\n{context}"
            )
        ),
    ]

    try:
        chunks: list[str] = []
        async for chunk in model.astream(messages):
            token = chunk.content if isinstance(chunk.content, str) else str(chunk.content)
            chunks.append(token)
        content = "".join(chunks)

        result = TaskResult(
            agent="writer",
            content=content,
            success=True,
            metadata={"query": query, "context_sources": len(context_parts)},
        )
        logger.info("Writer completed task successfully")
    except Exception as e:
        result = TaskResult(
            agent="writer",
            content="",
            success=False,
            error=str(e),
        )
        logger.error("Writer failed: %s", e)

    return {"task_results": [result]}
