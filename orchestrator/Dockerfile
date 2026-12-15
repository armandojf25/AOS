# ── Build stage (install dependencies) ───────────────────────
FROM python:3.14-slim-bookworm AS builder

RUN pip install --no-cache-dir uv

WORKDIR /app
COPY pyproject.toml uv.lock* ./

# Install production dependencies into a virtual env
RUN uv venv /app/.venv && \
    uv sync --no-dev --frozen 2>/dev/null || uv sync --no-dev

# ── Runtime stage ────────────────────────────────────────────
FROM python:3.14-slim-bookworm

RUN groupadd --gid 1000 aos && \
    useradd --uid 1000 --gid aos --create-home aos

WORKDIR /app

# Copy virtual environment from builder
COPY --from=builder /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# Copy application source
COPY src/ src/

USER aos

ENV IPC_SOCKET=/tmp/aos-sidecar.sock \
    MOCK_MODE=true

# Default: run the IPC adapter that listens for tasks from the Rust sidecar
CMD ["python", "-m", "src.ipc_adapter"]
