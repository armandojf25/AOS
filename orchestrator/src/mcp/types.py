"""MCP type definitions — JSON-RPC 2.0 structures."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class MCPRequest:
    """JSON-RPC 2.0 request."""

    jsonrpc: str = "2.0"
    id: str | int = 0
    method: str = ""
    params: dict = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict) -> MCPRequest:
        return cls(
            jsonrpc=data.get("jsonrpc", "2.0"),
            id=data.get("id", 0),
            method=data.get("method", ""),
            params=data.get("params", {}),
        )


@dataclass
class MCPResponse:
    """JSON-RPC 2.0 response."""

    jsonrpc: str = "2.0"
    id: str | int = 0
    result: dict | None = None
    error_data: dict | None = None

    def to_dict(self) -> dict:
        d: dict = {"jsonrpc": self.jsonrpc, "id": self.id}
        if self.error_data is not None:
            d["error"] = self.error_data
        else:
            d["result"] = self.result or {}
        return d

    @classmethod
    def success(cls, id: str | int, result: dict) -> MCPResponse:
        return cls(id=id, result=result)

    @classmethod
    def make_error(cls, id: str | int, code: int, message: str) -> MCPResponse:
        return cls(id=id, error_data={"code": code, "message": message})


@dataclass
class MCPToolInputProperty:
    """A single property in a tool's input schema."""

    type: str = "string"
    description: str = ""
    enum: list[str] | None = None

    def to_dict(self) -> dict:
        d: dict = {"type": self.type, "description": self.description}
        if self.enum:
            d["enum"] = self.enum
        return d


@dataclass
class MCPTool:
    """An MCP tool definition (agent exposed as a tool)."""

    name: str
    description: str
    input_schema: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.input_schema,
        }


@dataclass
class MCPResource:
    """An MCP resource (memory, traces, state)."""

    uri: str
    name: str
    description: str
    mime_type: str = "application/json"

    def to_dict(self) -> dict:
        return {
            "uri": self.uri,
            "name": self.name,
            "description": self.description,
            "mimeType": self.mime_type,
        }
