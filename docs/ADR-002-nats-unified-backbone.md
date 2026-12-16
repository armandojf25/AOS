# ADR-002: NATS as Unified Backbone — Replacing Redis + Celery

## Status
**Accepted** — 2026-12-14

## Context
The conventional agent orchestration stack uses Redis as broker/cache and
Celery as task queue. This requires two separate systems with distinct
operational concerns: Redis needs Sentinel/Cluster for HA, Celery has its own
worker model and monitoring, and the two interact through a broker protocol.

Known pain points from real deployments (documented in the LangGraph ecosystem):
- Redis as broker has no durable, replayable log — a crash can drop jobs.
- Celery's ack window interacts badly with long LLM calls, causing duplicate
  execution that burns money and creates duplicate side effects.
- Three separate concerns (queue, cache, pub/sub) require three mental models
  and three sets of monitoring.

NATS with JetStream, KV, and Core Pub/Sub provides all three in a single
binary with a single protocol.

## Decision
AOS uses **NATS** as its unified messaging backbone, replacing both Redis and
Celery. Specifically:

| Concern | Was (Redis + Celery) | Now (NATS) |
|---------|---------------------|------------|
| Durable task queue | Redis broker + Celery worker | JetStream stream with WorkQueue retention + PullConsumer |
| Scalable worker pool | Celery concurrency config | Multiple workers on same durable consumer |
| Retries + DLQ | Celery retry + custom dead letter | MaxDeliver + AckWait native, advisory on max deliveries |
| Working memory (TTL) | Redis GET/SET with EXPIRE | NATS KV bucket with TTL, history, watchers |
| Pub/Sub for SSE | Redis pub/sub | Core NATS pub/sub |
| Distributed locks | Redis SET NX + Lua | NATS KV create() — optimistic concurrency |
| Session cache | Redis | NATS KV (~40μs in-cache, same latency class as Redis) |
| Atomic counters | Redis INCR | NATS increment-in-place counters (server 2.12+) |

### Key design choices
- **WorkQueue retention**: messages deleted on ack — the stream is a queue.
- **Explicit ack**: sidecar acks after Python confirms completion, not on receive.
- **Nats-Msg-Id**: idempotent publish retries keyed by (session_id, step_idx, input_hash).
- **KV for config**: dynamic configuration pushed via NATS KV watches.

## Consequences
- **Positive:** One system to deploy, monitor, and reason about. Operational
  simplicity is dramatic — no Redis Sentinel, no Celery Flower.
- **Positive:** JetStream durability with file-backed storage survives restarts.
  Worker crash → AckWait → automatic redelivery to another worker.
- **Positive:** NATS KV history gives free audit trail on state changes.
- **Negative:** NATS KV is not a general Redis replacement — no sorted sets,
  no Lua scripting, no complex data structures.
- **Negative:** Smaller community than Redis; fewer Stack Overflow answers.
- **Mitigated by:** Our usage fits squarely in NATS's sweet spot (queues,
  key-value, pub/sub). We don't need sorted sets or Lua.
