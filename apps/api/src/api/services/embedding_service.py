"""OpenAI Batch Embedding Service for Scholarly Document Chunks and Queries.

Generates 1536-dimensional dense vector embeddings using OpenAI's
text-embedding-3-small model with batching and error handling.
"""

from __future__ import annotations

from typing import Any

import httpx
import structlog
from api.core.config import settings
from pydantic import SecretStr

logger = structlog.get_logger("api.services.embedding")


class EmbeddingService:
    """Service for computing dense text embeddings via OpenAI API."""

    def __init__(
        self,
        api_key: str | SecretStr | None = None,
        base_url: str | None = None,
        model: str | None = None,
        dimensions: int = 1536,
    ) -> None:
        cfg_model = getattr(settings, "OPENAI_EMBEDDING_MODEL", None)
        self.model = (
            model
            or (cfg_model if isinstance(cfg_model, str) and cfg_model.strip() else None)
            or "text-embedding-3-small"
        )
        self.dimensions = dimensions

        # Resolve API key (prefer dedicated OPENAI_EMBEDDING_API_KEY so LLM_PROVIDER=azure
        # can still reuse OpenAI embeddings when text-embedding-3-small is not deployed on Azure)
        resolved_key: str | None = None
        if api_key is not None:
            if isinstance(api_key, SecretStr):
                resolved_key = api_key.get_secret_value()
            else:
                resolved_key = str(api_key).strip()
        else:
            emb_key = getattr(settings, "OPENAI_EMBEDDING_API_KEY", None)
            if isinstance(emb_key, SecretStr):
                resolved_key = emb_key.get_secret_value()
            elif isinstance(emb_key, str) and emb_key.strip():
                resolved_key = emb_key.strip()
            elif settings.OPENAI_API_KEY is not None:
                resolved_key = settings.OPENAI_API_KEY.get_secret_value()

        if not resolved_key or not resolved_key.strip():
            raise ValueError("OpenAI API key is required for EmbeddingService")

        self.api_key = resolved_key.strip()
        emb_base = getattr(settings, "OPENAI_EMBEDDING_BASE_URL", None)
        resolved_base = (
            base_url
            or (emb_base if isinstance(emb_base, str) and emb_base.strip() else None)
            or settings.OPENAI_BASE_URL
            or "https://api.openai.com/v1"
        )
        self.base_url = resolved_base.rstrip("/")

    async def get_embedding(self, text: str) -> list[float]:
        """Compute 1536-dimensional embedding vector for a single text."""
        sanitized = text.strip() if text and text.strip() else " "
        embeddings = await self._call_openai_embedding([sanitized])
        if not embeddings:
            raise RuntimeError("OpenAI returned empty embedding response")
        return embeddings[0]

    async def get_embeddings_batch(
        self, texts: list[str], batch_size: int = 128
    ) -> list[list[float]]:
        """Compute embeddings for a list of texts in batches of size <= batch_size."""
        if not texts:
            return []

        if batch_size <= 0:
            batch_size = 128

        results: list[list[float]] = []
        for i in range(0, len(texts), batch_size):
            chunk = texts[i : i + batch_size]
            sanitized_chunk = [t.strip() if t and t.strip() else " " for t in chunk]
            batch_embeddings = await self._call_openai_embedding(sanitized_chunk)
            results.extend(batch_embeddings[: len(chunk)])

        return results

    async def _call_openai_embedding(self, texts: list[str]) -> list[list[float]]:
        """Call the OpenAI embeddings endpoint for a batch of texts."""
        if not texts:
            return []

        url = f"{self.base_url}/embeddings"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload: dict[str, Any] = {
            "model": self.model,
            "input": texts,
            "dimensions": self.dimensions,
        }

        logger.debug(
            "calling_openai_embeddings",
            model=self.model,
            count=len(texts),
            dimensions=self.dimensions,
        )

        from api.services.ai_tracing_service import extract_openai_usage, get_ai_tracing_service

        ai_tracing = get_ai_tracing_service()
        with ai_tracing.embedding(
            name="ingestion.embed",
            model=self.model,
            input={"texts_count": len(texts), "dimensions": self.dimensions},
            metadata={
                "workspace": "ingestion",
                "feature": "embedding",
                "model": self.model,
                "dimensions": self.dimensions,
            },
        ) as emb_span:
            async with httpx.AsyncClient(timeout=60.0) as client:
                try:
                    response = await client.post(url, headers=headers, json=payload)
                    response.raise_for_status()
                    data = response.json()
                except httpx.HTTPError as err:
                    emb_span.record_exception(err)
                    logger.error("openai_embedding_failed", error=str(err), url=url)
                    raise

            norm_usage = extract_openai_usage(data)
            emb_span.set_normalized_usage(norm_usage)
            items = sorted(data.get("data", []), key=lambda x: x.get("index", 0))
            emb_span.set_output({"vectors_count": len(items), "dimensions": self.dimensions})
            return [item["embedding"] for item in items]
