# ── Build stage ──────────────────────────────────────────────
FROM rust:1.84-slim-bookworm AS builder

RUN apt-get update && apt-get install -y --no-install-recommends \
    pkg-config libssl-dev && rm -rf /var/lib/apt/lists/*

WORKDIR /build

# Cache dependencies: copy manifests first, build a dummy, then real source
COPY Cargo.toml Cargo.lock ./
COPY gateway/Cargo.toml gateway/Cargo.toml
COPY sidecar/Cargo.toml sidecar/Cargo.toml

# Create dummy sources so cargo can resolve the workspace
RUN mkdir -p gateway/src sidecar/src && \
    echo "fn main() {}" > gateway/src/main.rs && \
    echo "fn main() {}" > sidecar/src/main.rs && \
    cargo build --release --bin aos-gateway 2>/dev/null || true && \
    rm -rf gateway/src sidecar/src

# Now copy real sources and build
COPY gateway/src gateway/src
COPY sidecar/src sidecar/src
RUN cargo build --release --bin aos-gateway

# ── Runtime stage ────────────────────────────────────────────
FROM debian:bookworm-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates && rm -rf /var/lib/apt/lists/*

RUN groupadd --gid 1000 aos && \
    useradd --uid 1000 --gid aos --create-home aos

COPY --from=builder /build/target/release/aos-gateway /usr/local/bin/aos-gateway

USER aos
EXPOSE 8080

ENV NATS_URL=nats://nats:4222 \
    PORT=8080 \
    RUST_LOG=aos_gateway=info,tower_http=info

HEALTHCHECK --interval=10s --timeout=3s --retries=3 \
    CMD curl -f http://localhost:8080/health || exit 1

ENTRYPOINT ["aos-gateway"]
