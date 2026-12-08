"""Tests for two-tier memory system."""

import time

import pytest

from src.memory.working import MemoryEntry, WorkingMemory
from src.memory.semantic import SemanticMemory, SemanticEntry
from src.memory.manager import MemoryManager


@pytest.fixture(autouse=True)
def mock_mode(monkeypatch):
    monkeypatch.setattr("src.models.settings.mock_mode", True)


# --- Working Memory Tests ---


def test_working_memory_put_get():
    wm = WorkingMemory()
    entry = wm.put("k1", "value1", "agent-a")
    assert entry.revision > 0
    result = wm.get("k1")
    assert result is not None
    assert result.value == "value1"
    assert result.agent_name == "agent-a"


def test_working_memory_delete():
    wm = WorkingMemory()
    wm.put("k1", "value1", "agent-a")
    assert wm.delete("k1")
    assert wm.get("k1") is None
    assert not wm.delete("k1")


def test_working_memory_ttl_expiration():
    wm = WorkingMemory()
    entry = wm.put("k1", "value1", "agent-a", ttl_seconds=0)
    # Should be immediately expired with TTL=0
    entry.timestamp = time.time() - 1
    assert entry.is_expired()
    result = wm.get("k1")
    assert result is None


def test_working_memory_list_by_agent():
    wm = WorkingMemory()
    wm.put("k1", "v1", "agent-a")
    wm.put("k2", "v2", "agent-a")
    wm.put("k3", "v3", "agent-b")
    assert len(wm.list_by_agent("agent-a")) == 2
    assert len(wm.list_by_agent("agent-b")) == 1


def test_working_memory_list_by_task():
    wm = WorkingMemory()
    wm.put("k1", "v1", "agent-a", task_id="t1")
    wm.put("k2", "v2", "agent-a", task_id="t1")
    wm.put("k3", "v3", "agent-a", task_id="t2")
    assert len(wm.list_by_task("t1")) == 2
    assert len(wm.list_by_task("t2")) == 1


def test_working_memory_size():
    wm = WorkingMemory()
    assert wm.size == 0
    wm.put("k1", "v1", "agent-a")
    wm.put("k2", "v2", "agent-a")
    assert wm.size == 2


# --- Semantic Memory Tests ---


def test_semantic_memory_add_search():
    sm = SemanticMemory()
    sm.add("Python is a programming language", "researcher")
    sm.add("Rust is a systems programming language", "researcher")
    sm.add("Cooking recipes for dinner", "writer")

    results = sm.search("programming language", agent_name="researcher")
    assert len(results) > 0
    assert results[0].similarity > 0


def test_semantic_memory_filter_by_domain():
    sm = SemanticMemory()
    sm.add("doc in general", "agent-a", domain="general")
    sm.add("doc in code", "agent-a", domain="code")

    results = sm.search("doc", domain="code")
    assert len(results) == 1
    assert results[0].domain == "code"


def test_semantic_memory_delete():
    sm = SemanticMemory()
    entry = sm.add("some content", "agent-a")
    assert sm.delete(entry.doc_id)
    assert sm.get(entry.doc_id) is None


def test_semantic_memory_size():
    sm = SemanticMemory()
    assert sm.size == 0
    sm.add("content 1", "agent-a")
    sm.add("content 2", "agent-a")
    assert sm.size == 2


# --- Memory Manager Tests ---


def test_manager_accumulate_retrieve():
    mgr = MemoryManager()
    mgr.accumulate("researcher", "task-1", "Found results about Python")
    mgr.accumulate("researcher", "task-1", "Python 3.13 supports JIT")

    ctx = mgr.retrieve("Python", agent_name="researcher", task_id="task-1")
    assert ctx.has_context
    assert len(ctx.working_entries) == 2
    assert "Working memory" in ctx.summary


def test_manager_distill():
    mgr = MemoryManager()
    mgr.accumulate("researcher", "task-1", "Result A")
    mgr.accumulate("researcher", "task-1", "Result B")
    mgr.accumulate("researcher", "task-1", "Result C")

    count = mgr.distill("researcher")
    assert count == 3
    assert mgr.working.size == 0  # working memory cleared
    assert mgr.semantic.size == 1  # one distilled document


def test_manager_full_lifecycle():
    mgr = MemoryManager()

    # 1. Accumulate during run
    mgr.accumulate("researcher", "t1", "AI research about transformers")
    mgr.accumulate("coder", "t1", "Implemented transformer module in Rust")

    assert mgr.working.size == 2

    # 2. Distill researcher's working memory into semantic
    count = mgr.distill("researcher")
    assert count == 1  # one researcher entry distilled
    assert mgr.working.list_by_agent("researcher") == []  # cleared
    assert mgr.semantic.size == 1  # one distilled document exists

    # 3. Coder's working memory still intact
    assert len(mgr.working.list_by_agent("coder")) == 1

    # 4. Semantic search finds the distilled content
    results = mgr.semantic.list_by_agent("researcher")
    assert len(results) == 1


def test_manager_clear():
    mgr = MemoryManager()
    mgr.accumulate("agent-a", "t1", "some data")
    mgr.semantic.add("other data", "agent-b")
    mgr.clear_all()
    assert mgr.working.size == 0
    assert mgr.semantic.size == 0
