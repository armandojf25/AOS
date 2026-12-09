"""MCP Server implementation — JSON-RPC 2.0 dispatch.

Handles: server/discover, tools/list, tools/call, resources/list.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any

from src.mcp.types import MCPRequest, MCPResource, MCPResponse, MCPTool

logger = logging.getLogger(__name__)

# Protocol version per MCP spec 2026-07-28
MCP_PROTOCOL_VERSION = "2026-07-28"
SERVER_NAME = "aos-orchestrator"
SERVER_VERSION = "0.1.0"


# Agent tool definitions
AGENT_TOOLS: list[MCPTool] = [
    MCPTool(
        name="research_agent",
        description="Investigates a topic using web search and analysis. Returns structured findings.",
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Research topic or question"},
                "depth": {
                    "type": "string",
                    "enum": ["quick", "thorough", "exhaustive"],
                    "description": "Research depth level",
                },
            },
            "required": ["query"],
        },
    ),
    MCPTool(
        name="coding_agent",
        description="Writes, reviews, or debugs code. Returns code with explanation.",
        input_schema={
            "type": "object",
            "properties": {
                "task": {"type": "string", "description": "Coding task description"},
                "language": {"type": "string", "description": "Programming language"},
            },
            "required": ["task"],
        },
    ),
    MCPTool(
        name="writing_agent",
        description="Produces written content: reports, documentation, summaries.",
        input_schema={
            "type": "object",
            "properties": {
                "prompt": {"type": "string", "description": "Writing prompt or instructions"},
                "format": {
                    "type": "string",
                    "enum": ["report", "summary", "documentation", "article"],
                    "description": "Output format",
                },
            },
            "required": ["prompt"],
        },
    ),
    MCPTool(
        name="orchestrate",
        description="Run the full multi-agent orchestration pipeline. The supervisor analyzes the query and assigns specialists.",
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Task or question for the agents"},
                "max_iterations": {
                    "type": "integer",
                    "description": "Maximum review iterations (default: 3)",
                },
            },
            "required": ["query"],
        },
    ),
]

# Resources exposed via MCP
MCP_RESOURCES: list[MCPResource] = [
    MCPResource(
        uri="aos://memory/working",
        name="Working Memory",
        description="Current per-agent working memory (NATS KV)",
    ),
    MCPResource(
        uri="aos://memory/semantic",
        name="Semantic Memory",
        description="Long-term semantic memory (ChromaDB)",
    ),
    MCPResource(
        uri="aos://traces/latest",
        name="Latest Trace",
        description="Most recent orchestration run trace with cost breakdown",
    ),
    MCPResource(
        uri="aos://agents/status",
        name="Agent Status",
        description="Current status and health of all registered agents",
    ),
    MCPResource(
        uri="aos://providers/status",
        name="Provider Status",
        description="LLM provider health and circuit breaker state",
    ),
]


class MCPServer:
    """MCP Server that dispatches JSON-RPC requests.

    tools/call runs the LangGraph pipeline asynchronously via ainvoke.
    All other methods are synchronous.
    """

    def __init__(self) -> None:
        self._sync_handlers: dict[str, Any] = {
            "server/discover": self._handle_discover,
            "tools/list": self._handle_tools_list,
            "resources/list": self._handle_resources_list,
        }
        self._async_handlers: dict[str, Any] = {
            "tools/call": self._handle_tools_call,
        }

    def handle_request(self, request: MCPRequest) -> MCPResponse:
        """Dispatch a JSON-RPC request to the appropriate handler.

        For async handlers (tools/call), runs them in an event loop.
        Sync handlers run directly.
        """
        # Try sync first
        handler = self._sync_handlers.get(request.method)
        if handler is not None:
            try:
                result = handler(request.params)
                return MCPResponse.success(request.id, result)
            except Exception as e:
                logger.error("MCP handler error (%s): %s", request.method, e)
                return MCPResponse.make_error(request.id, -32603, str(e))

        # Try async
        async_handler = self._async_handlers.get(request.method)
        if async_handler is not None:
            try:
                # Run the async handler: use existing loop if available,
                # otherwise create one (for tests called from sync context).
                try:
                    loop = asyncio.get_running_loop()
                except RuntimeError:
                    loop = None

                if loop and loop.is_running():
                    import concurrent.futures
                    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                        result = pool.submit(
                            asyncio.run, async_handler(request.params)
                        ).result()
                else:
                    result = asyncio.run(async_handler(request.params))

                return MCPResponse.success(request.id, result)
            except Exception as e:
                logger.error("MCP handler error (%s): %s", request.method, e)
                return MCPResponse.make_error(request.id, -32603, str(e))

        return MCPResponse.make_error(
            request.id,
            -32601,
            f"Method not found: {request.method}",
        )

    def _handle_discover(self, params: dict) -> dict:
        """server/discover — return server capabilities."""
        return {
            "protocolVersion": MCP_PROTOCOL_VERSION,
            "serverInfo": {
                "name": SERVER_NAME,
                "version": SERVER_VERSION,
            },
            "capabilities": {
                "tools": {"listChanged": False},
                "resources": {"listChanged": False},
            },
        }

    def _handle_tools_list(self, params: dict) -> dict:
        """tools/list — return available tools (agents)."""
        return {"tools": [t.to_dict() for t in AGENT_TOOLS]}

    async def _handle_tools_call(self, params: dict) -> dict:
        """tools/call — execute a tool by running the LangGraph pipeline.

        Uses ainvoke for async agent nodes that stream via astream.
        """
        tool_name = params.get("name", "")
        arguments = params.get("arguments", {})

        valid_names = {t.name for t in AGENT_TOOLS}
        if tool_name not in valid_names:
            raise ValueError(f"Unknown tool: {tool_name}. Available: {', '.join(valid_names)}")

        query = arguments.get("query") or arguments.get("task") or arguments.get("prompt", "")
        if not query:
            raise ValueError("Missing required argument: query/task/prompt")

        # Run the real LangGraph pipeline asynchronously
        from src.graph import compile_graph

        graph = compile_graph()
        state = await graph.ainvoke({
            "query": query,
            "task_results": [],
            "iteration": 0,
            "max_iterations": arguments.get("max_iterations", 3),
            "status": "planning",
        })

        output = state.get("final_output", "No output produced.")
        status = state.get("status", "unknown")
        agents_used = state.get("assigned_agents", [])

        return {
            "content": [
                {
                    "type": "text",
                    "text": output,
                }
            ],
            "isError": status == "failed",
            "_meta": {
                "agents_used": agents_used,
                "status": status,
                "iterations": state.get("iteration", 0),
            },
        }

    def _handle_resources_list(self, params: dict) -> dict:
        """resources/list — return available resources."""
        return {"resources": [r.to_dict() for r in MCP_RESOURCES]}
