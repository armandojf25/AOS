"""Multi-provider LLM manager with automatic fallback.

Tries providers in priority order. If one fails, we try the next.
Circuit breaker trips after 3 consecutive failures (60s cooldown).

TODO: load provider chain from infra/providers.toml instead of hardcoding
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage

from src.config import settings
from src.models import MockChatModel

logger = logging.getLogger(__name__)


class ProviderStatus(Enum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    DOWN = "down"


@dataclass
class ProviderConfig:
    """Configuration for a single LLM provider."""

    name: str
    model: str
    priority: int
    api_key_env: str = ""
    base_url: str | None = None
    fallback_on: list[str] = field(default_factory=lambda: ["timeout", "rate_limit", "error"])
    timeout: float = 30.0


@dataclass
class ProviderHealth:
    """Runtime health state for a provider."""

    status: ProviderStatus = ProviderStatus.HEALTHY
    consecutive_failures: int = 0
    last_failure_time: float = 0
    last_error: str = ""
    circuit_open_until: float = 0

    @property
    def is_available(self) -> bool:
        """Check if provider is available (circuit breaker not open)."""
        if self.status == ProviderStatus.DOWN:
            # Half-open: allow retry once cooldown expires
            return time.time() >= self.circuit_open_until
        return True

    def record_success(self) -> None:
        self.consecutive_failures = 0
        self.status = ProviderStatus.HEALTHY

    def record_failure(self, error: str) -> None:
        self.consecutive_failures += 1
        self.last_failure_time = time.time()
        self.last_error = error

        if self.consecutive_failures >= 3:
            self.status = ProviderStatus.DOWN
            self.circuit_open_until = time.time() + 60  # 60s circuit breaker
            logger.warning("Provider circuit breaker OPEN (3 consecutive failures, cooldown 60s)")
        elif self.consecutive_failures >= 1:
            self.status = ProviderStatus.DEGRADED


# Default provider chain (priority order)
DEFAULT_PROVIDERS: list[ProviderConfig] = [
    ProviderConfig(
        name="openai",
        model="gpt-4o",
        priority=1,
        api_key_env="AOS_OPENAI_API_KEY",
    ),
    ProviderConfig(
        name="anthropic",
        model="claude-sonnet-4-20250514",
        priority=2,
        api_key_env="AOS_ANTHROPIC_API_KEY",
        fallback_on=["timeout", "rate_limit", "error"],
    ),
    ProviderConfig(
        name="ollama",
        model="llama3.3",
        priority=3,
        base_url="http://localhost:11434",
        fallback_on=["all"],
    ),
]


class ProviderManager:
    """Manages multiple LLM providers with automatic fallback and circuit breakers."""

    def __init__(self, providers: list[ProviderConfig] | None = None) -> None:
        self.providers = sorted(providers or DEFAULT_PROVIDERS, key=lambda p: p.priority)
        self.health: dict[str, ProviderHealth] = {p.name: ProviderHealth() for p in self.providers}
        self._detected: dict[str, bool] = {}
        self._detect_available_keys()

    def _detect_available_keys(self) -> None:
        """Detect which API keys are available in the environment."""
        import os

        for provider in self.providers:
            if provider.name == "ollama":
                self._detected[provider.name] = True  # local, no key needed
            elif provider.api_key_env:
                key = os.environ.get(provider.api_key_env, "") or getattr(
                    settings, provider.api_key_env.lower().removeprefix("aos_"), ""
                )
                self._detected[provider.name] = bool(key)
            else:
                self._detected[provider.name] = False

        detected_names = [n for n, v in self._detected.items() if v]
        logger.info("Detected provider API keys: %s", detected_names or ["none — using mock"])

    def _build_model(self, provider: ProviderConfig) -> BaseChatModel | None:
        """Build a LangChain chat model for the given provider."""
        import os

        if provider.name == "openai":
            key = os.environ.get(provider.api_key_env, "") or settings.openai_api_key
            if not key:
                return None
            from langchain_openai import ChatOpenAI

            return ChatOpenAI(
                model=provider.model, api_key=key, temperature=0, timeout=provider.timeout
            )

        if provider.name == "anthropic":
            key = os.environ.get(provider.api_key_env, "") or settings.anthropic_api_key
            if not key:
                return None
            try:
                from langchain_community.chat_models import ChatAnthropic

                return ChatAnthropic(
                    model=provider.model, api_key=key, temperature=0, timeout=provider.timeout
                )
            except ImportError:
                logger.warning("langchain-anthropic not installed, skipping Anthropic provider")
                return None

        if provider.name == "ollama":
            try:
                from langchain_community.chat_models import ChatOllama

                return ChatOllama(model=provider.model, base_url=provider.base_url, temperature=0)
            except ImportError:
                logger.warning("langchain-community Ollama not available")
                return None

        logger.warning("Unknown provider: %s", provider.name)
        return None

    def get_model(self) -> BaseChatModel:
        """Get the best available model, with fallback chain.

        Tries providers in priority order, skipping those with:
        - No API key detected
        - Circuit breaker open
        Falls back to MockChatModel if nothing else works.
        """
        if settings.mock_mode:
            logger.info("Mock mode enabled — using MockChatModel")
            return MockChatModel()

        for provider in self.providers:
            # Skip providers without keys
            if not self._detected.get(provider.name, False):
                continue

            # Check circuit breaker
            health = self.health[provider.name]
            if not health.is_available:
                logger.debug("Skipping %s (circuit breaker open)", provider.name)
                continue

            model = self._build_model(provider)
            if model is not None:
                logger.info("Using provider: %s (%s)", provider.name, provider.model)
                return model

        logger.info("No providers available — using MockChatModel (zero API keys mode)")
        return MockChatModel()

    def invoke_with_fallback(self, messages: list[BaseMessage]) -> Any:
        """Invoke the LLM with automatic fallback across providers.

        On failure, records the error, advances to the next provider, and retries.
        """
        if settings.mock_mode:
            return MockChatModel().invoke(messages)

        last_error: Exception | None = None

        for provider in self.providers:
            if not self._detected.get(provider.name, False):
                continue

            health = self.health[provider.name]
            if not health.is_available:
                continue

            model = self._build_model(provider)
            if model is None:
                continue

            try:
                result = model.invoke(messages)
                health.record_success()
                return result
            except Exception as e:
                error_type = type(e).__name__
                logger.warning(
                    "Provider %s failed (%s: %s), trying next",
                    provider.name,
                    error_type,
                    str(e)[:100],
                )
                health.record_failure(f"{error_type}: {e}")
                last_error = e

        # All providers failed — use mock as last resort
        logger.error("All providers failed, falling back to mock. Last error: %s", last_error)
        return MockChatModel().invoke(messages)

    def get_status(self) -> dict[str, dict]:
        """Get health status of all providers."""
        return {
            name: {
                "status": health.status.value,
                "detected": self._detected.get(name, False),
                "consecutive_failures": health.consecutive_failures,
                "last_error": health.last_error,
            }
            for name, health in self.health.items()
        }


# Thread-safe global singleton
_manager: ProviderManager | None = None
_manager_lock = threading.Lock()


def get_provider_manager() -> ProviderManager:
    """Get or create the global provider manager (thread-safe)."""
    global _manager
    if _manager is None:
        with _manager_lock:
            if _manager is None:  # double-checked locking
                _manager = ProviderManager()
    return _manager
