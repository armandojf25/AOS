"""Tests for WASM plugin system."""

from src.plugins.types import PluginManifest, PluginPermission, PluginResult, PluginStatus
from src.plugins.registry import PluginRegistry
from src.plugins.sandbox import PluginSandbox


def make_manifest(name: str = "test-plugin", version: str = "1.0.0") -> PluginManifest:
    return PluginManifest(
        name=name,
        version=version,
        description=f"Test plugin {name}",
        author="test",
        entrypoint="run",
        permissions=[PluginPermission("net:read", "Needs HTTP access")],
    )


# --- Registry Tests ---


def test_register_plugin():
    reg = PluginRegistry()
    m = make_manifest()
    assert reg.register(m)
    assert reg.size == 1


def test_register_duplicate():
    reg = PluginRegistry()
    m = make_manifest()
    reg.register(m)
    assert not reg.register(m)


def test_unregister_plugin():
    reg = PluginRegistry()
    reg.register(make_manifest())
    assert reg.unregister("test-plugin")
    assert reg.size == 0


def test_get_plugin():
    reg = PluginRegistry()
    reg.register(make_manifest("my-tool"))
    p = reg.get("my-tool")
    assert p is not None
    assert p.name == "my-tool"


def test_list_plugins():
    reg = PluginRegistry()
    reg.register(make_manifest("p1"))
    reg.register(make_manifest("p2"))
    plugins = reg.list_plugins()
    assert len(plugins) == 2
    assert all("status" in p for p in plugins)


def test_enable_disable():
    reg = PluginRegistry()
    reg.register(make_manifest())
    assert reg.disable("test-plugin")
    assert reg.get_status("test-plugin") == PluginStatus.DISABLED
    assert reg.enable("test-plugin")
    assert reg.get_status("test-plugin") == PluginStatus.LOADED


# --- Sandbox Tests ---


def test_sandbox_execute():
    reg = PluginRegistry()
    reg.register(make_manifest("calc"))
    sandbox = PluginSandbox(reg)
    result = sandbox.execute("calc", {"x": 1, "y": 2})
    assert result.success
    assert "calc" in result.output
    assert result.duration_ms >= 0


def test_sandbox_plugin_not_found():
    reg = PluginRegistry()
    sandbox = PluginSandbox(reg)
    result = sandbox.execute("nonexistent", {})
    assert not result.success
    assert "not found" in result.error


def test_sandbox_disabled_plugin():
    reg = PluginRegistry()
    reg.register(make_manifest("disabled-tool"))
    reg.disable("disabled-tool")
    sandbox = PluginSandbox(reg)
    result = sandbox.execute("disabled-tool", {})
    assert not result.success
    assert "disabled" in result.error


def test_sandbox_execution_count():
    reg = PluginRegistry()
    reg.register(make_manifest("tool"))
    sandbox = PluginSandbox(reg)
    sandbox.execute("tool", {})
    sandbox.execute("tool", {})
    sandbox.execute("tool", {})
    assert sandbox.total_executions == 3


def test_manifest_serialization():
    m = make_manifest("web-search", "2.1.0")
    data = m.to_dict()
    assert data["name"] == "web-search"
    assert data["version"] == "2.1.0"
    assert len(data["permissions"]) == 1


def test_result_serialization():
    r = PluginResult(
        plugin_name="test",
        success=True,
        output="Result data " * 100,
        duration_ms=42.5,
    )
    data = r.to_dict()
    assert len(data["output"]) <= 500
    assert data["duration_ms"] == 42.5
