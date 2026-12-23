"""Memory lifecycle manager: accumulation, distillation, retrieval.

Coordinates the two-tier memory system:
1. Working memory (NATS KV) — fast per-task context
2. Semantic memory (ChromaDB) — long-term knowledge base

The lifecycle:
- Accumulate: each agent run adds context to working memory
- Distill: periodically compress working memory → semantic memory
- Retrieve: before each run, fetch relevant context (RAG)
- Expire: TTL on working, relevance decay on semantic
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from src.memory.semantic import SemanticMemory
from src.memory.working import WorkingMemory

logger = logging.getLogger(__name__)


@dataclass
class RetrievedContext:
    """Context retrieved from memory for an agent run."""

    working_entries: list[dict]
    semantic_entries: list[dict]
    summary: str

    @property
    def has_context(self) -> bool:
        return bool(self.working_entries or self.semantic_entries)


class MemoryManager:
    """Manages the full memory lifecycle across both tiers."""

    def __init__(self) -> None:
        self.working = WorkingMemory()
        self.semantic = SemanticMemory()

    def accumulate(
        self,
        agent_name: str,
        task_id: str,
        content: str,
        ttl_seconds: int = 3600,
    ) -> None:
        """Add context from an agent run to working memory."""
        key = f"{agent_name}:{task_id}:{self.working.size}"
        self.working.put(
            key=key,
            value=content,
            agent_name=agent_name,
            task_id=task_id,
            ttl_seconds=ttl_seconds,
        )

    def distill(self, agent_name: str) -> int:
        """Compress working memory for an agent into semantic memory.

        Takes all working memory entries for the agent, creates a summary,
        and stores it in semantic memory. Returns number of entries distilled.
        """
        entries = self.working.list_by_agent(agent_name)
        if not entries:
            return 0

        combined = "\n".join(e.value for e in entries)

        # Distill via LLM when available, fall back to extractive summary
        summary = self._summarize(combined)

        self.semantic.add(
            content=summary,
            agent_name=agent_name,
            domain="distilled",
            metadata={"source": "distillation", "entry_count": len(entries)},
        )

        # Clear working memory for this agent
        for entry in entries:
            self.working.delete(entry.key)

        logger.info(
            "Distilled %d working memory entries for %s into semantic memory",
            len(entries),
            agent_name,
        )
        return len(entries)

    def retrieve(
        self,
        query: str,
        agent_name: str | None = None,
        task_id: str | None = None,
        top_k: int = 5,
    ) -> RetrievedContext:
        """Retrieve relevant context from both memory tiers (RAG)."""
        # Working memory: get entries for this task/agent
        working_entries = []
        if task_id:
            working_entries = [e.to_dict() for e in self.working.list_by_task(task_id)]
        elif agent_name:
            working_entries = [e.to_dict() for e in self.working.list_by_agent(agent_name)]

        # Semantic memory: similarity search
        semantic_results = self.semantic.search(
            query=query,
            agent_name=agent_name,
            top_k=top_k,
        )
        semantic_entries = [
            {
                "doc_id": r.doc_id,
                "content": r.content[:200],
                "similarity": round(r.similarity, 4),
                "domain": r.domain,
            }
            for r in semantic_results
            if r.similarity > 0.1  # minimum relevance threshold
        ]

        # Build summary
        parts = []
        if working_entries:
            parts.append(f"Working memory: {len(working_entries)} entries")
        if semantic_entries:
            parts.append(f"Semantic memory: {len(semantic_entries)} relevant documents")
        summary = "; ".join(parts) if parts else "No relevant context found"

        return RetrievedContext(
            working_entries=working_entries,
            semantic_entries=semantic_entries,
            summary=summary,
        )

    def _summarize(self, text: str) -> str:
        """Summarize text using the LLM if available, else extractive."""
        try:
            from langchain_core.messages import HumanMessage, SystemMessage

            from src.models import get_chat_model

            model = get_chat_model()
            resp = model.invoke(
                [
                    SystemMessage(
                        content=(
                            "Summarize the following agent outputs "
                            "into a concise paragraph. Keep key facts."
                        )
                    ),
                    HumanMessage(content=text[:3000]),
                ]
            )
            return resp.content if isinstance(resp.content, str) else str(resp.content)
        except Exception as e:
            logger.debug("LLM summarization failed (%s), using extractive fallback", e)
            # Extractive: first sentence of each paragraph
            lines = [line.strip() for line in text.split("\n") if line.strip()]
            summary = " ".join(lines[:5])
            if len(summary) > 500:
                summary = summary[:497] + "..."
            return summary

    def clear_all(self) -> None:
        """Clear all memory."""
        self.working.clear()
        self.semantic.clear()
