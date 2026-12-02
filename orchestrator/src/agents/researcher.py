"""Researcher agent — web search and information gathering."""

from __future__ import annotations

import logging

from langchain_core.messages import HumanMessage, SystemMessage

from src.models import get_chat_model
from src.state import AgentState, TaskResult

logger = logging.getLogger(__name__)

RESEARCHER_PROMPT = """\
You are a Research Specialist. Your job is to investigate topics thoroughly
and provide well-sourced findings.

Guidelines:
- Present findings in a structured format with numbered points
- Cite types of sources consulted (even if simulated)
- Identify key trends, facts, and perspectives
- Note any areas of uncertainty or conflicting information
- Be thorough but concise
"""


async def researcher_node(state: AgentState) -> dict:
    """Execute research task and return findings.

    Uses async streaming (astream) for token-level output when
    supported by the model. Retrieves relevant context from memory
    before the LLM call, and stores the result back for future runs.
    """
    from src.memory.manager import MemoryManager

    model = get_chat_model()
    query = state["query"]

    # Retrieve context from memory (RAG)
    memory = MemoryManager()
    ctx = memory.retrieve(query, agent_name="researcher")
    context_block = ""
    if ctx.has_context:
        parts = [e.get("content", "") for e in ctx.semantic_entries[:3]]
        if parts:
            context_block = (
                "\n\nRelevant context from previous sessions:\n"
                + "\n".join(f"- {p}" for p in parts)
            )

    messages = [
        SystemMessage(content=RESEARCHER_PROMPT),
        HumanMessage(content=f"Research the following topic thoroughly: {query}{context_block}"),
    ]

    try:
        # Stream tokens for lower TTFT, accumulate full content
        chunks: list[str] = []
        async for chunk in model.astream(messages):
            token = chunk.content if isinstance(chunk.content, str) else str(chunk.content)
            chunks.append(token)
        content = "".join(chunks)

        # Store result in working memory for this run
        task_id = state.get("plan", [{}])[0].get("task", query)[:50]
        memory.accumulate("researcher", task_id, content)

        result = TaskResult(
            agent="researcher",
            content=content,
            success=True,
            metadata={"query": query, "memory_context": ctx.summary},
        )
        logger.info("Researcher completed task (memory: %s)", ctx.summary)
    except Exception as e:
        result = TaskResult(
            agent="researcher",
            content="",
            success=False,
            error=str(e),
        )
        logger.error("Researcher failed: %s", e)

    return {"task_results": [result]}
