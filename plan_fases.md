# 🚀 AOS — Agent Orchestration System

## Plan de Fases Definitivo

> **Visión:** Sistema de orquestación de agentes de última generación (diciembre 2026).
> Arquitectura políglota Rust + Python sobre NATS como backbone unificado.
> LangGraph para la inteligencia, Rust para la infraestructura, NATS para todo lo demás.
>
> **Siete features diferenciadoras**, todas incluidas, faseadas para construcción incremental.

---

## Stack Tecnológico

| Capa | Tecnología | Rol |
|------|-----------|-----|
| **Orquestación agentes** | LangGraph (Python) | State machine, grafos, checkpoint, HITL |
| **LLM Providers** | OpenAI + Anthropic + Ollama (vía Rig) | Multi-provider con fallback |
| **Gateway API** | Axum + Tonic + Tower (Rust) | REST, gRPC, SSE, WebSocket, MCP |
| **Messaging backbone** | NATS (JetStream + KV + Pub/Sub) | Colas, estado, eventos, locks — reemplaza Redis+Celery |
| **Worker sidecar** | Rust binary (async-nats + Tokio) | Consume JetStream, coordina con Python por IPC |
| **Persistencia** | PostgreSQL + AsyncPostgresSaver | Checkpoints, audit log, datos relacionales |
| **Memoria semántica** | ChromaDB | Embeddings, long-term memory, RAG |
| **Observabilidad** | OpenTelemetry GenAI + Langfuse | Trazas, métricas, cost accounting |
| **Frontend Ops** | Streamlit | Debug, trazas, HITL approvals, métricas |
| **Frontend Producción** | React 19 + Next.js + React Flow | Dashboard interactivo, visualización en vivo |
| **Plugin system** | WebAssembly (Wasmtime, WASI) | Tools sandboxed, language-agnostic |
| **Interfaz estándar** | MCP Server (spec 2026-07-28) | Agentes expuestos como herramientas para cualquier LLM app |
| **Evaluación** | Eval harness propio | Eval-driven development, comparación de experimentos |

---

## Arquitectura General

```
┌─────────────────────────────────────────────────────────────────────────┐
│                            FRONTENDS                                    │
│  ┌──────────────────┐    ┌────────────────────────────────────────┐    │
│  │  Streamlit        │    │  React 19 + Next.js + React Flow       │    │
│  │  (Ops / Debug)    │    │  (Dashboard interactivo producción)    │    │
│  └────────┬─────────┘    └──────────────────┬─────────────────────┘    │
│           │  SSE / REST                      │  SSE + WebSocket         │
└───────────┼──────────────────────────────────┼─────────────────────────┘
            │                                  │
┌───────────▼──────────────────────────────────▼─────────────────────────┐
│          🦀 Rust Gateway (Axum + Tonic + Tower)                        │
│  • REST + gRPC endpoints    • JWT auth + rate limiting                 │
│  • SSE event fan-out        • WebSocket bidireccional                  │
│  • MCP Server (tools/list, tools/call, server/discover)                │
│  • WASM plugin host (Wasmtime) para tool execution sandboxed           │
│  • Health, metrics, OpenTelemetry collector                            │
└──────────────────────────────┬─────────────────────────────────────────┘
                               │
┌──────────────────────────────▼─────────────────────────────────────────┐
│                     NATS (unified backbone)                            │
│  ┌───────────────┐  ┌────────────────┐  ┌────────────────────────┐   │
│  │  JetStream     │  │  KV Buckets    │  │  Core Pub/Sub          │   │
│  │  • task queues │  │  • agent-state │  │  • events.* → SSE      │   │
│  │  • WorkQueue   │  │  • sessions    │  │  • chat.*.in/out       │   │
│  │  • DLQ/retry   │  │  • config      │  │  • inference req/reply │   │
│  │  • audit log   │  │  • cost meters │  │  • agent heartbeats    │   │
│  └───────┬───────┘  └────────────────┘  └────────────────────────┘   │
└──────────┼────────────────────────────────────────────────────────────┘
           │
┌──────────▼────────────────────────────────────────────────────────────┐
│  🦀 Rust Worker Sidecar(s)              🐍 Python Agent Processes     │
│  ┌──────────────────────────┐           ┌────────────────────────────┐│
│  │ • NATS JetStream pull    │   UDS     │ • LangGraph StateGraph     ││
│  │ • Batch scheduling       │◄──IPC────►│ • Supervisor + Specialists ││
│  │ • Explicit ACK/NAK       │  MsgPack  │ • OpenAI / Anthropic calls ││
│  │ • Health heartbeats      │           │ • Tool execution (+ WASM)  ││
│  │ • Pre-tokenización       │           │ • RAG / ChromaDB queries   ││
│  │ • NATS Service registry  │           │ • Checkpoint → PostgreSQL  ││
│  └──────────────────────────┘           └────────────────────────────┘│
└───────────────────────────────────────────────────────────────────────┘
           │                                        │
    ┌──────▼──────┐  ┌───────────────┐  ┌──────────▼───────────┐
    │ PostgreSQL   │  │   ChromaDB    │  │   OpenTelemetry      │
    │ • Checkpoint │  │   • Semantic  │  │   • gen_ai.* spans   │
    │ • Audit log  │  │     memory    │  │   • Cross-worker     │
    │ • Eval store │  │   • Long-term │  │   • Cost accounting  │
    │ • Task state │  │     recall    │  │   → Langfuse/Phoenix │
    └─────────────┘  └───────────────┘  └──────────────────────┘
```

---

## Fases de Desarrollo

### FASE 0 — Fundación & Monorepo
**Objetivo:** Esqueleto del proyecto listo para desarrollar. `docker compose up` funciona.

**Entregables:**
- [x] Estructura del monorepo:
  ```
  AOS/
  ├── gateway/          # Rust (Axum) — Cargo workspace
  ├── sidecar/          # Rust — worker sidecar
  ├── orchestrator/     # Python — LangGraph agents
  ├── frontend-ops/     # Streamlit
  ├── frontend-app/     # React + Next.js
  ├── plugins/          # WASM tool plugins
  ├── evals/            # Eval harness + test suites
  ├── proto/            # Protobuf definitions compartidas
  ├── infra/            # Docker, Compose, configs
  │   ├── docker-compose.yml
  │   ├── nats.conf
  │   └── init-db.sql
  ├── docs/             # Architecture Decision Records
  ├── Makefile
  ├── README.md
  └── plan_fases.md
  ```
- [x] `docker-compose.yml` con: PostgreSQL, NATS (con JetStream), ChromaDB
- [x] Cargo workspace para `gateway` + `sidecar`
- [x] Python project con `uv` para `orchestrator`
- [x] CI básico (GitHub Actions): lint Rust + Python, build, test
- [x] ADR-001: Decisión de arquitectura políglota
- [x] ADR-002: NATS como backbone unificado (reemplaza Redis + Celery)
- [x] README inicial con visión, diagrama de arquitectura, stack table

**Criterio de éxito:** `docker compose up` levanta PostgreSQL + NATS + ChromaDB. `cargo check` pasa en Rust. `uv run pytest` pasa en Python (aunque sea un test vacío).

---

### FASE 1 — LangGraph Core + PostgreSQL Checkpointing
**Objetivo:** El orquestador de agentes funciona end-to-end en Python.

**Entregables:**
- [x] `GraphState` tipado con Pydantic/TypedDict y reducers
- [x] Nodo **Supervisor** (router con structured output de OpenAI)
- [x] 3 agentes especialistas básicos:
  - `researcher` — búsqueda web (Tavily/DuckDuckGo)
  - `coder` — generación y análisis de código
  - `writer` — redacción y síntesis
- [x] Nodo **Reviewer** (crítico que evalúa outputs)
- [x] `AsyncPostgresSaver` para checkpointing durable
- [x] Conditional edges para routing dinámico del Supervisor
- [x] State machine: `plan → execute (parallel) → review → (loop | complete)`
- [x] Tests end-to-end del grafo completo
- [x] Modo **mock determinístico** sin API keys (FakeListChatModel)

**Criterio de éxito:** `uv run python -m orchestrator "Investiga X y escribe un informe"` completa el flujo con mock. Con API key de OpenAI, funciona con el modelo real. Los checkpoints se persisten y un run puede resumir.

---

### FASE 2 — NATS Backbone + Rust Worker Sidecar
**Objetivo:** La ejecución de tareas pasa por NATS. Rust consume y coordina.

**Entregables:**
- [x] JetStream stream `AGENT_TASKS` con WorkQueue retention
- [x] Durable PullConsumer `agent-workers` con `MaxDeliver` + `AckWait`
- [x] **Rust sidecar** (`async-nats` + Tokio):
  - Consume mensajes de JetStream
  - IPC con Python vía Unix Domain Socket + MsgPack
  - Explicit ACK/NAK al completar/fallar
  - Health heartbeats vía NATS `sie.health.<worker_id>`
- [x] Python adapter: recibe trabajo del sidecar por IPC, ejecuta LangGraph, devuelve resultado
- [x] **NATS KV** buckets:
  - `agent-state` — working memory con TTL
  - `sessions` — estado de sesión
  - `config` — configuración dinámica
- [x] Idempotencia por `(session_id, step_idx, input_hash)` vía `Nats-Msg-Id`
- [x] Fan-out de tareas paralelas: waves de dependencia (topo sort)
- [x] DLQ pattern: MaxDeliver advisory → dead letter subject
- [x] NATS Core Pub/Sub para eventos en tiempo real (`events.*`)
- [x] Distributed locks vía NATS KV `create()` (optimistic concurrency)

**Criterio de éxito:** Un run de agentes ejecuta tareas paralelas vía NATS. Workers escalan con más procesos sidecar contra el mismo consumer. Un worker crash → AckWait → redelivery a otro worker. `nats stream ls` y `nats consumer info` muestran estado correcto.

---

### FASE 3 — Rust API Gateway (Axum)
**Objetivo:** El punto de entrada al sistema es un gateway Rust de alta performance.

**Entregables:**
- [x] **Axum** server con:
  - `POST /api/v1/tasks` — crear tarea de orquestación
  - `GET /api/v1/tasks/:id` — estado de tarea
  - `GET /api/v1/tasks/:id/stream` — SSE de eventos en tiempo real
  - `GET /api/v1/agents` — agentes disponibles (NATS service discovery)
  - `POST /api/v1/chat` — interfaz de chat (Phase 11)
  - `WS /api/v1/ws` — WebSocket para control bidireccional (Phase 11)
- [x] Auth JWT (`jsonwebtoken` + middleware, opt-in via `AOS_JWT_SECRET`)
- [x] Rate limiting (`governor`, token-bucket, configurable RPS/burst)
- [x] SSE fan-out desde NATS Core Pub/Sub → clientes HTTP
- [x] Health check + readiness probe
- [x] Request/response validation con serde
- [x] OpenAPI spec auto-generada (utoipa) + Swagger UI en `/swagger-ui`
- [x] gRPC service con Tonic (CreateTask, GetTask, ListAgents, StreamTaskEvents)

**Criterio de éxito:** `curl POST /api/v1/tasks` crea una tarea, se ejecuta vía NATS → sidecar → LangGraph, y `curl GET /tasks/:id/stream` muestra los eventos SSE en tiempo real.

---

### FASE 4 — Multi-Provider + Fallback + Zero API Keys
**Objetivo:** El sistema funciona con cualquier provider LLM, con fallback, y sin API keys.

**Entregables:**
- [x] Integración **Rig** (`rig-core` 0.47+) en la capa Rust:
  - Client factory: OpenAI, Anthropic, Ollama (local), Groq, DeepSeek
  - Fallback chain configurable (`providers.toml`):
    ```toml
    [[providers]]
    name = "openai"
    model = "gpt-4o"
    priority = 1
    
    [[providers]]
    name = "anthropic"
    model = "claude-sonnet-4"
    priority = 2
    fallback_on = ["timeout", "rate_limit", "error"]
    
    [[providers]]
    name = "ollama"
    model = "llama3.3"
    priority = 3
    fallback_on = ["all"]
    ```
  - Circuit breaker por provider
  - Health check periódico de providers
- [x] Python-side: provider routing vía config, no hardcoded
- [x] **Mock provider** determinístico (zero API keys):
  - Respuestas predefinidas por tipo de tarea
  - `FakeListChatModel` para LangGraph
  - Rig `FakeCompletion` para Rust
- [x] Seed data para demo
- [x] `docker compose up` → sistema funcional completo sin API keys
- [x] Detección automática de API keys disponibles en env

**Criterio de éxito:** `docker compose up` sin ninguna API key → el sistema funciona con mock. Pones `OPENAI_API_KEY` → usa GPT-4o. OpenAI cae → fallback a Anthropic. Ambos caen → Ollama local.

---

### FASE 5 — Observabilidad + Cost Accounting
**Objetivo:** Trazas completas de cada run con desglose de costes.

**Entregables:**
- [x] **OpenTelemetry** instrumentación:
  - `invoke_agent` span como root de cada run
  - `chat` / `generate_content` span por cada LLM call
  - `execute_tool` span por cada tool call
  - `invoke_workflow` span para el grafo completo
  - Attributes: `gen_ai.request.model`, `gen_ai.response.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens`
- [x] **Cross-worker trace propagation**: tracecontext inyectado en mensajes NATS
- [x] **Cost accounting**:
  - Pricing table por modelo (configurable)
  - Cálculo de coste por span (input_tokens × price + output_tokens × price)
  - Agregación: por agente, por run, por modelo, por día
  - **NATS atomic counters** para acumuladores de tokens/coste (cero race conditions)
  - Endpoint: `GET /api/v1/costs?from=...&to=...&group_by=agent|model|run`
- [x] **Backend de trazas**: Langfuse (self-hosted vía Docker) o Arize Phoenix
- [x] Dashboard de costes en Streamlit (tabla + gráficos)
- [x] PostgreSQL table `cost_records` para histórico

**Criterio de éxito:** Un run de agentes genera una traza completa visible en Langfuse con spans anidados. `GET /api/v1/costs?group_by=agent` devuelve el coste desglosado por agente del último run. Los contadores NATS se incrementan atómicamente.

---

### FASE 6 — Memory Avanzada (Two-Tier) + RAG
**Objetivo:** Los agentes tienen memoria que persiste y mejora con el tiempo.

**Entregables:**
- [x] **Short-term / Working memory** (NATS KV):
  - Bucket `agent-state` con TTL configurable
  - Per-task context window management
  - NATS KV watchers para reactividad
  - Optimistic concurrency (revision-based updates)
- [x] **Long-term / Semantic memory** (ChromaDB):
  - Colección por dominio/agente
  - Embeddings vía OpenAI `text-embedding-3-small` (o fallback local)
  - Distillation pipeline: working memory → resumen → ChromaDB
  - Similarity retrieval con metadata filters
- [x] **Memory lifecycle**:
  - Acumulación (cada run añade contexto)
  - Destilación (periódica, comprime y sintetiza)
  - Retrieval (antes de cada run, busca contexto relevante)
  - Expiración (TTL en working, relevance decay en long-term)
- [x] **RAG pipeline**:
  - Document ingestion (PDF, markdown, texto)
  - Chunking + embedding + storage
  - Retrieval-augmented generation en los agentes
- [x] Endpoint: `GET /api/v1/memory/:agent_id` — estado de memoria de un agente

**Criterio de éxito:** Un agente que resolvió "investiga X" recuerda el resultado en la siguiente sesión. La memoria semántica devuelve contexto relevante medido por cosine similarity > 0.8. El ciclo destilación reduce el tamaño de la working memory sin perder información clave.

---

### FASE 7 — Human-in-the-Loop (HITL)
**Objetivo:** El sistema pausa, pide aprobación humana, y reanuda.

**Entregables:**
- [x] `interrupt()` de LangGraph para gates humanos
- [x] **Clasificador de sensibilidad**:
  - Rule-based: acciones destructivas, costes altos, acceso externo
  - Configurable vía NATS KV `config` bucket
  - Extensible a LLM-judge en el futuro
- [x] **Cola de aprobaciones**:
  - JetStream stream `APPROVALS` con WorkQueue retention
  - Estado: PENDING → APPROVED/REJECTED → RESUMED/CANCELLED
  - PostgreSQL table `approval_requests` para audit
- [x] **Streamlit approval UI**:
  - Lista de aprobaciones pendientes
  - Detalle del contexto: qué quiere hacer el agente, por qué, riesgo
  - Botones: Approve / Reject with feedback / Modify
- [x] Resume desde checkpoint post-aprobación
- [x] Timeout configurable: auto-reject si no hay respuesta
- [x] Audit trail completo de todas las decisiones

**Criterio de éxito:** Un agente que intenta ejecutar una acción destructiva se pausa. Aparece en Streamlit. El humano aprueba. El agente reanuda exactamente donde estaba.

---

### FASE 8 — MCP Server Nativo
**Objetivo:** El sistema se expone como MCP server — usable desde Cursor, Claude, ChatGPT.

**Entregables:**
- [x] **MCP Server** implementado en Rust (SDK Tier 1):
  - `server/discover` — capabilities, protocol version
  - `tools/list` — lista los agentes como herramientas:
    ```json
    {
      "name": "research_agent",
      "description": "Investigates a topic using web search and analysis",
      "inputSchema": {
        "type": "object",
        "properties": {
          "query": { "type": "string" },
          "depth": { "enum": ["quick", "thorough", "exhaustive"] }
        },
        "required": ["query"]
      }
    }
    ```
  - `tools/call` — ejecuta un agente, devuelve resultado
  - Soporte para `io.modelcontextprotocol/tasks` extension (async runs)
  - `resources/list` — expone memoria, trazas, estado como recursos
- [x] Integración en el gateway Axum como endpoint `/mcp`
- [x] **Streamable HTTP transport** (spec 2026-07-28, stateless)
- [x] Archivo de configuración de ejemplo para:
  - Cursor (`.cursor/mcp.json`)
  - Claude Desktop
- [x] Tests de conformidad contra la spec MCP
- [x] Documentación: "Cómo conectar AOS a tu IDE"

**Criterio de éxito:** Configurar AOS como MCP server en Cursor. Preguntarle al modelo "usa el research_agent para investigar X". El modelo llama `tools/call`, AOS ejecuta el grafo completo, y devuelve el resultado al chat.

---

### FASE 9 — Eval-Driven Development
**Objetivo:** Suite de evaluación integrada que mide y compara el comportamiento de los agentes.

**Entregables:**
- [x] **Eval harness** (`evals/`):
  - Framework: pytest + fixtures custom
  - Cada eval = tarea + solución de referencia + grader
  - Entorno aislado por trial (clean state)
  - Traza completa por trial almacenada en PostgreSQL
- [x] **Suite base**: 25-50 tareas balanced:
  - Tareas donde DEBERÍA usar research_agent
  - Tareas donde NO debería (negative cases)
  - Tareas con tool calls correctos vs incorrectos
  - Tareas con HITL triggers
  - Tareas con fallback de provider
- [x] **Graders**:
  - Determinísticos: schema validation, tool call correctness, output format
  - LLM-judge: calidad de contenido, relevancia (calibrado)
  - Safety: no filtración de datos, no acciones no autorizadas
- [x] **Comparación de experimentos**:
  - `make eval` — corre la suite completa
  - `make eval-compare REF=<commit>` — compara con un baseline
  - Report: pass rate, regressions, flipped cases, cost delta
  - Held-out set para detectar overfitting
- [x] CI integration: evals corren en cada PR (subset rápido)
- [x] PostgreSQL table `eval_runs` + `eval_results` para histórico

**Criterio de éxito:** `make eval` corre 50 tareas, genera un report con pass rate por categoría. `make eval-compare REF=main` muestra qué mejoró y qué rompió. CI bloquea merge si safety evals fallan.

---

### FASE 10 — Hot-Swap de Especialistas (NATS Services)
**Objetivo:** Agentes especialistas se registran, descubren, y actualizan en caliente.

**Entregables:**
- [x] Cada agente especialista se registra como **NATS Service**:
  ```rust
  let service = client
      .service_builder()
      .description("Research specialist: web search and analysis")
      .start("agent.researcher", "1.0.0")
      .await?;
  ```
- [x] **Service discovery** automático:
  - El Supervisor consulta `nats micro ls` para ver qué agentes hay
  - Routing dinámico basado en servicios disponibles
  - Si un agente no está → fallback o error explícito
- [x] **Hot-swap** sin downtime:
  - Desplegar nueva versión de un agente → se registra, la vieja drena
  - Añadir nuevo especialista → disponible inmediatamente
  - Eliminar uno → el Supervisor adapta su routing
- [x] **Health checks** per-service:
  - Stats automáticos: requests served, errors, avg response time
  - `nats micro stats` para monitorear
  - Gateway expone: `GET /api/v1/agents` con stats de cada servicio
- [x] **Versionado**: múltiples versiones de un agente coexistiendo
- [x] CLI: `aos agent add <name>` / `aos agent rm <name>` / `aos agent ls`

**Criterio de éxito:** Sistema corriendo. `aos agent add summarizer` → nuevo agente disponible. El Supervisor lo usa en el siguiente run. `aos agent rm summarizer` → se drena y desaparece. Zero downtime.

---

### FASE 11 — Frontends (Streamlit + React)
**Objetivo:** Dos interfaces completas, cada una con su propósito.

**Entregables Streamlit (Ops):**
- [x] Dashboard de tareas: lista, estado, duración
- [x] **Trace viewer**: visualización de trazas OpenTelemetry (span tree)
- [x] **HITL panel**: aprobaciones pendientes con contexto
- [x] **Cost dashboard**: costes por agente, modelo, período
- [x] **Memory inspector**: qué recuerda cada agente
- [x] **Agent status**: servicios NATS activos, health, stats
- [x] **Eval results**: último run, comparación, regressions
- [x] SSE consumption para actualización en tiempo real

**Entregables React (Producción):**
- [x] React 19 + Next.js 15 + TypeScript + Tailwind CSS
- [x] **React Flow** canvas: visualización del grafo de agentes en vivo
  - Nodos pulsando durante ejecución
  - Edges con animación de flujo de datos
  - Click en nodo → detalle del agente
- [x] **Chat interface**: conversación con el sistema de agentes
  - Cards tipadas por agente (icon, nombre, contenido)
  - Streaming de respuestas via SSE
  - File upload para RAG
- [x] **Dashboard de métricas**: tokens, costes, latencia (gráficos)
- [x] **Compact trace view**: una fila por agente, expandible
- [x] `useSyncExternalStore` para state management eficiente
  - Token de nodo A no re-renderiza nodo B
- [x] SSE con `Last-Event-ID` resume + gap detection
- [x] Responsive design

**Criterio de éxito:** Streamlit: un operador puede ver todas las trazas, aprobar HITL, y ver costes. React: un usuario envía "investiga X", ve los agentes trabajar en el canvas de React Flow en tiempo real, y recibe el resultado como chat.

---

### FASE 12 — WebAssembly Plugin System
**Objetivo:** Tools de agentes como componentes WASM sandboxed.

**Entregables:**
- [x] **Plugin runtime** en el gateway Rust (Wasmtime):
  - Carga plugins `.wasm` al arrancar
  - Sandbox: deny-by-default
  - Capability grants por manifiesto
- [x] **Plugin manifest** (`plugin.toml`):
  ```toml
  name = "web-search"
  version = "0.1.0"
  description = "Search the web using DuckDuckGo"
  wasm_path = "web_search.wasm"
  
  [permissions]
  http = ["api.duckduckgo.com", "html.duckduckgo.com"]
  
  [tool]
  name = "web_search"
  description = "Search the web for information"
  
  [tool.input_schema]
  type = "object"
  properties.query = { type = "string" }
  required = ["query"]
  ```
- [x] **WIT interface** (`plugin.wit`):
  ```wit
  package aos:plugin@0.1.0;
  
  interface toolbox {
    record tool-def { name: string, description: string, schema: string }
    list-tools: func() -> list<tool-def>;
    execute: func(name: string, args: string) -> result<string, string>;
  }
  ```
- [x] **Rust guest SDK** (`aos-plugin-sdk`) para escribir plugins
- [x] **3 plugins de ejemplo**:
  - `web-search` — búsqueda DuckDuckGo
  - `calculator` — evaluación matemática (AST whitelist, no eval)
  - `file-reader` — lectura de archivos (sandbox: solo directorio mount)
- [x] Los plugins se exponen como tools en LangGraph Y como MCP tools
- [x] Hot-reload de plugins (filesystem watcher)
- [x] CLI: `aos plugin install <path>` / `aos plugin ls` / `aos plugin rm <name>`

**Criterio de éxito:** `aos plugin install plugins/web-search/` → el tool aparece en el Supervisor. Un agente lo usa. El plugin corre en WASM, solo puede acceder a los hosts declarados. Un plugin malicioso es denied.

---

### FASE 13 — Counterfactual Replay + Time Travel
**Objetivo:** Debuggear agentes re-ejecutando runs con variables cambiadas.

**Entregables:**
- [x] **Time travel UI** (React):
  - Timeline visual de un run completo
  - Click en cualquier checkpoint → ver estado completo
  - "Fork from here" → crea una bifurcación
- [x] **Counterfactual replay**:
  - Fork un checkpoint de LangGraph
  - Cambiar: modelo, prompt del agente, tools disponibles, provider
  - Re-ejecutar desde ese punto con las variables cambiadas
  - Comparar resultados: original vs counterfactual
- [x] **API**:
  - `POST /api/v1/runs/:id/fork` — fork en un checkpoint
  - `POST /api/v1/runs/:id/replay` — replay con overrides
  - `GET /api/v1/runs/:id/compare/:other_id` — diff de resultados
- [x] **NATS KV history** como complemento: ver evolución del estado
- [x] PostgreSQL: tabla `replay_runs` vinculada al run original

**Criterio de éxito:** Un run falla en el paso 3. El usuario abre el time travel, ve los checkpoints, forkea en el paso 2 con un modelo diferente, re-ejecuta, y compara. La UI muestra side-by-side qué cambió.

---

### FASE 14 — Hardening & Showcase
**Objetivo:** Production-ready, demo impresionante, documentación impecable.

**Entregables:**
- [x] **Security**:
  - Input sanitization en todos los endpoints
  - SSRF guard en tools que hacen HTTP
  - Rate limiting per-user
  - Audit trail completo (hash chain en PostgreSQL)
  - Secret management (no env vars en producción)
- [x] **Error recovery**:
  - Retry strategies configurables por operación
  - Graceful degradation cuando un servicio cae
  - Circuit breaker patterns
- [x] **Performance**:
  - Load test con k6/locust (50 concurrent users)
  - Benchmarks: gateway throughput, NATS latency, e2e latency
  - Resultados publicados en docs/
- [x] **Documentación**:
  - README con: hero diagram, GIF de demo, stack table, quick start, MCP setup
  - Architecture Decision Records completos (ADR-001 → ADR-N)
  - API documentation (OpenAPI + gRPC)
  - Contributing guide
  - Security policy
- [x] **Demo**:
  - Video/GIF del React Flow canvas con agentes trabajando en vivo
  - Demo script reproducible con `make demo`
  - Seed data que muestra todas las features
- [x] **GitHub polish**:
  - Badges: CI, license, Rust version, Python version
  - Releases con changelog
  - Issue templates
  - `.github/` completo

**Criterio de éxito:** Un developer clona el repo, hace `docker compose up`, abre el README, y en 5 minutos tiene el sistema corriendo con la demo. Conecta MCP a Cursor y los agentes funcionan. El README lo cuenta todo sin perderse.

---

## Dependencias entre Fases

```
Fase 0 ──► Fase 1 ──► Fase 2 ──► Fase 3 ──► Fase 4
                │         │         │           │
                │         │         ▼           ▼
                │         │      Fase 5 ──► Fase 9
                │         │         │
                │         ▼         ▼
                │      Fase 6    Fase 7
                │         │         │
                │         ▼         ▼
                │      Fase 11 (Streamlit + React)
                │
                ▼
             Fase 8 (MCP — necesita gateway de Fase 3)
             Fase 10 (Hot-swap — necesita NATS de Fase 2)
             Fase 12 (WASM — necesita gateway de Fase 3)
             Fase 13 (Replay — necesita checkpoints de Fase 1 + UI de Fase 11)
             
Fase 14 ──► requiere todas las anteriores
```

## Features Diferenciadoras — Resumen

| # | Feature | Fase | Impacto |
|---|---------|------|---------|
| 1 | 🧩 **MCP Server nativo** | 8 | Interoperabilidad universal: agentes usables desde cualquier LLM app |
| 2 | 🧪 **Eval-Driven Development** | 9 | Madurez: mide, compara, y mejora el comportamiento de agentes |
| 3 | 📊 **Cost Accounting desglosado** | 5 | Enterprise-ready: sabe cuánto cuesta cada agente, run, y modelo |
| 4 | 🌐 **Multi-Provider + Zero Keys** | 4 | DX excepcional: funciona out of the box, escala a cualquier provider |
| 5 | 🔥 **Hot-Swap de especialistas** | 10 | Ops moderno: agentes como microservicios con service discovery |
| 6 | 🔁 **Counterfactual Replay** | 13 | Debug avanzado: "qué habría pasado si..." |
| 7 | 🔌 **WASM Plugin System** | 12 | Extensible y seguro: tools sandboxed en cualquier lenguaje |

---

## Métricas de Éxito del Proyecto

- [x] `docker compose up` → sistema funcional en < 2 minutos sin API keys
- [x] MCP server conectable desde Cursor con una línea de config
- [x] Eval suite con > 80% pass rate en modo mock
- [x] Coste de un run desglosado por agente visible en dashboard
- [x] Hot-swap de un agente sin downtime demostrado
- [x] README con diagrama de arquitectura, stack table, y quick start < 5 min
- [x] CI verde con lint, tests, y safety evals en cada PR

---

> **Última actualización:** 21 de diciembre de 2026
> **Estado:** ✅ COMPLETADO — 15 fases implementadas, 172 tests (141 Python + 31 Rust), 85+ ficheros fuente, JWT auth, rate limiting, gRPC, OpenAPI, Dockerfiles, integration tests con NATS real
