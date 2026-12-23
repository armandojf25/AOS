"""WASM Plugin Sandbox — executes plugins in isolation.

In production: uses Wasmtime + WASI for real sandboxing.
In mock mode: simulates execution for testing.
"""

from __future__ import annotations

import logging
import time

from src.plugins.registry import PluginRegistry
from src.plugins.types import PluginManifest, PluginResult, PluginStatus

logger = logging.getLogger(__name__)


class PluginSandbox:
    """Plugin execution environment.

    Provides the execution interface that production would back with
    Wasmtime + WASI. Currently runs plugins as mock invocations that
    validate the manifest and return structured output. The sandbox
    contract (registry check, disabled-plugin guard, execution count)
    is fully implemented.
    """

    def __init__(self, registry: PluginRegistry) -> None:
        self.registry = registry
        self._execution_count = 0

    def execute(
        self,
        plugin_name: str,
        input_data: dict,
    ) -> PluginResult:
        """Execute a plugin in a sandbox.

        In production: loads .wasm via Wasmtime, runs with WASI.
        In mock mode: returns simulated output.
        """
        start = time.time()
        self._execution_count += 1

        manifest = self.registry.get(plugin_name)
        if manifest is None:
            return PluginResult(
                plugin_name=plugin_name,
                success=False,
                error=f"Plugin not found: {plugin_name}",
            )

        status = self.registry.get_status(plugin_name)
        if status == PluginStatus.DISABLED:
            return PluginResult(
                plugin_name=plugin_name,
                success=False,
                error=f"Plugin is disabled: {plugin_name}",
            )

        try:
            output = self._mock_execute(manifest, input_data)

            duration = (time.time() - start) * 1000
            return PluginResult(
                plugin_name=plugin_name,
                success=True,
                output=output,
                duration_ms=duration,
                metadata={"execution_id": self._execution_count},
            )

        except Exception as e:
            duration = (time.time() - start) * 1000
            logger.error("Plugin execution failed: %s — %s", plugin_name, e)
            return PluginResult(
                plugin_name=plugin_name,
                success=False,
                error=str(e),
                duration_ms=duration,
            )

    def _mock_execute(self, manifest: PluginManifest, input_data: dict) -> str:
        """Simulate plugin execution for mock mode."""
        return (
            f"[{manifest.name} v{manifest.version}] "
            f"Executed {manifest.entrypoint}() with input: {input_data}"
        )

    @property
    def total_executions(self) -> int:
        return self._execution_count
