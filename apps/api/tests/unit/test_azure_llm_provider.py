"""Unit tests for Azure AI Foundry LLM provider switching and model mapping."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import openai
import pytest
from api.agents.openai_reasoning import (
    normalize_reasoning_effort,
    requires_responses_api_for_tools,
)
from api.core.config import (
    Settings,
    is_reasoning_first_model,
    resolve_openai_model,
)
from api.services.embedding_service import EmbeddingService
from api.services.openai_client_factory import (
    create_async_openai_client,
    create_openai_client,
    resolve_user_async_openai_client,
)
from pydantic import SecretStr


def test_settings_azure_provider_switches_active_credentials_and_normalizes_url(
    monkeypatch: pytest.MonkeyPatch,
):
    """Switching LLM_PROVIDER='azure' routes active LLM calls to Azure while preserving OpenAI embeddings."""
    monkeypatch.delenv("AZURE_OPENAI_EMBEDDING_MODEL", raising=False)
    monkeypatch.delenv("AZURE_OPENAI_EMBEDDING_BASE_URL", raising=False)
    monkeypatch.delenv("OPENAI_EMBEDDING_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_EMBEDDING_BASE_URL", raising=False)
    s = Settings(
        _env_file=None,
        LLM_PROVIDER="azure",
        OPENAI_API_KEY=SecretStr("sk-openai-original"),
        OPENAI_BASE_URL="https://api.openai.com/v1",
        AZURE_OPENAI_API_KEY=SecretStr("azure-key-123"),
        AZURE_OPENAI_BASE_URL="https://verischolar-resource.services.ai.azure.com/openai/v1/responses/",
        AZURE_OPENAI_MODEL="gpt-6-luna",
    )

    assert s.LLM_PROVIDER == "azure"
    assert s.AZURE_OPENAI_BASE_URL == "https://verischolar-resource.services.ai.azure.com/openai/v1"
    assert s.OPENAI_API_KEY is not None
    assert s.OPENAI_API_KEY.get_secret_value() == "azure-key-123"
    assert s.OPENAI_BASE_URL == "https://verischolar-resource.services.ai.azure.com/openai/v1"
    assert s.OPENAI_MODEL == "gpt-6-luna"

    # Original OpenAI credentials are preserved for embeddings
    assert s.OPENAI_EMBEDDING_API_KEY is not None
    assert s.OPENAI_EMBEDDING_API_KEY.get_secret_value() == "sk-openai-original"
    assert s.OPENAI_EMBEDDING_BASE_URL == "https://api.openai.com/v1"


def test_settings_openai_provider_ignores_azure_credentials():
    """Switching LLM_PROVIDER='openai' keeps OpenAI credentials even when Azure credentials exist."""
    s = Settings(
        _env_file=None,
        LLM_PROVIDER="openai",
        OPENAI_API_KEY=SecretStr("sk-openai-original"),
        OPENAI_BASE_URL="https://api.openai.com/v1",
        AZURE_OPENAI_API_KEY=SecretStr("azure-key-123"),
        AZURE_OPENAI_BASE_URL="https://verischolar-resource.services.ai.azure.com/openai/v1",
    )

    assert s.LLM_PROVIDER == "openai"
    assert s.OPENAI_API_KEY is not None
    assert s.OPENAI_API_KEY.get_secret_value() == "sk-openai-original"
    assert s.OPENAI_BASE_URL == "https://api.openai.com/v1"


def test_azure_provider_alias_normalized():
    """LLM_PROVIDER='azure-openai' or 'azure_openai' normalizes to 'azure'."""
    s = Settings(
        _env_file=None,
        LLM_PROVIDER="azure-openai",
        AZURE_OPENAI_API_KEY=SecretStr("azure-key-123"),
        AZURE_OPENAI_BASE_URL="https://verischolar-resource.services.ai.azure.com/openai/v1",
    )
    assert s.LLM_PROVIDER == "azure"


@pytest.mark.parametrize(
    ("model", "expected"),
    [
        ("gpt-6.2-sol", "gpt-6.2-sol"),
        ("gpt-6.2-astra", "gpt-6.2-astra"),
        ("GPT-6.2-SOL", "gpt-6.2-sol"),
    ],
)
def test_resolve_openai_model_supports_gpt62_models(model: str, expected: str):
    """gpt-6.2-sol and gpt-6.2-astra are recognized as valid reasoning-first models."""
    assert resolve_openai_model(model) == expected
    assert is_reasoning_first_model(expected) is True
    assert requires_responses_api_for_tools(expected) is True
    assert normalize_reasoning_effort(expected, "none") == "low"
    assert normalize_reasoning_effort(expected, "high") == "high"


def test_resolve_provider_model_maps_canonical_models_for_azure():
    """Azure provider maps canonical UI models to deployed Azure model names."""
    from api.core.config import resolve_provider_model

    assert resolve_provider_model("gpt-6-luna", provider="azure") == "gpt-6-luna"
    assert resolve_provider_model("gpt-6.1-sol", provider="azure") == "gpt-6.2-sol"
    assert resolve_provider_model("gpt-6-astra", provider="azure") == "gpt-6.2-astra"
    assert resolve_provider_model("gpt-6.1-terra", provider="azure") == "gpt-6-luna"
    assert resolve_provider_model("gpt-6.2-sol", provider="azure") == "gpt-6.2-sol"
    assert resolve_provider_model("gpt-6.2-astra", provider="azure") == "gpt-6.2-astra"

    # OpenAI provider keeps canonical names unchanged
    assert resolve_provider_model("gpt-6.1-sol", provider="openai") == "gpt-6.1-sol"
    assert resolve_provider_model("gpt-6-astra", provider="openai") == "gpt-6-astra"
    assert resolve_provider_model("gpt-6.1-terra", provider="openai") == "gpt-6.1-terra"


@pytest.mark.asyncio
async def test_azure_async_client_translates_canonical_model_on_responses_create():
    """AsyncOpenAI client for Azure translates canonical model names transparently."""
    client = create_async_openai_client(
        api_key="azure-test-key",
        base_url="https://verischolar-resource.services.ai.azure.com/openai/v1",
        use_pool=False,
    )
    assert isinstance(client, openai.AsyncOpenAI)

    # Verify the wrapper translates model before delegating to the underlying create method
    underlying = AsyncMock(return_value=MagicMock(output_text="Paris"))
    # Re-attach mock underneath the Azure wrapper by testing through _wrap_azure_model_mapping
    from api.services.openai_client_factory import _wrap_azure_model_mapping

    fake_client = MagicMock()
    fake_client.responses.create = underlying
    fake_client.chat.completions.create = underlying
    _wrap_azure_model_mapping(fake_client)

    await fake_client.responses.create(model="gpt-6.1-sol", input="Hello")
    assert underlying.call_args.kwargs["model"] == "gpt-6.2-sol"

    await fake_client.responses.create(model="gpt-6-astra", input="Hello")
    assert underlying.call_args.kwargs["model"] == "gpt-6.2-astra"

    await fake_client.chat.completions.create(model="gpt-6.1-terra", messages=[])
    assert underlying.call_args.kwargs["model"] == "gpt-6-luna"


def test_azure_sync_client_is_real_openai_instance():
    """Sync OpenAI client for Azure returns a real OpenAI instance."""
    client = create_openai_client(
        api_key="azure-test-key",
        base_url="https://verischolar-resource.services.ai.azure.com/openai/v1",
        use_pool=False,
    )
    assert isinstance(client, openai.OpenAI)


@pytest.mark.asyncio
async def test_user_byok_openai_key_uses_openai_base_url_when_server_is_azure(monkeypatch):
    """User-supplied sk-... BYOK key still routes to OpenAI even if server LLM_PROVIDER='azure'."""
    from api.core import config

    monkeypatch.setattr(config.settings, "ENVIRONMENT", "development")
    monkeypatch.setattr(config.settings, "LLM_PROVIDER", "azure")
    monkeypatch.setattr(
        config.settings,
        "OPENAI_BASE_URL",
        "https://verischolar-resource.services.ai.azure.com/openai/v1",
    )

    client = await resolve_user_async_openai_client(explicit_key="sk-proj-user-byok-key")
    assert isinstance(client, openai.AsyncOpenAI)
    assert str(client.base_url).rstrip("/") == "https://api.openai.com/v1"


def test_embedding_service_prefers_preserved_openai_embedding_credentials(monkeypatch):
    """EmbeddingService uses OPENAI_EMBEDDING_* when LLM_PROVIDER='azure'."""
    from api.services import embedding_service as emb_mod

    monkeypatch.setattr(
        emb_mod.settings, "OPENAI_EMBEDDING_API_KEY", SecretStr("sk-embed-openai"), raising=False
    )
    monkeypatch.setattr(
        emb_mod.settings, "OPENAI_EMBEDDING_BASE_URL", "https://api.openai.com/v1", raising=False
    )
    monkeypatch.setattr(emb_mod.settings, "OPENAI_API_KEY", SecretStr("azure-llm-key"))
    monkeypatch.setattr(
        emb_mod.settings,
        "OPENAI_BASE_URL",
        "https://verischolar-resource.services.ai.azure.com/openai/v1",
    )

    svc = EmbeddingService()
    assert svc.api_key == "sk-embed-openai"
    assert svc.base_url == "https://api.openai.com/v1"


def test_settings_azure_embedding_model_routes_embeddings_to_azure():
    """When AZURE_OPENAI_EMBEDDING_MODEL is set under LLM_PROVIDER='azure', embeddings route to Azure."""
    s = Settings(
        _env_file=None,
        LLM_PROVIDER="azure",
        OPENAI_API_KEY=SecretStr("sk-openai-original"),
        OPENAI_BASE_URL="https://api.openai.com/v1",
        AZURE_OPENAI_API_KEY=SecretStr("azure-key-123"),
        AZURE_OPENAI_BASE_URL="https://verischolar-resource.services.ai.azure.com/openai/v1",
        AZURE_OPENAI_EMBEDDING_MODEL="text-embedding-3-small",
        AZURE_OPENAI_EMBEDDING_BASE_URL="https://verischolar-resource.services.ai.azure.com",
    )

    assert s.OPENAI_EMBEDDING_API_KEY is not None
    assert s.OPENAI_EMBEDDING_API_KEY.get_secret_value() == "azure-key-123"
    assert (
        s.OPENAI_EMBEDDING_BASE_URL
        == "https://verischolar-resource.services.ai.azure.com/openai/v1"
    )
    assert s.OPENAI_EMBEDDING_MODEL == "text-embedding-3-small"
