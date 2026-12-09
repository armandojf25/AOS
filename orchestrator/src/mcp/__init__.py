"""MCP (Model Context Protocol) Server — spec 2026-07-28.

Exposes AOS agents as MCP tools usable from Cursor, Claude, ChatGPT.
Implements: server/discover, tools/list, tools/call, resources/list.
Stateless JSON-RPC over HTTP (Streamable HTTP transport).
"""

from src.mcp.server import MCPServer
from src.mcp.types import MCPRequest, MCPResponse, MCPTool, MCPResource

__all__ = ["MCPServer", "MCPRequest", "MCPResponse", "MCPTool", "MCPResource"]
