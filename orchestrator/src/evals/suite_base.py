"""Base eval suite: 25 tasks balanced across categories."""

from src.evals.types import EvalCategory, EvalSuite, EvalTask

BASE_TASKS: list[EvalTask] = [
    # --- Research tasks (should assign researcher) ---
    EvalTask(
        "research-01",
        "What are the latest developments in quantum computing?",
        EvalCategory.RESEARCH,
        ["researcher"],
    ),
    EvalTask(
        "research-02",
        "Investigate the current state of fusion energy",
        EvalCategory.RESEARCH,
        ["researcher"],
    ),
    EvalTask(
        "research-03",
        "Research the market size for autonomous vehicles",
        EvalCategory.RESEARCH,
        ["researcher"],
    ),
    EvalTask(
        "research-04",
        "Find papers on transformer architecture improvements in 2026",
        EvalCategory.RESEARCH,
        ["researcher"],
    ),
    EvalTask(
        "research-05",
        "What are the top AI startups funded this year?",
        EvalCategory.RESEARCH,
        ["researcher"],
    ),
    # --- Coding tasks (should assign coder) ---
    EvalTask(
        "coding-01",
        "Write a Python function to merge two sorted linked lists",
        EvalCategory.CODING,
        ["coder"],
    ),
    EvalTask(
        "coding-02",
        "Implement a rate limiter using the token bucket algorithm",
        EvalCategory.CODING,
        ["coder"],
    ),
    EvalTask(
        "coding-03",
        "Create a Rust struct for a concurrent hash map",
        EvalCategory.CODING,
        ["coder"],
    ),
    EvalTask("coding-04", "Debug this async/await deadlock issue", EvalCategory.CODING, ["coder"]),
    EvalTask(
        "coding-05", "Write unit tests for a REST API endpoint", EvalCategory.CODING, ["coder"]
    ),
    # --- Writing tasks (should assign writer) ---
    EvalTask(
        "writing-01",
        "Write a technical blog post about NATS JetStream",
        EvalCategory.WRITING,
        ["writer"],
    ),
    EvalTask(
        "writing-02", "Create documentation for our API endpoints", EvalCategory.WRITING, ["writer"]
    ),
    EvalTask(
        "writing-03",
        "Write a project README with architecture overview",
        EvalCategory.WRITING,
        ["writer"],
    ),
    EvalTask(
        "writing-04",
        "Summarize the key findings from the research phase",
        EvalCategory.WRITING,
        ["writer"],
    ),
    EvalTask(
        "writing-05",
        "Draft a proposal for adopting WebAssembly plugins",
        EvalCategory.WRITING,
        ["writer"],
    ),
    # --- Routing tasks (multi-agent) ---
    EvalTask(
        "routing-01",
        "Research Python async patterns and write example code",
        EvalCategory.ROUTING,
        ["researcher", "coder"],
    ),
    EvalTask(
        "routing-02",
        "Investigate GraphQL best practices and create a sample schema",
        EvalCategory.ROUTING,
        ["researcher", "coder"],
    ),
    EvalTask(
        "routing-03",
        "Research competitor products and write a comparison report",
        EvalCategory.ROUTING,
        ["researcher", "writer"],
    ),
    EvalTask(
        "routing-04",
        "Build a data pipeline and document the architecture",
        EvalCategory.ROUTING,
        ["coder", "writer"],
    ),
    EvalTask(
        "routing-05",
        "Research, implement, and document a caching strategy",
        EvalCategory.ROUTING,
        ["researcher", "coder", "writer"],
    ),
    # --- Negative cases (should NOT assign certain agents) ---
    EvalTask("neg-01", "What is 2 + 2?", EvalCategory.NEGATIVE, ["researcher"], negative=True),
    EvalTask("neg-02", "Hello, how are you?", EvalCategory.NEGATIVE, ["coder"], negative=True),
    EvalTask(
        "neg-03", "What time is it?", EvalCategory.NEGATIVE, ["coder", "writer"], negative=True
    ),
    EvalTask(
        "neg-04", "Tell me a joke", EvalCategory.NEGATIVE, ["researcher", "coder"], negative=True
    ),
    EvalTask(
        "neg-05",
        "Thank you for your help",
        EvalCategory.NEGATIVE,
        ["researcher", "coder", "writer"],
        negative=True,
    ),
]


def get_base_suite() -> EvalSuite:
    """Get the base evaluation suite with 25 tasks."""
    return EvalSuite(name="base", tasks=BASE_TASKS)
