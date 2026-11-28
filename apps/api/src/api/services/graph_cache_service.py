"""Versioned Redis cache service for personal academic knowledge graph payloads."""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

import structlog
from api.core.config import settings

logger = structlog.get_logger("api.services.graph_cache_service")

DEFAULT_GRAPH_CACHE_TTL_SECONDS = 300
REDIS_GRAPH_VERSION_PREFIX = "verischolar:graph_ver"
REDIS_GRAPH_PAYLOAD_PREFIX = "verischolar:graph"


class GraphCacheService:
    """Versioned Redis cache for `/api/v1/library/graph` with O(1) per-user invalidation."""

    def __init__(
        self,
        redis_url: str | None = None,
        redis_client: Any = None,
        default_ttl_seconds: int = DEFAULT_GRAPH_CACHE_TTL_SECONDS,
    ) -> None:
        self.redis_url = redis_url if redis_url is not None else settings.REDIS_URL
        self.default_ttl_seconds = default_ttl_seconds
        self._redis_client: Any = redis_client
        self._redis_available: bool = redis_client is not None or bool(self.redis_url)

    async def _get_redis(self) -> Any:
        if self._redis_client is None and self._redis_available and self.redis_url:
            try:
                import redis.asyncio as aioredis

                self._redis_client = aioredis.from_url(
                    self.redis_url,
                    decode_responses=True,
                    socket_connect_timeout=1.0,
                )
            except Exception as exc:
                logger.warning("redis_graph_cache_init_failed", error=str(exc))
                self._redis_available = False
        return self._redis_client

    @staticmethod
    def _version_key(user_id: UUID) -> str:
        return f"{REDIS_GRAPH_VERSION_PREFIX}:{user_id}"

    @staticmethod
    def _payload_key(
        user_id: UUID,
        version: int,
        folder_id: UUID | None,
        include_subfolders: bool,
        include_benchmarks: bool,
    ) -> str:
        return (
            f"{REDIS_GRAPH_PAYLOAD_PREFIX}:{user_id}:v{version}:"
            f"{folder_id or 'all'}:{int(include_subfolders)}:{int(include_benchmarks)}"
        )

    async def _get_user_version(self, client: Any, user_id: UUID) -> int:
        raw_version = await client.get(self._version_key(user_id))
        if raw_version is None:
            return 0
        try:
            return int(raw_version)
        except (TypeError, ValueError):
            return 0

    async def get_cached_graph(
        self,
        user_id: UUID,
        folder_id: UUID | None,
        include_subfolders: bool,
        include_benchmarks: bool,
    ) -> dict[str, Any] | None:
        """Fetch cached graph payload for the user's active graph version, or None on miss/error."""
        client = await self._get_redis()
        if client is None:
            return None

        try:
            version = await self._get_user_version(client, user_id)
            key = self._payload_key(
                user_id=user_id,
                version=version,
                folder_id=folder_id,
                include_subfolders=include_subfolders,
                include_benchmarks=include_benchmarks,
            )
            raw_payload = await client.get(key)
            if not raw_payload:
                return None
            decoded = json.loads(raw_payload)
            return decoded if isinstance(decoded, dict) else None
        except Exception as exc:
            logger.warning(
                "redis_graph_cache_get_failed",
                user_id=str(user_id),
                folder_id=str(folder_id) if folder_id else None,
                error=str(exc),
            )
            return None

    async def set_cached_graph(
        self,
        user_id: UUID,
        folder_id: UUID | None,
        include_subfolders: bool,
        include_benchmarks: bool,
        payload: dict[str, Any],
        ttl_seconds: int = DEFAULT_GRAPH_CACHE_TTL_SECONDS,
    ) -> None:
        """Store serialized graph payload under the user's current version key with TTL."""
        client = await self._get_redis()
        if client is None:
            return

        effective_ttl = ttl_seconds if ttl_seconds > 0 else self.default_ttl_seconds
        try:
            version = await self._get_user_version(client, user_id)
            key = self._payload_key(
                user_id=user_id,
                version=version,
                folder_id=folder_id,
                include_subfolders=include_subfolders,
                include_benchmarks=include_benchmarks,
            )
            await client.set(key, json.dumps(payload), ex=effective_ttl)
        except Exception as exc:
            logger.warning(
                "redis_graph_cache_set_failed",
                user_id=str(user_id),
                folder_id=str(folder_id) if folder_id else None,
                error=str(exc),
            )

    async def invalidate_user_graph(self, user_id: UUID) -> None:
        """Atomically bump the user's graph cache version in O(1)."""
        client = await self._get_redis()
        if client is None:
            return

        try:
            await client.incr(self._version_key(user_id))
        except Exception as exc:
            logger.warning(
                "redis_graph_cache_invalidate_failed",
                user_id=str(user_id),
                error=str(exc),
            )


_graph_cache_service: GraphCacheService | None = None


def get_graph_cache_service() -> GraphCacheService:
    """Return process-wide GraphCacheService singleton."""
    global _graph_cache_service
    if _graph_cache_service is None:
        _graph_cache_service = GraphCacheService()
    return _graph_cache_service


async def invalidate_user_graph_cache(user_id: UUID) -> None:
    """Best-effort invalidation of all cached graph scopes for a user."""
    await get_graph_cache_service().invalidate_user_graph(user_id)


__all__ = [
    "DEFAULT_GRAPH_CACHE_TTL_SECONDS",
    "GraphCacheService",
    "REDIS_GRAPH_PAYLOAD_PREFIX",
    "REDIS_GRAPH_VERSION_PREFIX",
    "get_graph_cache_service",
    "invalidate_user_graph_cache",
]
