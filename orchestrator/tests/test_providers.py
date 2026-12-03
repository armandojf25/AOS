"""Tests for multi-provider LLM management."""

import time

from src.models import MockChatModel
from src.providers import ProviderConfig, ProviderHealth, ProviderManager, ProviderStatus


def test_provider_health_starts_healthy():
    h = ProviderHealth()
    assert h.status == ProviderStatus.HEALTHY
    assert h.is_available


def test_provider_health_degrades_on_failure():
    h = ProviderHealth()
    h.record_failure("timeout")
    assert h.status == ProviderStatus.DEGRADED
    assert h.is_available


def test_provider_health_circuit_opens_after_three_failures():
    h = ProviderHealth()
    h.record_failure("error 1")
    h.record_failure("error 2")
    h.record_failure("error 3")
    assert h.status == ProviderStatus.DOWN
    assert not h.is_available  # circuit is open


def test_provider_health_recovers_on_success():
    h = ProviderHealth()
    h.record_failure("err")
    h.record_failure("err")
    h.record_success()
    assert h.status == ProviderStatus.HEALTHY
    assert h.consecutive_failures == 0


def test_provider_health_circuit_reopens_after_timeout():
    h = ProviderHealth()
    h.record_failure("err")
    h.record_failure("err")
    h.record_failure("err")
    assert not h.is_available
    # Simulate time passing beyond the circuit breaker window
    h.circuit_open_until = time.time() - 1
    assert h.is_available  # half-open


def test_provider_manager_returns_mock_in_mock_mode(monkeypatch):
    monkeypatch.setattr("src.providers.settings.mock_mode", True)
    mgr = ProviderManager()
    model = mgr.get_model()
    assert isinstance(model, MockChatModel)


def test_provider_manager_returns_mock_without_keys(monkeypatch):
    monkeypatch.setattr("src.providers.settings.mock_mode", False)
    monkeypatch.setattr("src.providers.settings.openai_api_key", "")
    monkeypatch.setattr("src.providers.settings.anthropic_api_key", "")
    # Use only providers that require API keys (not ollama)
    providers = [
        ProviderConfig(name="openai", model="gpt-4o", priority=1, api_key_env="AOS_OPENAI_API_KEY"),
    ]
    mgr = ProviderManager(providers=providers)
    model = mgr.get_model()
    assert isinstance(model, MockChatModel)


def test_provider_manager_status_report(monkeypatch):
    monkeypatch.setattr("src.providers.settings.mock_mode", False)
    monkeypatch.setattr("src.providers.settings.openai_api_key", "")
    monkeypatch.setattr("src.providers.settings.anthropic_api_key", "")
    mgr = ProviderManager()
    status = mgr.get_status()
    assert "openai" in status
    assert "status" in status["openai"]
    assert "detected" in status["openai"]


def test_invoke_with_fallback_uses_mock(monkeypatch):
    monkeypatch.setattr("src.providers.settings.mock_mode", True)
    from langchain_core.messages import HumanMessage

    mgr = ProviderManager()
    result = mgr.invoke_with_fallback([HumanMessage(content="hello")])
    assert result.content
