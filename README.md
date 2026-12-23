# AOS — Agent Orchestration System

Multi-agent orchestration system with a polyglot architecture:
**Python** (LangGraph) for agent logic, **Rust** (Axum + async-nats) for the
gateway and worker, **NATS** JetStream as the messaging backbone.

Built as a learning project to explore how LangGraph, Rust async, and NATS
fit together in a realistic agent pipeline. Works fully offline with mock
LLM responses — add an API key when you want real model calls.

---

## Architecture

```
┌───────────────────────────────────────────────────────────────────────┐
│                           FRONTENDS                                   │
│  ┌─────────────────┐    ┌───────────────────────────────────────┐    │
│  │  Streamlit       │    │  React 19 + React Flow                │    │
│  │  (Ops / Debug)   │    │  (Live Agent Graph Visualization)     │    │
│  └───────┬─────────┘    └──────────────────┬────────────────────┘    │
│          │  SSE / REST                      │  SSE + WebSocket        │
└──────────┼──────────────────────────────────┼────────────────────────┘
           │                                  │
┌──────────▼──────────────────────────────────▼────────────────────────┐
│         🦀 Rust Gateway (Axum + Tower)                                │
│  REST API  ·  SSE fan-out  ·  MCP Server  ·  WASM plugin host        │
│  /api/v1/tasks  ·  /api/v1/agents  ·  /api/v1/costs  ·  /mcp        │
└─────────────────────────────┬────────────────────────────────────────┘
                              │
┌─────────────────────────────▼────────────────────────────────────────┐
│                    NATS (unified backbone)                            │
│  JetStream task queues  ·  KV state/config  ·  Core Pub/Sub events   │
└─────────────────────────┬────────────────────────────────────────────┘
                          │
┌─────────────────────────▼────────────────────────────────────────────┐
│  🦀 Rust Worker Sidecar           🐍 Python Agent Processes          │
│  ┌─────────────────────┐          ┌─────────────────────────────┐   │
│  │ NATS JetStream pull │  UDS     │ LangGraph StateGraph         │   │
│  │ Explicit ACK/NAK    │◄─IPC──►│ Supervisor → Specialists     │   │
│  │ Health heartbeats   │ MsgPack  │ Reviewer → Loop | Complete   │   │
│  │ NATS Service reg    │          │ Memory · HITL · Tracing      │   │
│  └─────────────────────┘          └─────────────────────────────┘   │
└──────────────────────────────────────────────────────────────────────┘
        │                                     │
  ┌─────▼─────┐  ┌──────────┐  ┌─────────────▼──────────┐
  │ PostgreSQL │  │ ChromaDB │  │ OpenTelemetry GenAI     │
  │ checkpoints│  │ semantic │  │ traces + cost accounting│
  │ audit+cost │  │ memory   │  │ → Langfuse              │
  └────────────┘  └──────────┘  └─────────────────────────┘
```

## What's interesting here

- **MCP Server** — agents exposed as tools (spec 2026-07-28), connectable from Cursor/Claude
- **Eval harness** — 25-task suite with deterministic + keyword graders
- **Cost tracking** — per-span pricing, breakdown by agent and model
- **Multi-provider fallback** — OpenAI → Anthropic → Ollama → mock, with circuit breaker
- **NATS for everything** — task queues, KV state, pub/sub events, no Redis needed
- **Counterfactual replay** — fork a checkpoint, change the model, re-run, compare
- **WASM plugin system** — sandboxed tool execution (Wasmtime-ready)

## Stack

**Python side:** LangGraph, OpenAI/Anthropic/Ollama, ChromaDB, OpenTelemetry, Streamlit
**Rust side:** Axum, Tower, async-nats, Tokio, Tonic (gRPC)
**Infrastructure:** NATS JetStream, PostgreSQL, Docker Compose

## Getting started

You need Docker, Rust 1.83+, and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/armandojf25/AOS.git && cd AOS
make infra         # PostgreSQL + NATS + ChromaDB
make dev           # Python deps
make test          # all tests
```

Run the components individually:

```bash
cargo run --bin aos-gateway    # :8080
cargo run --bin aos-sidecar
cd orchestrator && uv run python -m src "Research AI agents"
```

No API keys needed — runs in mock mode by default. Set `OPENAI_API_KEY` for real models.

## Layout

```
gateway/           Rust API gateway (Axum + Tower)
sidecar/           Rust NATS worker — pulls tasks, calls Python via UDS
orchestrator/      Python LangGraph agents + evals + MCP server
  src/agents/      supervisor, researcher, coder, writer, reviewer
  src/memory/      working memory (NATS KV) + semantic (ChromaDB)
  src/mcp/         MCP JSON-RPC server
  src/evals/       eval runner + 25-task suite
  tests/           ~140 Python tests
frontend/          Streamlit ops dashboard + React Flow visualization
infra/             docker-compose, NATS config, DB schema
docs/              ADRs, security policy
proto/             gRPC service definitions
```

## Docs

- [ADR-001: Polyglot Architecture](docs/ADR-001-polyglot-architecture.md) — why Rust + Python
- [ADR-002: NATS Backbone](docs/ADR-002-nats-unified-backbone.md) — why NATS instead of Redis
- [ADR-003: Multi-Provider Fallback](docs/ADR-003-multi-provider-fallback.md)
- [ADR-004: MCP Server](docs/ADR-004-mcp-server.md)
- [Security](docs/SECURITY.md)

## License

MIT
