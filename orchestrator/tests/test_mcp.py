"""Tests for MCP Server — spec conformance."""

from src.mcp.server import AGENT_TOOLS, MCP_PROTOCOL_VERSION, MCP_RESOURCES, MCPServer
from src.mcp.types import MCPRequest, MCPResponse


def make_request(method: str, params: dict | None = None) -> MCPRequest:
    return MCPRequest(id=1, method=method, params=params or {})


class TestMCPDiscover:
    def test_returns_protocol_version(self):
        server = MCPServer()
        resp = server.handle_request(make_request("server/discover"))
        assert resp.error_data is None
        assert resp.result["protocolVersion"] == MCP_PROTOCOL_VERSION

    def test_returns_server_info(self):
        server = MCPServer()
        resp = server.handle_request(make_request("server/discover"))
        assert resp.result["serverInfo"]["name"] == "aos-orchestrator"
        assert "version" in resp.result["serverInfo"]

    def test_returns_capabilities(self):
        server = MCPServer()
        resp = server.handle_request(make_request("server/discover"))
        caps = resp.result["capabilities"]
        assert "tools" in caps
        assert "resources" in caps


class TestMCPToolsList:
    def test_returns_tools(self):
        server = MCPServer()
        resp = server.handle_request(make_request("tools/list"))
        assert resp.error_data is None
        tools = resp.result["tools"]
        assert len(tools) == len(AGENT_TOOLS)

    def test_tool_has_required_fields(self):
        server = MCPServer()
        resp = server.handle_request(make_request("tools/list"))
        for tool in resp.result["tools"]:
            assert "name" in tool
            assert "description" in tool
            assert "inputSchema" in tool

    def test_research_agent_schema(self):
        server = MCPServer()
        resp = server.handle_request(make_request("tools/list"))
        research = next(t for t in resp.result["tools"] if t["name"] == "research_agent")
        schema = research["inputSchema"]
        assert "query" in schema["properties"]
        assert "query" in schema["required"]

    def test_orchestrate_tool_exists(self):
        server = MCPServer()
        resp = server.handle_request(make_request("tools/list"))
        names = [t["name"] for t in resp.result["tools"]]
        assert "orchestrate" in names


class TestMCPToolsCall:
    def test_call_valid_tool(self, monkeypatch):
        """tools/call invokes the real LangGraph pipeline."""
        monkeypatch.setattr("src.config.settings.mock_mode", True)
        from src.models import MockChatModel

        MockChatModel._review_call_count = 100  # auto-approve

        server = MCPServer()
        resp = server.handle_request(
            make_request(
                "tools/call",
                {
                    "name": "research_agent",
                    "arguments": {"query": "What is LangGraph?"},
                },
            )
        )
        assert resp.error_data is None
        assert resp.result["isError"] is False
        text = resp.result["content"][0]["text"]
        assert len(text) > 20  # real graph output, not a stub
        assert resp.result["_meta"]["status"] == "completed"

    def test_call_invalid_tool(self):
        server = MCPServer()
        resp = server.handle_request(
            make_request(
                "tools/call",
                {
                    "name": "nonexistent_tool",
                    "arguments": {},
                },
            )
        )
        assert resp.error_data is not None

    def test_call_missing_query(self):
        server = MCPServer()
        resp = server.handle_request(
            make_request(
                "tools/call",
                {
                    "name": "research_agent",
                    "arguments": {},
                },
            )
        )
        assert resp.error_data is not None

    def test_call_orchestrate(self, monkeypatch):
        monkeypatch.setattr("src.config.settings.mock_mode", True)
        from src.models import MockChatModel

        MockChatModel._review_call_count = 100

        server = MCPServer()
        resp = server.handle_request(
            make_request(
                "tools/call",
                {
                    "name": "orchestrate",
                    "arguments": {"query": "Build a web scraper"},
                },
            )
        )
        assert resp.error_data is None
        assert resp.result["_meta"]["agents_used"]  # supervisor assigned agents


class TestMCPResourcesList:
    def test_returns_resources(self):
        server = MCPServer()
        resp = server.handle_request(make_request("resources/list"))
        assert resp.error_data is None
        resources = resp.result["resources"]
        assert len(resources) == len(MCP_RESOURCES)

    def test_resource_has_required_fields(self):
        server = MCPServer()
        resp = server.handle_request(make_request("resources/list"))
        for res in resp.result["resources"]:
            assert "uri" in res
            assert "name" in res
            assert "description" in res


class TestMCPErrors:
    def test_unknown_method(self):
        server = MCPServer()
        resp = server.handle_request(make_request("unknown/method"))
        assert resp.error_data is not None
        assert resp.error_data["code"] == -32601

    def test_jsonrpc_response_format(self):
        server = MCPServer()
        resp = server.handle_request(make_request("server/discover"))
        data = resp.to_dict()
        assert data["jsonrpc"] == "2.0"
        assert data["id"] == 1
        assert "result" in data


class TestMCPTypes:
    def test_request_from_dict(self):
        req = MCPRequest.from_dict(
            {
                "jsonrpc": "2.0",
                "id": 42,
                "method": "tools/list",
                "params": {},
            }
        )
        assert req.id == 42
        assert req.method == "tools/list"

    def test_response_success(self):
        resp = MCPResponse.success(1, {"data": "test"})
        assert resp.result == {"data": "test"}
        assert resp.error_data is None

    def test_response_error(self):
        resp = MCPResponse.make_error(1, -32600, "Invalid request")
        assert resp.error_data is not None
        assert resp.error_data["code"] == -32600
        assert resp.result is None
