"""Unit tests for OpenAI model resolution helper and schema propagation."""

import pytest
from api.core.config import resolve_openai_model, settings
from api.schemas.draft import DraftChatStreamRequest
from api.schemas.library import GraphQueryRequest
from api.schemas.session import SessionChatMessageRequest


def test_openai_model_default_setting():
    """Verify default OPENAI_MODEL is 'gpt-6-luna'."""
    assert settings.OPENAI_MODEL == "gpt-6-luna"


@pytest.mark.parametrize(
    ("input_model", "expected_model"),
    [
        ("gpt-6-luna", "gpt-6-luna"),
        ("gpt-6.1-terra", "gpt-6.1-terra"),
        ("gpt-6.1-sol", "gpt-6.1-sol"),
        ("gpt-6-astra", "gpt-6-astra"),
        ("luna", "gpt-6-luna"),
        ("terra", "gpt-6.1-terra"),
        ("sol", "gpt-6.1-sol"),
        ("astra", "gpt-6-astra"),
        ("gpt-4o-mini", "gpt-4o-mini"),
        ("gpt-4o", "gpt-4o"),
        ("o3-mini", "o3-mini"),
        ("o1", "o1"),
        ("gpt-4.1", "gpt-4.1"),
        ("gpt-4.1-mini", "gpt-4.1-mini"),
        ("o1-mini", "o1-mini"),
        ("gpt-4-turbo", "gpt-4-turbo"),
        ("GPT-4o", "gpt-4o"),
        ("O3-MINI", "o3-mini"),
        ("  gpt-4o-mini  ", "gpt-4o-mini"),
        ("gpt-5.4-mini", "gpt-6-luna"),
        ("5.6 Luna", "gpt-6-luna"),
        ("unknown-future-model", "gpt-6-luna"),
        (None, "gpt-6-luna"),
        ("", "gpt-6-luna"),
        ("   ", "gpt-6-luna"),
    ],
)
def test_resolve_openai_model(input_model: str | None, expected_model: str):
    """Verify resolve_openai_model preserves valid models and maps legacy/invalid to gpt-6-luna."""
    assert resolve_openai_model(input_model) == expected_model


def test_session_chat_message_request_model_and_reasoning_effort():
    """Verify SessionChatMessageRequest supports model and reasoning_effort."""
    req = SessionChatMessageRequest(
        question="Explain attention mechanism",
        model="o3-mini",
        reasoning_effort="high",
    )
    assert req.model == "o3-mini"
    assert req.reasoning_effort == "high"

    # Default values
    req_default = SessionChatMessageRequest(question="Default test")
    assert req_default.model is None
    assert req_default.reasoning_effort == "medium"


def test_draft_chat_stream_request_model_and_reasoning_effort():
    """Verify DraftChatStreamRequest supports model and reasoning_effort."""
    req = DraftChatStreamRequest(
        prompt="Write abstract",
        model="gpt-4o",
        reasoning_effort="low",
    )
    assert req.model == "gpt-4o"
    assert req.reasoning_effort == "low"

    req_default = DraftChatStreamRequest(prompt="Write introduction")
    assert req_default.model is None
    assert req_default.reasoning_effort == "medium"


def test_graph_query_request_model_and_reasoning_effort():
    """Verify GraphQueryRequest supports model and reasoning_effort."""
    req = GraphQueryRequest(
        query="Synthesize findings across transformer papers",
        model="gpt-4.1",
        reasoning_effort="high",
    )
    assert req.model == "gpt-4.1"
    assert req.reasoning_effort == "high"

    req_default = GraphQueryRequest(query="Synthesize concepts")
    assert req_default.model is None
    assert req_default.reasoning_effort == "medium"
