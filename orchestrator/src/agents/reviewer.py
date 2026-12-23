"""Reviewer agent — evaluates outputs and decides if another iteration is needed."""

from __future__ import annotations

import json
import logging

from langchain_core.messages import HumanMessage, SystemMessage

from src.models import get_chat_model
from src.state import AgentState, ReviewFeedback

logger = logging.getLogger(__name__)

REVIEWER_PROMPT = """\
You are a Quality Reviewer. Your job is to evaluate the outputs produced by
specialist agents and decide whether the results are acceptable.

Respond with a JSON object containing:
- "approved": boolean — true if results meet quality standards
- "summary": string — brief summary of your assessment
- "issues": list of strings — specific problems found (empty if approved)
- "suggestions": list of strings — improvements for next iteration

Be constructive but critical. Approve only if the results genuinely address
the original query with sufficient quality.
"""


async def reviewer_node(state: AgentState) -> dict:
    """Review task results and provide feedback.

    Uses async streaming (astream) for token-level output.
    """
    model = get_chat_model()
    query = state["query"]

    # Compile results for review
    results_summary = []
    for result in state.get("task_results", []):
        status = "SUCCESS" if result.success else f"FAILED: {result.error}"
        results_summary.append(f"[{result.agent}] ({status}):\n{result.content}")

    all_results = (
        "\n\n---\n\n".join(results_summary) if results_summary else "No results to review."
    )

    messages = [
        SystemMessage(content=REVIEWER_PROMPT),
        HumanMessage(
            content=(
                f"Original query: {query}\n\n"
                f"Results to review:\n\n{all_results}\n\n"
                "Evaluate these results and respond with your JSON assessment."
            )
        ),
    ]

    try:
        chunks: list[str] = []
        async for chunk in model.astream(messages):
            token = chunk.content if isinstance(chunk.content, str) else str(chunk.content)
            chunks.append(token)
        content = "".join(chunks)

        feedback_data = json.loads(content)

        review = ReviewFeedback(
            approved=feedback_data.get("approved", True),
            summary=feedback_data.get("summary", "Review completed."),
            issues=feedback_data.get("issues", []),
            suggestions=feedback_data.get("suggestions", []),
        )
    except (json.JSONDecodeError, KeyError) as e:
        logger.warning("Failed to parse review response: %s. Approving by default.", e)
        review = ReviewFeedback(
            approved=True,
            summary="Auto-approved: could not parse reviewer response.",
            issues=[],
            suggestions=[],
        )

    iteration = state.get("iteration", 0) + 1
    logger.info(
        "Review iteration %d: approved=%s, issues=%d",
        iteration,
        review.approved,
        len(review.issues),
    )

    return {
        "review": review,
        "iteration": iteration,
    }
