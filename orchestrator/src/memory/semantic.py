"""Semantic memory tier — ChromaDB vector store with in-memory fallback.

Tries to connect to ChromaDB on init. If unavailable, falls back to
an in-memory keyword-overlap implementation. This means the full
pipeline always works (zero external deps) but upgrades transparently
when ChromaDB is running.
"""

from __future__ import annotations

import hashlib
import logging
import time
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class SemanticEntry:
    """A document stored in semantic memory."""

    doc_id: str
    content: str
    agent_name: str
    domain: str = "general"
    metadata: dict = field(default_factory=dict)
    timestamp: float = 0.0
    similarity: float = 0.0  # filled on retrieval

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = time.time()
        if not self.doc_id:
            self.doc_id = hashlib.sha256(self.content.encode()).hexdigest()[:16]


def _try_connect_chroma(host: str, port: int):
    """Attempt to connect to ChromaDB. Returns (client, collection) or (None, None)."""
    try:
        import chromadb

        client = chromadb.HttpClient(host=host, port=port)
        client.heartbeat()  # will raise if unreachable
        collection = client.get_or_create_collection(
            name="aos_semantic_memory",
            metadata={"hnsw:space": "cosine"},
        )
        logger.info("ChromaDB connected at %s:%d (collection: aos_semantic_memory)", host, port)
        return client, collection
    except Exception as e:
        logger.info("ChromaDB unavailable (%s) — using in-memory fallback", e)
        return None, None


class SemanticMemory:
    """Semantic memory with ChromaDB backend and in-memory fallback.

    On init, tries to reach ChromaDB. If the server is running, all
    operations go through real vector search. Otherwise, a local dict
    with keyword-overlap similarity is used.
    """

    def __init__(self, chroma_host: str = "localhost", chroma_port: int = 8000) -> None:
        self._chroma_client, self._collection = _try_connect_chroma(chroma_host, chroma_port)
        self._fallback: dict[str, SemanticEntry] = {}

    @property
    def uses_chromadb(self) -> bool:
        return self._collection is not None

    # ── Write ────────────────────────────────────────────────

    def add(
        self,
        content: str,
        agent_name: str,
        domain: str = "general",
        doc_id: str | None = None,
        metadata: dict | None = None,
    ) -> SemanticEntry:
        """Add a document to semantic memory."""
        entry = SemanticEntry(
            doc_id=doc_id or "",
            content=content,
            agent_name=agent_name,
            domain=domain,
            metadata=metadata or {},
        )

        if self._collection is not None:
            self._collection.upsert(
                ids=[entry.doc_id],
                documents=[entry.content],
                metadatas=[
                    {
                        "agent_name": agent_name,
                        "domain": domain,
                        "timestamp": str(entry.timestamp),
                        **(metadata or {}),
                    }
                ],
            )
        else:
            self._fallback[entry.doc_id] = entry

        logger.debug(
            "Semantic memory ADD: %s (%s/%s) [chroma=%s]",
            entry.doc_id,
            agent_name,
            domain,
            self.uses_chromadb,
        )
        return entry

    # ── Search ───────────────────────────────────────────────

    def search(
        self,
        query: str,
        agent_name: str | None = None,
        domain: str | None = None,
        top_k: int = 5,
    ) -> list[SemanticEntry]:
        """Search for similar documents via ChromaDB or keyword fallback."""
        if self._collection is not None:
            return self._search_chroma(query, agent_name, domain, top_k)
        return self._search_fallback(query, agent_name, domain, top_k)

    def _search_chroma(
        self, query: str, agent_name: str | None, domain: str | None, top_k: int
    ) -> list[SemanticEntry]:
        where_filter: dict | None = None
        conditions = []
        if agent_name:
            conditions.append({"agent_name": {"$eq": agent_name}})
        if domain:
            conditions.append({"domain": {"$eq": domain}})

        if len(conditions) == 1:
            where_filter = conditions[0]
        elif len(conditions) > 1:
            where_filter = {"$and": conditions}

        try:
            results = self._collection.query(
                query_texts=[query],
                n_results=top_k,
                where=where_filter,
            )
        except Exception as e:
            logger.warning("ChromaDB query failed (%s), falling back to keyword search", e)
            return self._search_fallback(query, agent_name, domain, top_k)

        entries: list[SemanticEntry] = []
        if results and results["ids"] and results["ids"][0]:
            for i, doc_id in enumerate(results["ids"][0]):
                content = results["documents"][0][i] if results["documents"] else ""
                meta = results["metadatas"][0][i] if results["metadatas"] else {}
                distance = results["distances"][0][i] if results["distances"] else 1.0
                similarity = max(0.0, 1.0 - distance)  # cosine distance → similarity

                entries.append(
                    SemanticEntry(
                        doc_id=doc_id,
                        content=content,
                        agent_name=meta.get("agent_name", ""),
                        domain=meta.get("domain", "general"),
                        metadata=meta,
                        similarity=similarity,
                    )
                )
        return entries

    def _search_fallback(
        self, query: str, agent_name: str | None, domain: str | None, top_k: int
    ) -> list[SemanticEntry]:
        """Keyword-overlap similarity for when ChromaDB is unavailable."""
        query_words = set(query.lower().split())
        results: list[tuple[float, SemanticEntry]] = []

        for doc in self._fallback.values():
            if agent_name and doc.agent_name != agent_name:
                continue
            if domain and doc.domain != domain:
                continue

            doc_words = set(doc.content.lower().split())
            if not query_words or not doc_words:
                similarity = 0.0
            else:
                overlap = len(query_words & doc_words)
                similarity = overlap / max(len(query_words | doc_words), 1)

            doc.similarity = similarity
            results.append((similarity, doc))

        results.sort(key=lambda x: x[0], reverse=True)
        return [entry for _, entry in results[:top_k]]

    # ── CRUD ─────────────────────────────────────────────────

    def get(self, doc_id: str) -> SemanticEntry | None:
        if self._collection is not None:
            try:
                result = self._collection.get(ids=[doc_id])
                if result["ids"]:
                    meta = result["metadatas"][0] if result["metadatas"] else {}
                    return SemanticEntry(
                        doc_id=doc_id,
                        content=result["documents"][0] if result["documents"] else "",
                        agent_name=meta.get("agent_name", ""),
                        domain=meta.get("domain", "general"),
                        metadata=meta,
                    )
            except Exception:
                pass
            return None
        return self._fallback.get(doc_id)

    def delete(self, doc_id: str) -> bool:
        if self._collection is not None:
            try:
                self._collection.delete(ids=[doc_id])
                return True
            except Exception:
                return False
        if doc_id in self._fallback:
            del self._fallback[doc_id]
            return True
        return False

    def list_by_agent(self, agent_name: str) -> list[SemanticEntry]:
        if self._collection is not None:
            try:
                results = self._collection.get(where={"agent_name": {"$eq": agent_name}})
                return [
                    SemanticEntry(
                        doc_id=results["ids"][i],
                        content=results["documents"][i] if results["documents"] else "",
                        agent_name=agent_name,
                        metadata=results["metadatas"][i] if results["metadatas"] else {},
                    )
                    for i in range(len(results["ids"]))
                ]
            except Exception:
                return []
        return [d for d in self._fallback.values() if d.agent_name == agent_name]

    def clear(self) -> None:
        if self._chroma_client is not None:
            try:
                self._chroma_client.delete_collection("aos_semantic_memory")
                self._collection = self._chroma_client.get_or_create_collection(
                    name="aos_semantic_memory",
                    metadata={"hnsw:space": "cosine"},
                )
            except Exception:
                pass
        self._fallback.clear()

    @property
    def size(self) -> int:
        if self._collection is not None:
            try:
                return self._collection.count()
            except Exception:
                return 0
        return len(self._fallback)
