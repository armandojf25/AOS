# ADR-003: Multi-Provider LLM with Automatic Fallback

## Status
Accepted

## Context
The system needs to work with multiple LLM providers (OpenAI, Anthropic, Ollama) with automatic failover, and must function without any API keys for development/demo.

## Decision
- Python-side `ProviderManager` with priority-ordered provider chain
- Circuit breaker pattern: 3 consecutive failures → 60s cooldown
- Automatic API key detection from environment
- `MockChatModel` as universal fallback (zero API keys mode)
- Configuration via `providers.toml`

## Consequences
- **Positive**: System never crashes due to provider issues; always has mock fallback
- **Positive**: New providers can be added without code changes
- **Negative**: Circuit breaker state is in-memory (not shared across workers)
