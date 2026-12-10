"""Plugin type definitions."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class PluginStatus(Enum):
    LOADED = "loaded"
    RUNNING = "running"
    ERROR = "error"
    DISABLED = "disabled"


@dataclass
class PluginPermission:
    """Permission that a plugin requests."""

    name: str  # e.g., "net:read", "fs:read:/tmp", "env:API_KEY"
    reason: str = ""


@dataclass
class PluginManifest:
    """Plugin manifest (JSON format for plugin discovery)."""

    name: str
    version: str
    description: str
    author: str = ""
    wasm_path: str = ""  # path to .wasm file
    entrypoint: str = "run"  # function name
    permissions: list[PluginPermission] = field(default_factory=list)
    input_schema: dict = field(default_factory=dict)
    output_schema: dict = field(default_factory=dict)
    metadata: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "version": self.version,
            "description": self.description,
            "author": self.author,
            "entrypoint": self.entrypoint,
            "permissions": [{"name": p.name, "reason": p.reason} for p in self.permissions],
            "inputSchema": self.input_schema,
            "outputSchema": self.output_schema,
        }


@dataclass
class PluginResult:
    """Result of executing a plugin."""

    plugin_name: str
    success: bool
    output: str = ""
    error: str | None = None
    duration_ms: float = 0.0
    metadata: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "plugin": self.plugin_name,
            "success": self.success,
            "output": self.output[:500],
            "error": self.error,
            "duration_ms": round(self.duration_ms, 2),
        }
