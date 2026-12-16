# ADR-001: Polyglot Architecture — Rust + Python

## Status
**Accepted** — 2026-12-14

## Context
Agent orchestration systems in December 2026 are overwhelmingly Python-only
(CrewAI, AutoGen, LangGraph demos). While Python excels at LLM interaction,
RAG pipelines, and rapid prototyping, it has well-known limitations for
infrastructure: the GIL constrains true parallelism, latency is higher for
I/O-bound gateway work, and type safety relies entirely on optional tooling.

Production systems (Superlinked SIE, Trinigence, Atlaslink) have converged on
a polyglot pattern: Python for agent logic, Rust (or Go) for infrastructure.

## Decision
AOS uses **two languages, each for what it does best**:

### Python owns the agent brain
- LangGraph state machines, conditional routing, checkpointing
- LLM API calls (OpenAI, Anthropic) via langchain-core
- RAG pipelines, embeddings, ChromaDB interaction
- Tool logic and business rules

### Rust owns the infrastructure
- API Gateway (Axum): high-throughput, type-safe HTTP/gRPC/SSE/WebSocket
- Worker Sidecar: NATS JetStream consumer, batch scheduling, health
- MCP Server: standard protocol endpoint
- WASM Plugin Host: sandboxed tool execution via Wasmtime

### Inter-process communication
Rust ↔ Python communication uses Unix Domain Sockets with MessagePack
serialization, keeping both in the same pod with microsecond IPC latency.

## Consequences
- **Positive:** 10x gateway throughput, memory safety, compile-time guarantees
  for infrastructure; Python retains its ecosystem advantage for AI/ML.
- **Positive:** Portfolio differentiation — demonstrates systems-level and
  AI-level competence in a single project.
- **Negative:** Two build systems (Cargo + uv), two CI pipelines, higher
  onboarding bar for contributors unfamiliar with both languages.
- **Mitigated by:** Clear ownership boundaries (Rust never calls LLMs, Python
  never serves HTTP), shared protobuf definitions, single Docker Compose.
