"""Tests for OpenTelemetry-style tracing and cost accounting."""

from src.tracing import RunTracer, SpanRecord


def test_span_cost_calculation():
    span = SpanRecord(
        span_id="s1",
        parent_id=None,
        operation="chat",
        name="gpt-4o call",
        start_time=0,
        end_time=1,
        attributes={
            "gen_ai.request.model": "gpt-4o",
            "gen_ai.usage.input_tokens": 1000,
            "gen_ai.usage.output_tokens": 500,
        },
    )
    # gpt-4o: $2.50/1M input, $10.00/1M output
    expected = (1000 * 2.50 + 500 * 10.00) / 1_000_000
    assert abs(span.cost_usd - expected) < 1e-10


def test_span_cost_zero_for_mock():
    span = SpanRecord(
        span_id="s1",
        parent_id=None,
        operation="chat",
        name="mock call",
        attributes={
            "gen_ai.request.model": "mock-deterministic",
            "gen_ai.usage.input_tokens": 1000,
            "gen_ai.usage.output_tokens": 500,
        },
    )
    assert span.cost_usd == 0.0


def test_tracer_records_spans():
    tracer = RunTracer("test-trace-1")
    with tracer.span("invoke_agent", "supervisor", **{"gen_ai.agent.name": "supervisor"}) as s:
        s.attributes["gen_ai.request.model"] = "gpt-4o"
        s.attributes["gen_ai.usage.input_tokens"] = 500
        s.attributes["gen_ai.usage.output_tokens"] = 100

    with tracer.span("chat", "researcher-llm", **{"gen_ai.agent.name": "researcher"}) as s:
        s.attributes["gen_ai.request.model"] = "gpt-4o"
        s.attributes["gen_ai.usage.input_tokens"] = 800
        s.attributes["gen_ai.usage.output_tokens"] = 300

    trace = tracer.finish()
    assert len(trace.spans) == 2
    assert trace.total_input_tokens == 1300
    assert trace.total_output_tokens == 400
    assert trace.total_cost_usd > 0


def test_tracer_cost_by_agent():
    tracer = RunTracer("test-trace-2")
    with tracer.span("chat", "s1", **{"gen_ai.agent.name": "supervisor"}) as s:
        s.attributes.update(
            {
                "gen_ai.request.model": "gpt-4o",
                "gen_ai.usage.input_tokens": 100,
                "gen_ai.usage.output_tokens": 50,
            }
        )
    with tracer.span("chat", "r1", **{"gen_ai.agent.name": "researcher"}) as s:
        s.attributes.update(
            {
                "gen_ai.request.model": "gpt-4o",
                "gen_ai.usage.input_tokens": 200,
                "gen_ai.usage.output_tokens": 100,
            }
        )

    trace = tracer.finish()
    by_agent = trace.cost_by_agent()
    assert "supervisor" in by_agent
    assert "researcher" in by_agent
    assert by_agent["researcher"] > by_agent["supervisor"]


def test_tracer_cost_by_model():
    tracer = RunTracer("test-trace-3")
    with tracer.span("chat", "s1") as s:
        s.attributes.update(
            {
                "gen_ai.request.model": "gpt-4o",
                "gen_ai.usage.input_tokens": 100,
                "gen_ai.usage.output_tokens": 50,
            }
        )
    with tracer.span("chat", "s2") as s:
        s.attributes.update(
            {
                "gen_ai.request.model": "mock-deterministic",
                "gen_ai.usage.input_tokens": 100,
                "gen_ai.usage.output_tokens": 50,
            }
        )

    trace = tracer.finish()
    by_model = trace.cost_by_model()
    assert by_model["gpt-4o"] > 0
    assert by_model["mock-deterministic"] == 0


def test_trace_serialization():
    tracer = RunTracer("test-trace-4")
    with tracer.span("invoke_workflow", "main") as s:
        s.attributes["gen_ai.workflow.name"] = "orchestration"

    trace = tracer.finish()
    data = trace.to_dict()
    assert data["trace_id"] == "test-trace-4"
    assert len(data["spans"]) == 1
    assert "cost_by_agent" in data
    assert "cost_by_model" in data
    assert isinstance(data["duration_ms"], float)


def test_span_error_recording():
    tracer = RunTracer("test-trace-5")
    try:
        with tracer.span("chat", "failing-call") as s:
            s.attributes["gen_ai.request.model"] = "gpt-4o"
            raise ValueError("API timeout")
    except ValueError:
        pass

    trace = tracer.finish()
    assert trace.spans[0].status == "error"
    assert trace.spans[0].error == "API timeout"
    assert trace.spans[0].attributes["error.type"] == "ValueError"
