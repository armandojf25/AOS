"""Tests for LLM model factory and mock model."""

from langchain_core.messages import HumanMessage, SystemMessage

from src.models import MockChatModel, get_chat_model


def test_mock_model_returns_response():
    model = MockChatModel()
    response = model.invoke([HumanMessage(content="Hello")])
    assert response.content
    assert isinstance(response.content, str)


def test_mock_model_routes_research():
    model = MockChatModel()
    response = model.invoke(
        [
            SystemMessage(content="You are a researcher"),
            HumanMessage(content="Research the topic of AI"),
        ]
    )
    assert "findings" in response.content.lower() or "research" in response.content.lower()


def test_mock_model_routes_code():
    model = MockChatModel()
    response = model.invoke(
        [
            SystemMessage(content="You are a coder"),
            HumanMessage(content="Implement a solution"),
        ]
    )
    # Should produce a code block
    assert "```" in response.content


def test_mock_model_routes_writing():
    model = MockChatModel()
    response = model.invoke(
        [
            SystemMessage(content="You are a writer"),
            HumanMessage(content="Write a draft report"),
        ]
    )
    assert "report" in response.content.lower() or "summary" in response.content.lower()


def test_mock_model_supervisor_plan():
    model = MockChatModel()
    response = model.invoke(
        [
            SystemMessage(content="You are a supervisor. Create a plan."),
            HumanMessage(content="Plan for this query"),
        ]
    )
    assert "agents" in response.content


def test_mock_model_reviewer():
    model = MockChatModel()
    response = model.invoke(
        [
            SystemMessage(content="Review and evaluate these results"),
            HumanMessage(content="Please review"),
        ]
    )
    assert "approved" in response.content


def test_get_chat_model_returns_mock_in_mock_mode(monkeypatch):
    monkeypatch.setattr("src.config.settings.mock_mode", True)
    model = get_chat_model()
    assert isinstance(model, MockChatModel)


def test_get_chat_model_returns_mock_without_api_key(monkeypatch):
    monkeypatch.setattr("src.config.settings.mock_mode", False)
    monkeypatch.setattr("src.config.settings.openai_api_key", "")
    model = get_chat_model()
    assert isinstance(model, MockChatModel)
