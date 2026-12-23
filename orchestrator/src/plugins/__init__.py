"""WASM Plugin System for sandboxed tool extensions.

Provides:
- Plugin manifest format (JSON)
- Plugin registry for loading/discovering plugins
- Sandbox interface for running WASM modules
"""

from src.plugins.registry import PluginRegistry
from src.plugins.sandbox import PluginSandbox
from src.plugins.types import PluginManifest, PluginResult

__all__ = ["PluginManifest", "PluginRegistry", "PluginResult", "PluginSandbox"]
