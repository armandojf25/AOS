"""Plugin registry for managing WASM plugin lifecycle."""

from __future__ import annotations

import logging

from src.plugins.types import PluginManifest, PluginResult, PluginStatus

logger = logging.getLogger(__name__)


class PluginRegistry:
    """Registry for WASM plugins.

    Manages plugin discovery, loading, and lifecycle.
    In production: uses Wasmtime for WASI execution.
    Locally: simulates plugin execution.
    """

    def __init__(self) -> None:
        self._plugins: dict[str, PluginManifest] = {}
        self._status: dict[str, PluginStatus] = {}

    def register(self, manifest: PluginManifest) -> bool:
        """Register a plugin from its manifest."""
        if manifest.name in self._plugins:
            logger.warning("Plugin already registered: %s", manifest.name)
            return False

        self._plugins[manifest.name] = manifest
        self._status[manifest.name] = PluginStatus.LOADED
        logger.info("Plugin registered: %s v%s", manifest.name, manifest.version)
        return True

    def unregister(self, name: str) -> bool:
        """Remove a plugin."""
        if name in self._plugins:
            del self._plugins[name]
            del self._status[name]
            return True
        return False

    def get(self, name: str) -> PluginManifest | None:
        return self._plugins.get(name)

    def get_status(self, name: str) -> PluginStatus | None:
        return self._status.get(name)

    def list_plugins(self) -> list[dict]:
        """List all registered plugins with status."""
        return [
            {
                **manifest.to_dict(),
                "status": self._status.get(name, PluginStatus.DISABLED).value,
            }
            for name, manifest in self._plugins.items()
        ]

    def enable(self, name: str) -> bool:
        if name in self._status:
            self._status[name] = PluginStatus.LOADED
            return True
        return False

    def disable(self, name: str) -> bool:
        if name in self._status:
            self._status[name] = PluginStatus.DISABLED
            return True
        return False

    @property
    def size(self) -> int:
        return len(self._plugins)

    def clear(self) -> None:
        self._plugins.clear()
        self._status.clear()
