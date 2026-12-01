"""LLM provider configuration with mock support."""

from __future__ import annotations

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage

from src.config import settings


class MockChatModel(BaseChatModel):
    """Deterministic mock LLM for zero-API-key development.

    Returns structured responses based on the system prompt content,
    allowing the full graph to execute without any external API calls.

    The reviewer rejects on its first call and approves on subsequent
    calls, ensuring the review loop is exercised even in mock mode.
    """

    model_name: str = "mock-deterministic"
    _review_call_count: int = 0  # tracks reviewer calls to exercise the loop

    @property
    def _llm_type(self) -> str:
        return "mock-deterministic"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: object = None,
        **kwargs: object,
    ) -> object:
        from langchain_core.outputs import ChatGeneration, ChatResult

        response = self._build_response(messages)
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=response))])

    def _build_response(self, messages: list[BaseMessage]) -> str:
        """Build a deterministic response based on message context."""
        full_text = " ".join(m.content for m in messages if isinstance(m.content, str))
        lower = full_text.lower()

        # Supervisor routing — return JSON plan
        if "supervisor" in lower and "plan" in lower:
            return (
                '{"agents": ["researcher", "writer"], '
                '"reasoning": "The query requires research and synthesis."}'
            )

        # Reviewer — reject first call, approve subsequent (exercises the loop)
        if "review" in lower or "evaluate" in lower:
            MockChatModel._review_call_count += 1
            if MockChatModel._review_call_count <= 1:
                return (
                    '{"approved": false, '
                    '"summary": "Results need more depth and specific examples.", '
                    '"issues": ["Insufficient detail", "Missing concrete examples"], '
                    '"suggestions": ["Add specific data points", "Include source citations"]}'
                )
            return (
                '{"approved": true, '
                '"summary": "The results address the query adequately with good detail.", '
                '"issues": [], '
                '"suggestions": ["Consider adding more specific examples."]}'
            )

        # Researcher
        if "research" in lower or "search" in lower or "investigat" in lower:
            return (
                "Based on my research, here are the key findings:\n\n"
                "1. The topic has significant developments in recent years.\n"
                "2. Multiple authoritative sources confirm the main trends.\n"
                "3. There are three primary perspectives to consider.\n\n"
                "Sources consulted: academic papers, industry reports, expert analyses."
            )

        # Coder
        if "code" in lower or "implement" in lower or "program" in lower:
            return (
                "```python\n"
                "def solution(data: list) -> list:\n"
                '    """Process each item and collect results."""\n'
                "    results = []\n"
                "    for item in data:\n"
                "        results.append(transform(item))\n"
                "    return results\n"
                "```\n\n"
                "Uses a simple loop — could swap to a list comprehension but\n"
                "this reads better when transform() has side effects."
            )

        # Writer
        if "write" in lower or "draft" in lower or "synthe" in lower:
            return (
                "# Summary Report\n\n"
                "## Overview\n"
                "This report synthesizes the findings from the research phase.\n\n"
                "## Key Findings\n"
                "The analysis reveals several important patterns that merit attention.\n\n"
                "## Recommendations\n"
                "Based on the evidence, we recommend a phased approach to implementation."
            )

        # Default / fallback
        return "Processed the request. No specific agent pattern matched."


def get_chat_model() -> BaseChatModel:
    """Get the best available chat model via the provider manager.

    Tries providers in priority order with circuit breaker fallback.
    Returns mock when no API keys are available or mock_mode is on.
    """
    from src.providers import get_provider_manager

    return get_provider_manager().get_model()
