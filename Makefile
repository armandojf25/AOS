.PHONY: help infra infra-down infra-app rust-check rust-build rust-test python-install python-lint python-test check test eval eval-compare demo clean docker-build

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

# ── Infrastructure ───────────────────────────────────────────
infra: ## Start PostgreSQL + NATS + ChromaDB via Docker Compose
	docker compose -f infra/docker-compose.yml up -d
	@echo "⏳ Waiting for services..."
	@sleep 5
	@echo "✅ Infrastructure ready"
	@echo "   PostgreSQL: localhost:5432"
	@echo "   NATS:       localhost:4222 (monitor: http://localhost:8222)"
	@echo "   ChromaDB:   http://localhost:8000"

infra-down: ## Stop infrastructure
	docker compose -f infra/docker-compose.yml down

infra-reset: ## Stop infrastructure and delete all data
	docker compose -f infra/docker-compose.yml down -v

infra-app: infra ## Start infrastructure + all application containers
	docker compose -f infra/docker-compose.yml --profile app up -d --build
	@echo "✅ Full stack running"
	@echo "   Gateway:    http://localhost:8080"
	@echo "   Swagger UI: http://localhost:8080/swagger-ui"
	@echo "   NATS:       http://localhost:8222"

docker-build: ## Build all Docker images
	docker compose -f infra/docker-compose.yml --profile app build

# ── Rust ─────────────────────────────────────────────────────
rust-check: ## Check Rust code (fmt + clippy + build)
	cargo fmt --all -- --check
	cargo clippy --all-targets --all-features
	cargo check --all-targets

rust-build: ## Build Rust binaries
	cargo build --all-targets

rust-test: ## Run Rust tests
	cargo test --all-targets

# ── Python ───────────────────────────────────────────────────
python-install: ## Install Python dependencies with uv
	cd orchestrator && uv sync --all-extras

python-lint: ## Lint Python code
	cd orchestrator && uv run ruff check src/ tests/
	cd orchestrator && uv run ruff format --check src/ tests/

python-test: ## Run Python tests
	cd orchestrator && uv run pytest tests/ -v

# ── Eval ─────────────────────────────────────────────────────
eval: ## Run the full eval suite (25 tasks, deterministic + keyword graders)
	cd orchestrator && uv run pytest tests/test_evals.py -v --tb=short
	@echo ""
	@echo "📊 For detailed eval run with the actual pipeline:"
	@echo "   cd orchestrator && uv run python -c 'from src.evals.suite_base import get_base_suite; from src.evals.runner import EvalRunner; r = EvalRunner(); s = r.run_suite(get_base_suite()); print(s.summary())'"

eval-compare: ## Compare eval results against a baseline (usage: make eval-compare REF=main)
	@echo "📊 Eval Comparison — Current vs $(REF)"
	@echo "1. Running current eval suite..."
	@cd orchestrator && uv run pytest tests/test_evals.py -v --tb=short -q 2>&1 | tail -5
	@echo ""
	@echo "2. To compare against commit $(REF):"
	@echo "   git stash && git checkout $(REF) && make eval && git checkout - && git stash pop"
	@echo ""
	@echo "Full comparison requires running evals on both commits."

# ── Demo ─────────────────────────────────────────────────────
demo: infra ## Run full demo: infrastructure + tests + example query
	@echo ""
	@echo "🚀 AOS Demo — Agent Orchestration System"
	@echo "=========================================="
	@echo ""
	@echo "Step 1: Infrastructure ✅ (PostgreSQL + NATS + ChromaDB)"
	@echo ""
	@echo "Step 2: Running test suite..."
	@$(MAKE) test
	@echo ""
	@echo "Step 3: Running eval suite..."
	@$(MAKE) eval
	@echo ""
	@echo "Step 4: Example orchestration run (mock mode)..."
	cd orchestrator && uv run python -m src "Research the latest developments in AI agent orchestration and write a brief report"
	@echo ""
	@echo "=========================================="
	@echo "✅ Demo complete!"
	@echo ""
	@echo "Next steps:"
	@echo "  • Start gateway:   cargo run --bin aos-gateway"
	@echo "  • Start sidecar:   cargo run --bin aos-sidecar"
	@echo "  • Start Streamlit: cd frontend/streamlit && streamlit run app.py"
	@echo "  • MCP in Cursor:   copy .cursor/mcp.json.example to .cursor/mcp.json"

# ── Combined ─────────────────────────────────────────────────
check: rust-check python-lint ## Lint everything (Rust + Python)

test: rust-test python-test ## Test everything (Rust + Python)

dev: infra python-install ## Set up full dev environment
	@echo "🚀 Dev environment ready. Run 'make test' to verify."

clean: ## Clean build artifacts
	cargo clean
	find orchestrator -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find orchestrator -type d -name .pytest_cache -exec rm -rf {} + 2>/dev/null || true
