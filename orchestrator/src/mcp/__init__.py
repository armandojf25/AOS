"""MCP (Model Context Protocol) Server — spec 2026-07-28.

Exposes AOS agents as MCP tools usable from Cursor, Claude, ChatGPT.
Implements: server/discover, tools/list, tools/call, resources/list.
Stateless JSON-RPC over HTTP (Streamable HTTP transport).
"""

from src.mcp.server import MCPServer
from src.mcp.types import MCPRequest, MCPResource, MCPResponse, MCPTool

__all__ = ["MCPRequest", "MCPResource", "MCPResponse", "MCPServer", "MCPTool"]
