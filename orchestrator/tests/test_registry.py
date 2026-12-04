"""Tests for agent registry and hot-swap."""

import time

from src.registry import AgentRegistry, AgentStatus, AgentVersion, RegisteredAgent


def test_register_agent():
    reg = AgentRegistry()
    agent = reg.register("a1", "researcher", "Research agent")
    assert agent.name == "researcher"
    assert agent.status == AgentStatus.READY
    assert reg.size == 1


def test_deregister_agent():
    reg = AgentRegistry()
    reg.register("a1", "researcher", "Research agent")
    assert reg.deregister("a1")
    assert reg.size == 0
    assert not reg.deregister("a1")


def test_find_by_name():
    reg = AgentRegistry()
    reg.register("a1", "researcher", "v1", version=AgentVersion(1, 0, 0))
    reg.register("a2", "researcher", "v2", version=AgentVersion(2, 0, 0))
    reg.register("a3", "coder", "Coder")
    results = reg.find_by_name("researcher")
    assert len(results) == 2


def test_find_by_capability():
    reg = AgentRegistry()
    reg.register("a1", "researcher", "Research", capabilities=["web_search", "analysis"])
    reg.register("a2", "coder", "Code", capabilities=["code_generation", "debugging"])
    results = reg.find_by_capability("web_search")
    assert len(results) == 1
    assert results[0].name == "researcher"


def test_get_best_instance():
    reg = AgentRegistry()
    a1 = reg.register("a1", "researcher", "v1", version=AgentVersion(1, 0, 0))
    a2 = reg.register("a2", "researcher", "v2", version=AgentVersion(2, 0, 0))
    best = reg.get_best_instance("researcher")
    assert best is not None


def test_heartbeat():
    reg = AgentRegistry()
    reg.register("a1", "researcher", "Research")
    assert reg.heartbeat("a1")
    assert not reg.heartbeat("nonexistent")


def test_agent_health():
    agent = RegisteredAgent(
        agent_id="a1",
        name="researcher",
        description="test",
    )
    assert agent.is_healthy  # just created

    agent.last_heartbeat = time.time() - 120  # 2 minutes ago
    assert not agent.is_healthy


def test_success_rate():
    agent = RegisteredAgent(agent_id="a1", name="test", description="test")
    assert agent.success_rate == 1.0  # no tasks yet

    agent.tasks_completed = 8
    agent.tasks_failed = 2
    assert agent.success_rate == 0.8


def test_hot_swap():
    reg = AgentRegistry()
    old = reg.register("a1", "researcher", "v1", version=AgentVersion(1, 0, 0))
    new = reg.hot_swap(
        name="researcher",
        new_agent_id="a2",
        new_description="v2 improved",
        new_version=AgentVersion(2, 0, 0),
    )
    assert old.status == AgentStatus.DRAINING
    assert new.status == AgentStatus.READY
    assert new.version == AgentVersion(2, 0, 0)
    assert reg.size == 2  # both still registered (old draining)


def test_version_comparison():
    v1 = AgentVersion(1, 0, 0)
    v2 = AgentVersion(2, 0, 0)
    v1_1 = AgentVersion(1, 1, 0)
    assert v2 >= v1
    assert v1_1 >= v1
    assert not (v1 >= v2)


def test_on_change_listener():
    reg = AgentRegistry()
    events = []
    reg.on_change(lambda event, agent: events.append((event, agent.name)))
    reg.register("a1", "researcher", "Research")
    reg.deregister("a1")
    assert len(events) == 2
    assert events[0][0] == "register"
    assert events[1][0] == "deregister"


def test_agent_serialization():
    agent = RegisteredAgent(
        agent_id="a1",
        name="researcher",
        description="Research agent",
        version=AgentVersion(2, 1, 0),
        capabilities=["web_search"],
    )
    data = agent.to_dict()
    assert data["version"] == "2.1.0"
    assert data["name"] == "researcher"
    assert "web_search" in data["capabilities"]
