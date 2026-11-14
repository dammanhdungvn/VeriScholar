import pytest
from pydantic import ValidationError


def test_production_rejects_mock_llm_provider():
    from api.core.config import Settings

    with pytest.raises(ValidationError, match="mock"):
        Settings(_env_file=None, ENVIRONMENT="production", LLM_PROVIDER="mock")

    s = Settings(_env_file=None, ENVIRONMENT="development", LLM_PROVIDER="mock")
    assert s.LLM_PROVIDER == "mock"


def test_should_use_mock_llm_precedence(monkeypatch):
    from api.adapters.mock_llm import should_use_mock_llm
    from api.core import config

    monkeypatch.setattr(config.settings, "ENVIRONMENT", "development")
    monkeypatch.setattr(config.settings, "LLM_PROVIDER", "mock")
    assert should_use_mock_llm(None) is True
    assert should_use_mock_llm("") is True
    assert should_use_mock_llm("sk-real-user-key-123") is False  # Auto-upgrades to real key

    monkeypatch.setattr(config.settings, "LLM_PROVIDER", "openai")
    assert should_use_mock_llm(None) is False

    monkeypatch.setattr(config.settings, "LLM_PROVIDER", "mock")
    monkeypatch.setattr(config.settings, "ENVIRONMENT", "production")
    assert should_use_mock_llm(None) is False


@pytest.mark.asyncio
async def test_mock_openai_client_streams_valid_events_across_all_three_agents(monkeypatch):
    from api.agents.graph_agent import GraphAgent
    from api.agents.latex_coauthor_agent import LatexCoauthorAgent
    from api.core import config

    monkeypatch.setattr(config.settings, "ENVIRONMENT", "development")
    monkeypatch.setattr(config.settings, "LLM_PROVIDER", "mock")
    monkeypatch.setattr(config.settings, "OPENAI_API_KEY", None)

    graph_agent = GraphAgent()
    graph_events = [
        ev
        async for ev in graph_agent.stream_chat(
            user_id="00000000-0000-0000-0000-000000000001", message="Explain attention graph"
        )
    ]
    assert any(
        ev.get("type") in ("token", "delta") or ev.get("event") == "delta" for ev in graph_events
    )

    coauthor = LatexCoauthorAgent()
    coauthor_events = [
        ev
        async for ev in coauthor.run_stream(
            draft_id="00000000-0000-0000-0000-000000000002",
            user_id="00000000-0000-0000-0000-000000000001",
            message="Add comparison table",
            main_tex="\\documentclass{article}\\begin{document}Hello\\end{document}",
        )
    ]
    assert any(ev.get("event") == "delta" or ev.get("type") == "token" for ev in coauthor_events)


@pytest.mark.asyncio
async def test_session_chat_service_resolves_mock_client_or_openai(monkeypatch):
    import openai
    from api.adapters.mock_llm import LocalMockOpenAIClient
    from api.core import config
    from api.services.session_chat_service import SessionChatService

    monkeypatch.setattr(config.settings, "ENVIRONMENT", "development")
    monkeypatch.setattr(config.settings, "LLM_PROVIDER", "mock")
    monkeypatch.setattr(config.settings, "OPENAI_API_KEY", None)

    service = SessionChatService(db=None)

    # When no key is present, should resolve to LocalMockOpenAIClient
    _model, client = await service._resolve_active_model_and_client(user_id=None, api_key=None)
    assert isinstance(client, LocalMockOpenAIClient)

    # When a BYOK key is present, should auto-upgrade to real AsyncOpenAI
    _model, client_real = await service._resolve_active_model_and_client(
        user_id=None, api_key="sk-byok-test-key"
    )
    assert isinstance(client_real, openai.AsyncOpenAI)


@pytest.mark.asyncio
async def test_socratic_agent_with_mock_client():
    from api.adapters.mock_llm import LocalMockOpenAIClient
    from api.agents.socratic_agent import SocraticAgent

    client = LocalMockOpenAIClient()
    agent = SocraticAgent(openai_client=client)

    events = [
        ev
        async for ev in agent.execute_turn(
            user_query="What is the core contribution?",
            session_id="00000000-0000-0000-0000-000000000001",
        )
    ]
    types = [ev.get("type") for ev in events]
    assert "token" in types
    assert "done" in types


@pytest.mark.asyncio
async def test_resolve_openai_key_for_user_fallbacks(monkeypatch):
    from api.adapters.mock_llm import resolve_openai_key_for_user
    from api.core import config
    from pydantic import SecretStr

    # 1. Explicit key takes top precedence
    assert (
        await resolve_openai_key_for_user(user_id=None, db=None, explicit_key="sk-explicit")
        == "sk-explicit"
    )

    # 2. Falls back to settings.OPENAI_API_KEY when no DB/user key
    monkeypatch.setattr(config.settings, "OPENAI_API_KEY", SecretStr("sk-system-key"))
    assert await resolve_openai_key_for_user(user_id=None, db=None) == "sk-system-key"

    # 3. Returns None if settings key is unset
    monkeypatch.setattr(config.settings, "OPENAI_API_KEY", None)
    assert await resolve_openai_key_for_user(user_id=None, db=None) is None
