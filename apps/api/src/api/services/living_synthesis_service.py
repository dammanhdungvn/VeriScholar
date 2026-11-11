"""Living Synthesis Dossier Engine Service (Module 5 / Cognitive GraphRAG).

Generates high-density living synthesis dossiers across paper clusters/communities:
- Synthesis narrative in Markdown with KaTeX formulas tracing conceptual evolution.
- Comparative trade-off matrix table (core mechanism, advantage, major limitation).
- Open research frontiers and theoretical bottlenecks.
- Redis caching with 24-hour TTL keyed by dossier:{cluster_id}:{hash_of_doc_ids}.
- Persistence to PostgreSQL as WikiPageModel(page_type="synthesis").
"""

from __future__ import annotations

import hashlib
import inspect
import json
import re
import time
from typing import Any
from uuid import UUID

import httpx
import structlog
from api.core.config import get_openai_dispatch_params, settings
from api.db.models.document import DocumentModel
from api.db.models.wiki import WikiPageModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

logger = structlog.get_logger("api.services.living_synthesis_service")

DEFAULT_DOSSIER_TTL_SECONDS: int = 86_400  # 24 hours
MAX_IN_MEMORY_CACHE_ITEMS: int = 200

CLUSTER_SYNTHESIS_JSON_SCHEMA = {
    "name": "cluster_synthesis_dossier",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "synthesis_narrative_markdown": {
                "type": "string",
                "description": (
                    "Academic explainer literature review narrative in Markdown featuring: "
                    "## 1. Scientific Consensus & Active Debates, "
                    "## 2. Evolutionary Trajectory & Milestones, and "
                    "## 3. Executive Paradigm Takeaways. "
                    "Integrate KaTeX mathematical notation ($...$ or $$...$$)."
                ),
            },
            "trade_off_matrix": {
                "type": "array",
                "description": (
                    "Comparative matrix contrasting mechanisms, advantages, "
                    "and limitations across papers."
                ),
                "items": {
                    "type": "object",
                    "properties": {
                        "paper_title": {
                            "type": "string",
                            "description": "Exact title of the paper.",
                        },
                        "year": {
                            "type": ["integer", "null"],
                            "description": "Publication year of the paper.",
                        },
                        "core_mechanism": {
                            "type": "string",
                            "description": "Core algorithmic or architectural mechanism.",
                        },
                        "primary_advantage": {
                            "type": "string",
                            "description": "Primary empirical or theoretical advantage achieved.",
                        },
                        "major_limitation": {
                            "type": "string",
                            "description": "Key limitation, vulnerability, or scaling bottleneck.",
                        },
                    },
                    "required": [
                        "paper_title",
                        "year",
                        "core_mechanism",
                        "primary_advantage",
                        "major_limitation",
                    ],
                    "additionalProperties": False,
                },
            },
            "open_frontiers": {
                "type": "array",
                "description": (
                    "List of unresolved research frontiers and open theoretical challenges."
                ),
                "items": {"type": "string"},
            },
        },
        "required": [
            "synthesis_narrative_markdown",
            "trade_off_matrix",
            "open_frontiers",
        ],
        "additionalProperties": False,
    },
}


class LivingSynthesisService:
    """Service to synthesize, cache, and persist Living Synthesis Dossiers for clusters."""

    _shared_in_memory_cache: dict[str, tuple[float, dict[str, Any]]] = {}

    def __init__(
        self,
        openai_client: Any | None = None,
        redis_client: Any | None = None,
        redis_url: str | None = None,
    ) -> None:
        self.openai_client = openai_client
        self._redis_client = redis_client
        self._redis_url = redis_url or settings.REDIS_URL
        self._in_memory_cache = self._shared_in_memory_cache

    @classmethod
    def clear_shared_cache(cls) -> None:
        """Clear the process-wide shared in-memory fallback cache."""
        cls._shared_in_memory_cache.clear()

    async def generate_cluster_dossier(
        self,
        cluster_id: str,
        topic_name: str,
        docs: list[dict[str, Any] | DocumentModel] | None = None,
        db: AsyncSession | None = None,
        document_ids: list[str | UUID] | None = None,
        user_id: UUID | None = None,
        folder_id: UUID | None = None,
    ) -> dict[str, Any]:
        """Generate or retrieve cached Living Synthesis Dossier for a cluster.

        1. Checks cache first using provided document_ids or known docs before querying DB.
        2. On cache miss, resolves documents from Postgres DB and calls gpt-6.1-terra.
        3. Caches result with 24h TTL and persists to PostgreSQL as WikiPageModel.
        """
        # Fast path: compute cache key from document_ids or docs directly if available
        doc_keys: list[str] = []
        if document_ids:
            doc_keys = [str(x) for x in document_ids if x]
        elif docs:
            for d in docs:
                if isinstance(d, dict):
                    key = str(d.get("id") or d.get("document_id") or d.get("title") or "")
                    if key:
                        doc_keys.append(key)
                elif hasattr(d, "id"):
                    doc_keys.append(str(d.id))

        doc_keys = [k for k in doc_keys if k]
        sorted_keys = sorted(doc_keys)
        hash_input = ",".join(sorted_keys) if sorted_keys else "empty"
        hash_of_doc_ids = hashlib.sha256(hash_input.encode("utf-8")).hexdigest()[:16]
        cache_key = f"dossier:{cluster_id}:{hash_of_doc_ids}"

        # 1. Cache-first check BEFORE database queries or LLM calls
        cached = await self._get_cached_dossier(cache_key)
        if cached is not None:
            return cached

        # 2. Cache miss: now resolve documents from DB or normalize
        normalized_docs = await self._resolve_documents(
            docs=docs, document_ids=document_ids, db=db, user_id=user_id
        )

        # If doc_keys was empty initially, re-hash with normalized docs
        if not doc_keys and normalized_docs:
            doc_keys = [
                str(d.get("id") or d.get("document_id") or d.get("title") or "")
                for d in normalized_docs
            ]
            doc_keys = [k for k in doc_keys if k]
            sorted_keys = sorted(doc_keys)
            hash_input = ",".join(sorted_keys) if sorted_keys else "empty"
            hash_of_doc_ids = hashlib.sha256(hash_input.encode("utf-8")).hexdigest()[:16]
            cache_key = f"dossier:{cluster_id}:{hash_of_doc_ids}"
            cached = await self._get_cached_dossier(cache_key)
            if cached is not None:
                return cached

        # 3. Synthesize via canonical gpt-6.1-terra
        synthesis_result = await self._synthesize_cluster_llm(
            cluster_id=cluster_id, topic_name=topic_name, docs=normalized_docs
        )

        payload: dict[str, Any] = {
            "cluster_id": cluster_id,
            "topic_name": topic_name,
            "synthesis_narrative_markdown": synthesis_result.get(
                "synthesis_narrative_markdown", ""
            ),
            "trade_off_matrix": synthesis_result.get("trade_off_matrix", []),
            "open_frontiers": synthesis_result.get("open_frontiers", []),
        }

        # 4. Cache with 24-hour TTL
        await self._set_cached_dossier(cache_key, payload, ttl=DEFAULT_DOSSIER_TTL_SECONDS)

        # 5. Persist to PostgreSQL as WikiPageModel only if user_id is provided
        if db is not None and user_id is not None:
            await self._persist_dossier_to_db(
                db=db,
                user_id=user_id,
                cluster_id=cluster_id,
                topic_name=topic_name,
                result=payload,
                folder_id=folder_id,
            )

        return payload

    async def _resolve_documents(
        self,
        docs: list[dict[str, Any] | DocumentModel] | None,
        document_ids: list[str | UUID] | None,
        db: AsyncSession | None,
        user_id: UUID | None,
    ) -> list[dict[str, Any]]:
        """Normalize document inputs into consistent dictionary representation."""
        normalized: list[dict[str, Any]] = []

        if docs:
            for item in docs:
                if isinstance(item, dict):
                    normalized.append(item)
                elif hasattr(item, "id"):  # DocumentModel
                    normalized.append(
                        {
                            "id": str(item.id),
                            "title": getattr(item, "title", None)
                            or getattr(item, "filename", "Untitled Paper"),
                            "year": getattr(item, "publication_year", None),
                            "publication_year": getattr(item, "publication_year", None),
                            "authors": getattr(item, "authors", None) or [],
                            "abstract": (getattr(item, "parsed_metadata", None) or {}).get(
                                "abstract"
                            )
                            or "",
                            "technical_delta": (getattr(item, "parsed_metadata", None) or {}).get(
                                "technical_delta"
                            ),
                        }
                    )

        if not normalized and document_ids and db is not None:
            parsed_uuids: list[UUID] = []
            for did in document_ids:
                try:
                    parsed_uuids.append(UUID(str(did)) if not isinstance(did, UUID) else did)
                except (ValueError, TypeError):
                    continue

            if parsed_uuids:
                stmt = select(DocumentModel).where(DocumentModel.id.in_(parsed_uuids))
                if user_id is not None:
                    stmt = stmt.where(DocumentModel.user_id == user_id)
                try:
                    res = await db.execute(stmt)
                    items = []
                    if hasattr(res, "scalars"):
                        sc = res.scalars()
                        if not inspect.iscoroutine(sc) and hasattr(sc, "all"):
                            raw_all = sc.all()
                            if not inspect.iscoroutine(raw_all):
                                items = list(raw_all)

                    for doc in items:
                        meta = getattr(doc, "parsed_metadata", None) or {}
                        normalized.append(
                            {
                                "id": str(doc.id),
                                "title": doc.title or doc.filename or "Untitled Document",
                                "year": doc.publication_year,
                                "publication_year": doc.publication_year,
                                "authors": doc.authors or [],
                                "abstract": meta.get("abstract") or "",
                                "technical_delta": meta.get("technical_delta"),
                            }
                        )
                except Exception as exc:
                    logger.warning("resolve_documents_failed", error=str(exc))

        return normalized

    async def _get_cached_dossier(self, cache_key: str) -> dict[str, Any] | None:
        """Retrieve dossier from Redis or in-memory fallback."""
        if self._redis_client is not None:
            try:
                raw = await self._redis_client.get(cache_key)
                if inspect.iscoroutine(raw):
                    raw = await raw
                if raw is not None:
                    if isinstance(raw, bytes):
                        raw = raw.decode("utf-8")
                    return json.loads(raw)
            except Exception as exc:
                logger.debug("redis_cache_get_failed", key=cache_key, error=str(exc))
        elif (
            self._redis_url
            and self._redis_url.startswith("redis://")
            and settings.ENVIRONMENT != "test"
        ):
            try:
                import redis.asyncio as aioredis

                client = aioredis.from_url(
                    self._redis_url,
                    decode_responses=True,
                    socket_connect_timeout=0.5,
                )
                raw = await client.get(cache_key)
                await client.aclose()
                if raw is not None:
                    if isinstance(raw, bytes):
                        raw = raw.decode("utf-8")
                    return json.loads(raw)
            except Exception as exc:
                logger.debug("redis_connect_get_failed", key=cache_key, error=str(exc))

        # Check in-memory fallback
        if cache_key in self._in_memory_cache:
            expires_at, data = self._in_memory_cache[cache_key]
            if time.time() < expires_at:
                return dict(data)
            del self._in_memory_cache[cache_key]

        return None

    async def _set_cached_dossier(
        self, cache_key: str, data: dict[str, Any], ttl: int = DEFAULT_DOSSIER_TTL_SECONDS
    ) -> None:
        """Store dossier into Redis with 24-hour TTL and in-memory cache."""
        self._in_memory_cache[cache_key] = (time.time() + ttl, dict(data))
        while len(self._in_memory_cache) > MAX_IN_MEMORY_CACHE_ITEMS:
            oldest_key = next(iter(self._in_memory_cache))
            del self._in_memory_cache[oldest_key]

        if self._redis_client is not None:
            try:
                json_str = json.dumps(data)
                res = self._redis_client.set(cache_key, json_str, ex=ttl)
                if inspect.iscoroutine(res):
                    await res
            except Exception as exc:
                logger.debug("redis_cache_set_failed", key=cache_key, error=str(exc))
        elif (
            self._redis_url
            and self._redis_url.startswith("redis://")
            and settings.ENVIRONMENT != "test"
        ):
            try:
                import redis.asyncio as aioredis

                client = aioredis.from_url(
                    self._redis_url,
                    decode_responses=True,
                    socket_connect_timeout=0.5,
                )
                json_str = json.dumps(data)
                await client.set(cache_key, json_str, ex=ttl)
                await client.aclose()
            except Exception as exc:
                logger.debug("redis_connect_set_failed", key=cache_key, error=str(exc))

    async def _synthesize_cluster_llm(
        self,
        cluster_id: str,
        topic_name: str,
        docs: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Invoke canonical gpt-6.1-terra to synthesize cluster dossier."""
        doc_summaries = []
        for d in docs:
            title = d.get("title") or "Untitled Document"
            year = d.get("publication_year") or d.get("year")
            year_str = f" ({year})" if year else ""
            abstract = d.get("abstract") or "No abstract available."
            delta = d.get("technical_delta")
            delta_str = ""
            if isinstance(delta, dict):
                delta_str = (
                    f" [Foundation: {delta.get('inherited_foundation')}; "
                    f"Delta: {delta.get('breakthrough_delta')}; "
                    f"Bottleneck: {delta.get('unsolved_bottleneck')}]"
                )
            doc_summaries.append(f"- **{title}**{year_str}: {abstract[:600]}{delta_str}")

        docs_text = "\n".join(doc_summaries) if doc_summaries else "No document details provided."

        system_prompt = (
            "You are an expert scientific researcher and literature synthesis specialist "
            "writing in the Academic Explainer style (intuitive, rigorous, grounded in empirical "
            "metrics).\n"
            "Given a cluster of academic papers within a research community, produce a living "
            "synthesis dossier:\n\n"
            "1. synthesis_narrative_markdown: A comprehensive, high-density scientific literature "
            "review in Markdown.\n"
            "You MUST structure the narrative using the following exact markdown sections:\n"
            "- ## 1. Scientific Consensus & Active Debates: Contrast unanimous "
            "architectural/theoretical findings (points of 100% consensus) against active debates "
            "and conflicting approaches.\n"
            "- ## 2. Evolutionary Trajectory & Milestones: Detail the chronological conceptual "
            "lineage from foundational genesis works to optimizations and modern variants.\n"
            "- ## 3. Executive Paradigm Takeaways: Highlight practical implications, architectural "
            "design rules, and lessons for modern AI systems.\n"
            "Rigorous Grounding & KaTeX Rules:\n"
            "- Strictly ground all claims in the provided paper abstracts, key findings, and "
            "technical deltas. Do NOT hallucinate benchmark numbers or mechanisms.\n"
            "- Integrate KaTeX mathematical notation ($...$ for inline or $$...$$ for block "
            "formulas) wherever relevant.\n\n"
            "2. trade_off_matrix: An array of structured comparative trade-off objects for key "
            "papers.\n"
            "3. open_frontiers: A list of 3-5 open research frontiers, theoretical bottlenecks, "
            "and actionable thesis opportunities.\n"
            "Output strictly according to the specified JSON schema."
        )

        user_content = (
            f"Topic: {topic_name}\n"
            f"Cluster ID: {cluster_id}\n\n"
            f"Analyzed Papers ({len(docs)} papers):\n{docs_text}"
        )

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ]

        # 1. Try injected or configured AsyncOpenAI client
        if self.openai_client is not None:
            chat_mod = getattr(self.openai_client, "chat", None)
            comp_mod = getattr(chat_mod, "completions", None) if chat_mod else None
            if comp_mod is not None:
                try:
                    dispatch_params = get_openai_dispatch_params("gpt-6.1-terra")
                    resp = await comp_mod.create(
                        model="gpt-6.1-terra",
                        messages=messages,
                        response_format={
                            "type": "json_schema",
                            "json_schema": CLUSTER_SYNTHESIS_JSON_SCHEMA,
                        },
                        **dispatch_params,
                    )
                    content = resp.choices[0].message.content
                    if not content:
                        raise ValueError("Empty LLM content")
                    data = json.loads(content)
                    return {
                        "synthesis_narrative_markdown": str(data["synthesis_narrative_markdown"]),
                        "trade_off_matrix": list(data.get("trade_off_matrix", [])),
                        "open_frontiers": list(data.get("open_frontiers", [])),
                    }
                except Exception as exc:
                    logger.warning("openai_client_synthesis_failed", error=str(exc))

        # 2. Direct HTTP fallback if OPENAI_API_KEY is present
        api_key = (
            settings.OPENAI_API_KEY.get_secret_value()
            if hasattr(settings.OPENAI_API_KEY, "get_secret_value")
            else str(settings.OPENAI_API_KEY or "")
        )
        if api_key:
            try:
                base_url = (settings.OPENAI_BASE_URL or "https://api.openai.com/v1").rstrip("/")
                headers = {
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                }
                payload = {
                    "model": "gpt-6.1-terra",
                    "messages": messages,
                    "response_format": {
                        "type": "json_schema",
                        "json_schema": CLUSTER_SYNTHESIS_JSON_SCHEMA,
                    },
                    **get_openai_dispatch_params("gpt-6.1-terra"),
                }
                async with httpx.AsyncClient(timeout=30.0) as client:
                    res = await client.post(
                        f"{base_url}/chat/completions", json=payload, headers=headers
                    )
                    if res.status_code == 200:
                        content = res.json()["choices"][0]["message"]["content"]
                        if not content:
                            raise ValueError("Empty HTTP LLM content")
                        data = json.loads(content)
                        return {
                            "synthesis_narrative_markdown": str(
                                data["synthesis_narrative_markdown"]
                            ),
                            "trade_off_matrix": list(data.get("trade_off_matrix", [])),
                            "open_frontiers": list(data.get("open_frontiers", [])),
                        }
            except Exception as exc:
                logger.warning("http_openai_synthesis_failed", error=str(exc))

        # 3. Deterministic fallback
        return self._fallback_synthesis(cluster_id, topic_name, docs)

    def _fallback_synthesis(
        self,
        cluster_id: str,
        topic_name: str,
        docs: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Deterministic fallback synthesis when LLM is offline or unconfigured."""
        narrative = (
            f"# Evolution of {topic_name}\n\n"
            f"## 1. Scientific Consensus & Active Debates\n"
            f"This dossier synthesizes foundational advances and trade-offs across {len(docs)} "
            f"papers in cluster `{cluster_id}`. Literature demonstrates strong consensus around "
            f"core algorithmic principles, while active debates center on scalability vs "
            f"representation capacity.\n\n"
            f"## 2. Evolutionary Trajectory & Milestones\n"
            f"Recent literature has evolved from dense matrix representations toward specialized "
            f"attention mechanisms, balancing computational complexity $\\mathcal{{O}}(N^2)$ "
            f"against exact recall.\n\n"
            f"## 3. Executive Paradigm Takeaways\n"
            f"Architectural efficiency remains the governing constraint for next-generation "
            f"foundation models."
        )
        matrix = []
        for d in docs:
            title = d.get("title") or "Scholarly Document"
            year_raw = d.get("publication_year") or d.get("year")
            parsed_year: int | None = None
            if year_raw is not None:
                try:
                    parsed_year = int(year_raw)
                except (ValueError, TypeError):
                    match = re.search(r"\d{4}", str(year_raw))
                    parsed_year = int(match.group(0)) if match else None

            matrix.append(
                {
                    "paper_title": title,
                    "year": parsed_year,
                    "core_mechanism": "Scaled Attention & Feature Transformation",
                    "primary_advantage": "Full contextual representations across sequences",
                    "major_limitation": "Quadratic memory ceiling during extended sequence lengths",
                }
            )
        open_frontiers = [
            f"Sub-quadratic associative recall without precision degradation in {topic_name}",
            "Exact long-context retrieval across multi-million token sequences",
        ]
        return {
            "synthesis_narrative_markdown": narrative,
            "trade_off_matrix": matrix,
            "open_frontiers": open_frontiers,
        }

    async def _persist_dossier_to_db(
        self,
        db: AsyncSession,
        user_id: UUID | None,
        cluster_id: str,
        topic_name: str,
        result: dict[str, Any],
        folder_id: UUID | None = None,
    ) -> WikiPageModel | None:
        """Persist or update Living Synthesis Dossier as WikiPageModel(page_type='synthesis')."""
        if user_id is None:
            return None

        clean_cid = cluster_id.lower().strip().replace(" ", "-")
        slug = f"synthesis-{clean_cid}"
        title = (
            f"Synthesis: {topic_name}" if not topic_name.startswith("Synthesis:") else topic_name
        )

        matrix = result.get("trade_off_matrix", [])
        frontiers = result.get("open_frontiers", [])
        wikilinks = [
            item.get("paper_title")
            for item in matrix
            if isinstance(item, dict) and item.get("paper_title")
        ]

        metadata: dict[str, Any] = {
            "cluster_id": cluster_id,
            "topic_name": topic_name,
            "trade_off_matrix": matrix,
            "open_frontiers": frontiers,
        }

        try:
            stmt = select(WikiPageModel).where(
                WikiPageModel.user_id == user_id,
                WikiPageModel.slug == slug,
            )
            res = await db.execute(stmt)
            existing_page = None
            if hasattr(res, "scalar_one_or_none"):
                val = res.scalar_one_or_none()
                if inspect.iscoroutine(val):
                    val.close()
                else:
                    existing_page = val

            if existing_page is not None:
                existing_page.title = title
                existing_page.markdown_content = result.get("synthesis_narrative_markdown", "")
                existing_page.yaml_metadata = metadata
                existing_page.wikilinks = wikilinks
                if folder_id is not None:
                    existing_page.folder_id = folder_id
                target_page = existing_page
            else:
                target_page = WikiPageModel(
                    user_id=user_id,
                    folder_id=folder_id,
                    slug=slug,
                    title=title,
                    page_type="synthesis",
                    markdown_content=result.get("synthesis_narrative_markdown", ""),
                    yaml_metadata=metadata,
                    wikilinks=wikilinks,
                )
                add_res = db.add(target_page)
                if inspect.iscoroutine(add_res):
                    add_res.close()

            await db.commit()
            return target_page
        except Exception as exc:
            logger.warning("persist_synthesis_wiki_page_failed", error=str(exc))
            return None
