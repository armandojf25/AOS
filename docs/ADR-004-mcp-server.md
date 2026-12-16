# ADR-004: Native MCP Server (Model Context Protocol)

## Status
Accepted

## Context
To be usable from AI-native IDEs (Cursor, Claude Desktop), the system should expose agents as MCP tools following the 2026-07-28 spec.

## Decision
- JSON-RPC 2.0 dispatch in Python (`MCPServer` class)
- Methods: `server/discover`, `tools/list`, `tools/call`, `resources/list`
- Each agent exposed as an MCP tool with typed `inputSchema`
- Stateless Streamable HTTP transport
- Example configs for Cursor (`.cursor/mcp.json.example`)

## Consequences
- **Positive**: AOS is usable from any MCP-compatible client
- **Positive**: Agents are composable by external AI models
- **Trade-off**: Rust gateway will proxy MCP requests to Python handler
