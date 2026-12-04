"""Centralized OpenAI client factory with HTTP connection pooling.

All production OpenAI SDK clients in VeriScholar MUST be created through this
module (enforced by `test_no_unmanaged_openai_clients` in
`apps/api/tests/test_architecture_boundary.py`).
"""

from __future__ import annotations

import asyncio
import functools
import hashlib
from typing import Any
from uuid import UUID

import httpx
import structlog
from api.adapters.mock_llm import resolve_openai_key_for_user, should_use_mock_llm
from api.core.config import resolve_provider_model, settings
from openai import AsyncOpenAI, OpenAI

logger = structlog.get_logger("api.services.openai_client_factory")

_ASYNC_CLIENTS: dict[tuple[str, str, float], AsyncOpenAI] = {}
_SYNC_CLIENTS: dict[tuple[str, str, float], OpenAI] = {}
_SHARED_ASYNC_HTTP: httpx.AsyncClient | None = None
_SHARED_ASYNC_LOOP: asyncio.AbstractEventLoop | None = None
_SHARED_SYNC_HTTP: httpx.Client | None = None


def _get_running_loop_safe() -> asyncio.AbstractEventLoop | None:
    try:
        return asyncio.get_running_loop()
    except RuntimeError:
        return None


def _reset_async_pool_if_stale() -> asyncio.AbstractEventLoop | None:
    global _SHARED_ASYNC_HTTP, _SHARED_ASYNC_LOOP
    current_loop = _get_running_loop_safe()
    loop_changed = (
        current_loop is not None
        and _SHARED_ASYNC_LOOP is not None
        and _SHARED_ASYNC_LOOP is not current_loop
    )
    pool_closed = isinstance(_SHARED_ASYNC_HTTP, httpx.AsyncClient) and _SHARED_ASYNC_HTTP.is_closed
    if loop_changed or pool_closed:
        _ASYNC_CLIENTS.clear()
        _SHARED_ASYNC_HTTP = None
        _SHARED_ASYNC_LOOP = None
    return current_loop


def _resolve_raw_key(api_key: Any) -> str:
    if api_key is None:
        raw = settings.OPENAI_API_KEY
    else:
        raw = api_key
    if raw is None:
        return ""
    if hasattr(raw, "get_secret_value"):
        return str(raw.get_secret_value() or "").strip()
    return str(raw).strip()


def _key_fingerprint(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()[:16]


def _is_azure_endpoint(base_url: str) -> bool:
    """Return True when the target base URL belongs to Azure AI Foundry / Azure OpenAI."""
    lowered = (base_url or "").strip().lower()
    return "azure.com" in lowered


def _wrap_azure_model_mapping(client: Any) -> Any:
    """Transparently map canonical VeriScholar model names to Azure deployment names."""
    if getattr(client, "_vs_azure_model_wrapped", False) is True:
        return client

    def _wrap_create(resource: Any) -> None:
        orig_create = getattr(resource, "create", None)
        if not callable(orig_create) or getattr(orig_create, "_vs_azure_wrapped", False) is True:
            return

        @functools.wraps(orig_create)
        def _mapped_create(*args: Any, **kwargs: Any) -> Any:
            if "model" in kwargs and isinstance(kwargs["model"], str):
                kwargs["model"] = resolve_provider_model(kwargs["model"], provider="azure")
            return orig_create(*args, **kwargs)

        _mapped_create._vs_azure_wrapped = True  # type: ignore[attr-defined]
        resource.create = _mapped_create

    responses_res = getattr(client, "responses", None)
    if responses_res is not None:
        _wrap_create(responses_res)

    chat_res = getattr(client, "chat", None)
    completions_res = getattr(chat_res, "completions", None) if chat_res is not None else None
    if completions_res is not None:
        _wrap_create(completions_res)

    client._vs_azure_model_wrapped = True
    return client


def _get_shared_async_http(timeout: float) -> httpx.AsyncClient:
    global _SHARED_ASYNC_HTTP, _SHARED_ASYNC_LOOP
    current_loop = _reset_async_pool_if_stale()
    if (
        _SHARED_ASYNC_HTTP is None
        or not isinstance(_SHARED_ASYNC_HTTP, httpx.AsyncClient)
        or _SHARED_ASYNC_HTTP.is_closed
    ):
        client = httpx.AsyncClient(
            timeout=httpx.Timeout(timeout, connect=15.0),
            limits=httpx.Limits(max_connections=100, max_keepalive_connections=30),
        )
        if isinstance(client, httpx.AsyncClient):
            _SHARED_ASYNC_HTTP = client
            _SHARED_ASYNC_LOOP = current_loop
        return client
    if _SHARED_ASYNC_LOOP is None and current_loop is not None:
        _SHARED_ASYNC_LOOP = current_loop
    return _SHARED_ASYNC_HTTP


def _get_shared_sync_http(timeout: float) -> httpx.Client:
    global _SHARED_SYNC_HTTP
    if (
        _SHARED_SYNC_HTTP is None
        or not isinstance(_SHARED_SYNC_HTTP, httpx.Client)
        or _SHARED_SYNC_HTTP.is_closed
    ):
        client = httpx.Client(
            timeout=httpx.Timeout(timeout, connect=15.0),
            limits=httpx.Limits(max_connections=50, max_keepalive_connections=20),
        )
        if isinstance(client, httpx.Client):
            _SHARED_SYNC_HTTP = client
        return client
    return _SHARED_SYNC_HTTP


def create_async_openai_client(
    api_key: Any = None,
    base_url: str | None = None,
    timeout: float = 120.0,
    max_retries: int = 2,
    use_pool: bool = True,
) -> AsyncOpenAI:
    """Return a pooled AsyncOpenAI client for the given credentials and base URL."""
    resolved_key = _resolve_raw_key(api_key)
    resolved_base_url = (base_url or getattr(settings, "OPENAI_BASE_URL", None) or "").strip()
    cache_key = (_key_fingerprint(resolved_key), resolved_base_url, float(timeout))

    if use_pool:
        _reset_async_pool_if_stale()
        cached = _ASYNC_CLIENTS.get(cache_key)
        if cached is not None and not getattr(getattr(cached, "_client", None), "is_closed", False):
            return cached

    kwargs: dict[str, Any] = {
        "api_key": resolved_key,
        "timeout": timeout,
        "max_retries": max_retries,
    }
    if resolved_base_url:
        kwargs["base_url"] = resolved_base_url
    http_client: Any = None
    if use_pool:
        http_client = _get_shared_async_http(timeout)
        kwargs["http_client"] = http_client

    client = AsyncOpenAI(**kwargs)
    if _is_azure_endpoint(resolved_base_url):
        _wrap_azure_model_mapping(client)
    if use_pool and isinstance(http_client, httpx.AsyncClient):
        _ASYNC_CLIENTS[cache_key] = client
    return client


async def resolve_user_async_openai_client(
    *,
    user_id: UUID | str | None = None,
    db: Any = None,
    explicit_client: Any = None,
    explicit_key: str | None = None,
    timeout: float = 120.0,
) -> Any | None:
    """Resolve an AsyncOpenAI client honoring explicit client, user BYOK key, and mock gate."""
    if explicit_client is not None:
        return explicit_client

    effective_key = await resolve_openai_key_for_user(
        user_id=user_id,
        db=db,
        explicit_key=explicit_key,
    )
    if should_use_mock_llm(effective_key):
        return None

    if effective_key:
        is_test_dummy = (
            getattr(settings, "ENVIRONMENT", "") == "test"
            and effective_key == "sk-mock-key-for-unit-tests"
        )
        if not is_test_dummy:
            try:
                resolved_base_url = getattr(settings, "OPENAI_BASE_URL", None) or ""
                # If a user supplies an OpenAI BYOK key (sk-...) while the server is on Azure,
                # route that user's BYOK calls to OpenAI's official API endpoint.
                if (
                    isinstance(effective_key, str)
                    and effective_key.startswith("sk-")
                    and _is_azure_endpoint(resolved_base_url)
                ):
                    resolved_base_url = "https://api.openai.com/v1"
                return create_async_openai_client(
                    api_key=effective_key,
                    base_url=resolved_base_url,
                    timeout=timeout,
                )
            except Exception as exc:
                logger.warning(
                    "openai_client_resolve_failed",
                    user_id=str(user_id) if user_id else None,
                    error=str(exc),
                )
    return None


def create_openai_client(
    api_key: Any = None,
    base_url: str | None = None,
    timeout: float = 120.0,
    max_retries: int = 2,
    use_pool: bool = True,
) -> OpenAI:
    """Return a pooled synchronous OpenAI client."""
    resolved_key = _resolve_raw_key(api_key)
    resolved_base_url = (base_url or getattr(settings, "OPENAI_BASE_URL", None) or "").strip()
    cache_key = (_key_fingerprint(resolved_key), resolved_base_url, float(timeout))

    if use_pool and cache_key in _SYNC_CLIENTS:
        return _SYNC_CLIENTS[cache_key]

    kwargs: dict[str, Any] = {
        "api_key": resolved_key,
        "timeout": timeout,
        "max_retries": max_retries,
    }
    if resolved_base_url:
        kwargs["base_url"] = resolved_base_url
    http_client: Any = None
    if use_pool:
        http_client = _get_shared_sync_http(timeout)
        kwargs["http_client"] = http_client

    client = OpenAI(**kwargs)
    if _is_azure_endpoint(resolved_base_url):
        _wrap_azure_model_mapping(client)
    if use_pool and isinstance(http_client, httpx.Client):
        _SYNC_CLIENTS[cache_key] = client
    return client


async def close_shared_openai_clients() -> None:
    """Close shared OpenAI HTTP connection pools gracefully on shutdown."""
    global _SHARED_ASYNC_HTTP, _SHARED_ASYNC_LOOP, _SHARED_SYNC_HTTP
    _ASYNC_CLIENTS.clear()
    _SYNC_CLIENTS.clear()

    if _SHARED_ASYNC_HTTP is not None and not _SHARED_ASYNC_HTTP.is_closed:
        try:
            await _SHARED_ASYNC_HTTP.aclose()
        except Exception as exc:
            logger.debug("openai_async_http_close_failed", error=str(exc))
    _SHARED_ASYNC_HTTP = None
    _SHARED_ASYNC_LOOP = None

    if _SHARED_SYNC_HTTP is not None and not _SHARED_SYNC_HTTP.is_closed:
        try:
            _SHARED_SYNC_HTTP.close()
        except Exception as exc:
            logger.debug("openai_sync_http_close_failed", error=str(exc))
    _SHARED_SYNC_HTTP = None
