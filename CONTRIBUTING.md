# Contributing to AOS

Thank you for your interest in contributing to the Agent Orchestration System!

## Development Setup

```bash
# Prerequisites: Docker, Rust 1.83+, uv (Python)
make infra      # start PostgreSQL + NATS + ChromaDB
make dev        # install Python dependencies
make test       # verify everything works (145 tests)
```

## Workflow

1. **Fork** the repository
2. **Branch** from `main`: `git checkout -b feat/my-feature`
3. **Code** your changes
4. **Lint**: `make check` (Rust fmt + clippy, Python ruff)
5. **Test**: `make test` (all tests must pass)
6. **Eval**: `make eval` (eval suite should not regress)
7. **Commit** with [conventional commits](https://www.conventionalcommits.org/):
   - `feat: add new agent type`
   - `fix: resolve circuit breaker race condition`
   - `docs: update MCP setup guide`
   - `test: add eval tasks for edge cases`
8. **Push** and open a **pull request**

## Project Structure

| Directory | Language | Purpose |
|-----------|----------|---------|
| `gateway/` | Rust | Axum API gateway |
| `sidecar/` | Rust | NATS worker sidecar |
| `orchestrator/src/` | Python | LangGraph agents + all subsystems |
| `orchestrator/tests/` | Python | 137 test files |
| `frontend/streamlit/` | Python | Ops dashboard |
| `frontend/react/` | TypeScript | React Flow visualization |
| `infra/` | YAML/TOML/SQL | Docker Compose + configs |

## Code Guidelines

### Rust
- Run `cargo fmt` before committing
- Zero `clippy` warnings (enforced by CI)
- Use `anyhow` for application errors, `thiserror` for library errors

### Python
- Format with `ruff format`, lint with `ruff check`
- Type hints on all public functions
- Tests in `tests/test_<module>.py` matching source modules

### Both
- No hardcoded API keys or secrets
- All new features need tests
- Update `plan_fases.md` if changing architecture

## Running Specific Tests

```bash
# All tests
make test

# Just Rust
make rust-test

# Just Python
make python-test

# Specific Python module
cd orchestrator && uv run pytest tests/test_mcp.py -v

# Eval suite
make eval
```

## Architecture Decisions

Significant changes should be documented as an ADR (Architecture Decision Record) in `docs/ADR-NNN-title.md`. See existing ADRs for the format.
