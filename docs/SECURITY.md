# Security Policy

## Overview
AOS implements defense-in-depth with multiple security layers.

## Security Features

### Input Validation
- All API inputs validated via Axum extractors (Rust) and Pydantic models (Python)
- JSON schema validation for MCP requests
- Size limits on request bodies

### Human-in-the-Loop (HITL)
- Sensitivity classifier flags destructive, high-cost, and external actions
- Approval queue with timeout-based auto-rejection
- Full audit trail of all human decisions

### Sandboxing
- WASM plugins run in Wasmtime with WASI
- Deny-by-default capability model
- Plugins declare required permissions in manifest

### Secret Management
- API keys via environment variables (not in code)
- NATS KV `config` bucket for runtime config (no secrets)
- Zero API keys mode for development/demo

### Audit Trail
- PostgreSQL `audit_log` table with event_type, actor, resource, details
- NATS events for all significant actions
- Cost records linked to tasks

## Reporting Vulnerabilities
If you discover a security vulnerability, please report it responsibly by opening a GitHub security advisory.
