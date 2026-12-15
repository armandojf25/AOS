# ── Build stage ──────────────────────────────────────────────
FROM rust:1.84-slim-bookworm AS builder

RUN apt-get update && apt-get install -y --no-install-recommends \
    pkg-config libssl-dev && rm -rf /var/lib/apt/lists/*

WORKDIR /build

# Cache dependencies
COPY Cargo.toml Cargo.lock ./
COPY gateway/Cargo.toml gateway/Cargo.toml
COPY sidecar/Cargo.toml sidecar/Cargo.toml

RUN mkdir -p gateway/src sidecar/src && \
    echo "fn main() {}" > gateway/src/main.rs && \
    echo "fn main() {}" > sidecar/src/main.rs && \
    cargo build --release --bin aos-sidecar 2>/dev/null || true && \
    rm -rf gateway/src sidecar/src

COPY gateway/src gateway/src
COPY sidecar/src sidecar/src
RUN cargo build --release --bin aos-sidecar

# ── Runtime stage ────────────────────────────────────────────
FROM debian:bookworm-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates && rm -rf /var/lib/apt/lists/*

RUN groupadd --gid 1000 aos && \
    useradd --uid 1000 --gid aos --create-home aos

COPY --from=builder /build/target/release/aos-sidecar /usr/local/bin/aos-sidecar

USER aos

ENV NATS_URL=nats://nats:4222 \
    IPC_SOCKET=/tmp/aos-sidecar.sock \
    RUST_LOG=aos_sidecar=info

ENTRYPOINT ["aos-sidecar"]
