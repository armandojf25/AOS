"""OpenTelemetry instrumentation with GenAI semantic conventions.

Uses the real OpenTelemetry SDK when available. Falls back to a
lightweight in-process tracer that records spans identically but
without export. This means tracing always works — the full span
tree and cost accounting are computed either way.

GenAI span conventions follow the OTel GenAI spec (Oct 2026):
- invoke_agent, chat, execute_tool, invoke_workflow
- Attributes: gen_ai.request.model, gen_ai.usage.{input,output}_tokens
"""

from __future__ import annotations

import logging
import time
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


# Pricing table: USD per 1M tokens (December 2026 prices)
MODEL_PRICING: dict[str, dict[str, float]] = {
    "gpt-4o": {"input": 2.50, "output": 10.00},
    "gpt-4o-mini": {"input": 0.15, "output": 0.60},
    "gpt-4.1": {"input": 2.00, "output": 8.00},
    "claude-sonnet-4-20250514": {"input": 3.00, "output": 15.00},
    "claude-haiku-3.5": {"input": 0.80, "output": 4.00},
    "llama3.3": {"input": 0.0, "output": 0.0},  # local
    "mock-deterministic": {"input": 0.0, "output": 0.0},
}


# ── OTel SDK integration ────────────────────────────────────
#
# Export destination is configured via standard OTel env vars:
#
#   OTEL_EXPORTER_OTLP_ENDPOINT   → OTLP endpoint (gRPC or HTTP)
#   OTEL_EXPORTER_OTLP_HEADERS    → auth headers (e.g. "Api-Token=dt0c01.XXX" for Dynatrace,
#                                    "DD-API-KEY=XXX" for Datadog)
#   OTEL_EXPORTER_OTLP_PROTOCOL   → "grpc" (default) or "http/protobuf"
#   OTEL_SERVICE_NAME              → defaults to "aos-orchestrator"
#
# Backend-specific setup:
#
#   Datadog:    endpoint=http://localhost:4317 (Datadog Agent with OTLP ingest)
#   Dynatrace:  endpoint=https://{env}.live.dynatrace.com/api/v2/otlp
#               headers="Api-Token=dt0c01.XXXXX"
#   Jaeger:     endpoint=http://localhost:4317
#   Console:    set AOS_OTEL_CONSOLE=1 (dev mode, prints spans to stdout)
#
# If no endpoint is set and AOS_OTEL_CONSOLE is not set, OTel is disabled
# and the built-in RunTracer still records spans for cost accounting.

_otel_tracer = None


def _try_init_otel():
    """Initialise OpenTelemetry with OTLP exporter if configured.

    Reads standard OTEL_EXPORTER_OTLP_* env vars. Falls back to
    console exporter if AOS_OTEL_CONSOLE=1. Returns None if neither
    is set — the built-in span recording still works without OTel.
    """
    global _otel_tracer
    if _otel_tracer is not None:
        return _otel_tracer

    import os

    otlp_endpoint = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT", "")
    console_mode = os.environ.get("AOS_OTEL_CONSOLE", "")
    service_name = os.environ.get("OTEL_SERVICE_NAME", "aos-orchestrator")

    if not otlp_endpoint and not console_mode:
        logger.debug("OTel disabled (no OTEL_EXPORTER_OTLP_ENDPOINT or AOS_OTEL_CONSOLE)")
        return None

    try:
        from opentelemetry import trace
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor

        resource = Resource.create({"service.name": service_name})
        provider = TracerProvider(resource=resource)

        if otlp_endpoint:
            # OTLP exporter — works with Datadog Agent, Dynatrace, Jaeger, Grafana Tempo, etc.
            # Protocol, headers, and endpoint are read from OTEL_EXPORTER_OTLP_* env vars
            # automatically by the exporter.
            protocol = os.environ.get("OTEL_EXPORTER_OTLP_PROTOCOL", "grpc")
            if protocol == "http/protobuf":
                from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
            else:
                from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter

            exporter = OTLPSpanExporter()  # reads endpoint/headers from env
            provider.add_span_processor(BatchSpanProcessor(exporter))
            logger.info("OTel initialised → OTLP %s (%s)", protocol, otlp_endpoint)
        else:
            # Console exporter for local dev
            from opentelemetry.sdk.trace.export import ConsoleSpanExporter

            provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
            logger.info("OTel initialised → console exporter (dev mode)")

        trace.set_tracer_provider(provider)
        _otel_tracer = trace.get_tracer("aos.orchestrator", "0.1.0")
        return _otel_tracer

    except ImportError as e:
        logger.warning("OTel SDK import failed (%s) — using built-in tracer only", e)
        return None


# ── Span / Trace records ────────────────────────────────────


@dataclass
class SpanRecord:
    """A single trace span following GenAI conventions."""

    span_id: str
    parent_id: str | None
    operation: str  # invoke_agent, chat, execute_tool, invoke_workflow
    name: str
    start_time: float = 0.0
    end_time: float = 0.0
    attributes: dict[str, Any] = field(default_factory=dict)
    status: str = "ok"
    error: str | None = None

    @property
    def duration_ms(self) -> float:
        return (self.end_time - self.start_time) * 1000

    @property
    def cost_usd(self) -> float:
        """Calculate cost from token usage attributes."""
        model = self.attributes.get("gen_ai.request.model", "")
        pricing = MODEL_PRICING.get(model, {"input": 0, "output": 0})
        input_tokens = self.attributes.get("gen_ai.usage.input_tokens", 0)
        output_tokens = self.attributes.get("gen_ai.usage.output_tokens", 0)
        return (input_tokens * pricing["input"] + output_tokens * pricing["output"]) / 1_000_000


@dataclass
class TraceRecord:
    """A complete trace for one orchestration run."""

    trace_id: str
    spans: list[SpanRecord] = field(default_factory=list)
    start_time: float = 0.0
    end_time: float = 0.0

    @property
    def duration_ms(self) -> float:
        return (self.end_time - self.start_time) * 1000

    @property
    def total_cost_usd(self) -> float:
        return sum(s.cost_usd for s in self.spans)

    @property
    def total_input_tokens(self) -> int:
        return sum(s.attributes.get("gen_ai.usage.input_tokens", 0) for s in self.spans)

    @property
    def total_output_tokens(self) -> int:
        return sum(s.attributes.get("gen_ai.usage.output_tokens", 0) for s in self.spans)

    def cost_by_agent(self) -> dict[str, float]:
        costs: dict[str, float] = {}
        for span in self.spans:
            agent = span.attributes.get("gen_ai.agent.name", "unknown")
            costs[agent] = costs.get(agent, 0) + span.cost_usd
        return costs

    def cost_by_model(self) -> dict[str, float]:
        costs: dict[str, float] = {}
        for span in self.spans:
            model = span.attributes.get("gen_ai.request.model", "unknown")
            costs[model] = costs.get(model, 0) + span.cost_usd
        return costs

    def to_dict(self) -> dict:
        return {
            "trace_id": self.trace_id,
            "duration_ms": round(self.duration_ms, 2),
            "total_cost_usd": round(self.total_cost_usd, 8),
            "total_input_tokens": self.total_input_tokens,
            "total_output_tokens": self.total_output_tokens,
            "cost_by_agent": {k: round(v, 8) for k, v in self.cost_by_agent().items()},
            "cost_by_model": {k: round(v, 8) for k, v in self.cost_by_model().items()},
            "spans": [
                {
                    "span_id": s.span_id,
                    "operation": s.operation,
                    "name": s.name,
                    "duration_ms": round(s.duration_ms, 2),
                    "cost_usd": round(s.cost_usd, 8),
                    "status": s.status,
                    "attributes": s.attributes,
                }
                for s in self.spans
            ],
        }


# ── RunTracer ────────────────────────────────────────────────


class RunTracer:
    """Traces a single orchestration run with GenAI spans.

    When the OpenTelemetry SDK is installed, each span is also
    emitted as a real OTel span with the correct gen_ai.* attributes.
    The built-in SpanRecord tree is always populated regardless.
    """

    def __init__(self, trace_id: str) -> None:
        self.trace = TraceRecord(trace_id=trace_id, start_time=time.monotonic())
        self._span_counter = 0
        self._otel = _try_init_otel()

    def _next_span_id(self) -> str:
        self._span_counter += 1
        return f"{self.trace.trace_id}-{self._span_counter}"

    @contextmanager
    def span(
        self,
        operation: str,
        name: str,
        parent_id: str | None = None,
        **attributes: Any,
    ) -> Generator[SpanRecord, None, None]:
        """Context manager that creates and records a span.

        Emits a real OTel span when the SDK is available.
        """
        record = SpanRecord(
            span_id=self._next_span_id(),
            parent_id=parent_id,
            operation=operation,
            name=name,
            start_time=time.monotonic(),
            attributes=dict(attributes),
        )

        otel_span = None
        if self._otel is not None:
            otel_span = self._otel.start_span(f"{operation}/{name}")

        try:
            yield record
            record.status = "ok"
            if otel_span is not None:
                from opentelemetry.trace import StatusCode

                otel_span.set_status(StatusCode.OK)
        except Exception as e:
            record.status = "error"
            record.error = str(e)
            record.attributes["error.type"] = type(e).__name__
            if otel_span is not None:
                from opentelemetry.trace import StatusCode

                otel_span.set_status(StatusCode.ERROR, str(e))
            raise
        finally:
            record.end_time = time.monotonic()
            self.trace.spans.append(record)

            if otel_span is not None:
                for k, v in record.attributes.items():
                    if isinstance(v, (str, int, float, bool)):
                        otel_span.set_attribute(k, v)
                otel_span.end()

    def finish(self) -> TraceRecord:
        """Finalize the trace."""
        self.trace.end_time = time.monotonic()
        logger.info(
            "Trace %s completed: %d spans, %.2fms, $%.8f",
            self.trace.trace_id,
            len(self.trace.spans),
            self.trace.duration_ms,
            self.trace.total_cost_usd,
        )
        return self.trace
