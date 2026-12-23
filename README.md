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
  │ audit+cost │  │ memory   │  │ → OTLP (see below)     │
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
**Rust side:** Axum, Tower, async-nats, Tokio, Tonic (gRPC), tracing-opentelemetry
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

## Observability

Both the Rust gateway and the Python orchestrator export traces via
[OpenTelemetry](https://opentelemetry.io/) using the OTLP protocol.
The backend is chosen entirely through env vars — no code changes needed.

**Without any env vars** tracing still works internally (cost accounting,
span records), it just doesn't export anywhere.

### Datadog

The [Datadog Agent](https://docs.datadoghq.com/opentelemetry/otlp_ingest_in_the_agent/)
receives OTLP directly on port 4317 when `otlp_config.receiver` is enabled.

```bash
# datadog-agent config (datadog.yaml)
#   otlp_config:
#     receiver:
#       protocols:
#         grpc:
#           endpoint: 0.0.0.0:4317

export OTEL_EXPORTER_OTLP_ENDPOINT="http://localhost:4317"
export OTEL_SERVICE_NAME="aos-gateway"   # or aos-orchestrator

cargo run --bin aos-gateway
```

Traces appear in Datadog APM → Traces, with `gen_ai.*` attributes on each span.

### Dynatrace

Dynatrace accepts OTLP over HTTP with an API token
([docs](https://docs.dynatrace.com/docs/extend-dynatrace/opentelemetry/getting-started/otlp-export)).

```bash
export OTEL_EXPORTER_OTLP_ENDPOINT="https://{your-env-id}.live.dynatrace.com/api/v2/otlp"
export OTEL_EXPORTER_OTLP_HEADERS="Authorization=Api-Token dt0c01.XXXXXXXX"
export OTEL_EXPORTER_OTLP_PROTOCOL="http/protobuf"
export OTEL_SERVICE_NAME="aos-gateway"

cargo run --bin aos-gateway
```

### Jaeger (local dev)

```bash
# Start Jaeger with OTLP ingest
docker run -d --name jaeger \
  -p 4317:4317 \
  -p 16686:16686 \
  jaegertracing/jaeger:2 \
  --set receivers.otlp.protocols.grpc.endpoint=0.0.0.0:4317

export OTEL_EXPORTER_OTLP_ENDPOINT="http://localhost:4317"
cargo run --bin aos-gateway
# UI at http://localhost:16686
```

### Grafana Tempo

```bash
export OTEL_EXPORTER_OTLP_ENDPOINT="http://localhost:4317"
cargo run --bin aos-gateway
# Traces visible in Grafana → Explore → Tempo
```

### Console (dev/debug)

Prints every span to stdout as JSON — useful for quick debugging.

```bash
export AOS_OTEL_CONSOLE=1
cd orchestrator && uv run python -m src "test query"
```

### Env var reference

| Variable | Default | Description |
|----------|---------|-------------|
| `OTEL_EXPORTER_OTLP_ENDPOINT` | *(unset)* | OTLP collector endpoint. Enables export. |
| `OTEL_EXPORTER_OTLP_HEADERS` | *(unset)* | Auth headers (e.g. `Authorization=Api-Token ...`) |
| `OTEL_EXPORTER_OTLP_PROTOCOL` | `grpc` | `grpc` or `http/protobuf` |
| `OTEL_SERVICE_NAME` | `aos-gateway` / `aos-orchestrator` | Service name in traces |
| `AOS_OTEL_CONSOLE` | *(unset)* | Set to `1` for console span output (Python only) |

### What gets exported

Each agent run produces a trace with GenAI semantic convention spans:

- `invoke_workflow` — full graph execution
- `invoke_agent` — per-agent (supervisor, researcher, coder, writer, reviewer)
- `chat` — each LLM call with `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`
- `execute_tool` — tool calls (MCP, WASM plugins)

Cost is computed from token counts using the pricing table in `tracing.py`.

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
