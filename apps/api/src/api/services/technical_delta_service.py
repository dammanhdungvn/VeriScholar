"""Technical Delta Engine Service (Module 5 / Cognitive GraphRAG).

Provides 3-Second Technical Delta extraction (Inherited Foundation, Breakthrough Delta,
Unsolved Bottleneck) and 1-Hop Epistemic Lineage (Ancestors & Descendants) for papers.
Fast path: retrieves cached delta from DocumentModel.parsed_metadata in <10ms.
Lazy path: uses canonical gpt-6-luna with structured output schema, caches and commits.
"""

from __future__ import annotations

import inspect
import json
from typing import Any
from uuid import UUID

import httpx
import structlog
from api.core.config import get_openai_dispatch_params, settings
from api.db.models.chunk import DocumentChunkModel
from api.db.models.document import DocumentModel
from api.db.models.graph import GraphEdgeModel, GraphNodeModel
from api.services.prompt_manager import get_prompt_manager
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

logger = structlog.get_logger("api.services.technical_delta_service")


class TechnicalDeltaPayload(BaseModel):
    """3-Point Golden Technical Delta."""

    inherited_foundation: str = Field(
        ...,
        description="Core baseline, prior paradigm, or theoretical foundation inherited",
    )
    breakthrough_delta: str = Field(
        ...,
        description="Core algorithmic, conceptual, or architectural novelty introduced",
    )
    unsolved_bottleneck: str = Field(
        ...,
        description="Critical limitation, vulnerability, or bottleneck left unsolved",
    )


class LineageNode(BaseModel):
    """1-Hop Epistemic Lineage Node."""

    id: str = Field(..., description="Document ID or Graph Node ID")
    title: str = Field(..., description="Title or display label of connected paper")
    relation: str = Field(
        ..., description="Epistemic edge type, e.g. EXTENDS, SOLVES, CHALLENGES, COMPETES"
    )


class TechnicalDeltaResponse(BaseModel):
    """Response contract for GET /api/v1/graph/documents/{document_id}/technical-delta."""

    document_id: str
    title: str | None = None
    authors: list[str] = Field(default_factory=list)
    publication_year: int | None = None
    technical_delta: TechnicalDeltaPayload
    ancestors: list[LineageNode] = Field(default_factory=list)
    descendants: list[LineageNode] = Field(default_factory=list)


TECHNICAL_DELTA_JSON_SCHEMA = {
    "name": "technical_delta_extraction",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "inherited_foundation": {
                "type": "string",
                "description": "Core baseline or prior theory this work inherits or builds upon.",
            },
            "breakthrough_delta": {
                "type": "string",
                "description": "Fundamental technical or architectural delta introduced.",
            },
            "unsolved_bottleneck": {
                "type": "string",
                "description": "Key limitation, vulnerability, or bottleneck left open.",
            },
        },
        "required": ["inherited_foundation", "breakthrough_delta", "unsolved_bottleneck"],
        "additionalProperties": False,
    },
}


def _safe_scalars(res: Any) -> list[Any]:
    """Extract list from db execute result safely guarding against mock coroutines."""
    if not hasattr(res, "scalars"):
        return []
    try:
        sc = res.scalars()
        if inspect.iscoroutine(sc):
            sc.close()
            return []
        if hasattr(sc, "all"):
            items = sc.all()
            if inspect.iscoroutine(items):
                items.close()
                return []
            if isinstance(items, (list, tuple, set)):
                return list(items)
        return []
    except Exception:
        return []


class TechnicalDeltaService:
    """Service to compute, cache, and serve 3-Point Technical Deltas and 1-Hop Lineage."""

    def __init__(self, openai_client: Any | None = None) -> None:
        self.openai_client = openai_client

    async def get_technical_delta_for_document(
        self,
        document: DocumentModel,
        db: AsyncSession | None = None,
    ) -> dict[str, Any]:
        """Retrieve 3-point technical delta and 1-hop lineage for a document.

        Fast path: Checks parsed_metadata.get('technical_delta'). Returns (<10ms).
        Lazy path: Runs fast gpt-6-luna extraction, commits, and returns result.
        """
        doc_id_str = str(getattr(document, "id", ""))
        title = (
            getattr(document, "title", None)
            or getattr(document, "filename", None)
            or "Untitled Document"
        )
        authors = getattr(document, "authors", None) or []
        publication_year = getattr(document, "publication_year", None)

        meta = getattr(document, "parsed_metadata", None)
        delta_dict: dict[str, str] | None = None

        if (
            isinstance(meta, dict)
            and "technical_delta" in meta
            and isinstance(meta["technical_delta"], dict)
        ):
            cached = meta["technical_delta"]
            if (
                cached.get("inherited_foundation")
                and cached.get("breakthrough_delta")
                and cached.get("unsolved_bottleneck")
            ):
                delta_dict = {
                    "inherited_foundation": str(cached["inherited_foundation"]),
                    "breakthrough_delta": str(cached["breakthrough_delta"]),
                    "unsolved_bottleneck": str(cached["unsolved_bottleneck"]),
                }

        # Lazy path: compute via gpt-6-luna and persist to DB
        if delta_dict is None:
            delta_dict = await self._extract_technical_delta_llm(document, db)
            await self._persist_technical_delta(document, delta_dict, db)

        # 1-Hop Epistemic Lineage
        ancestors, descendants = await self._get_lineage(document, db)

        return {
            "document_id": doc_id_str,
            "title": title,
            "authors": list(authors) if isinstance(authors, (list, tuple)) else [],
            "publication_year": publication_year,
            "technical_delta": delta_dict,
            "ancestors": ancestors,
            "descendants": descendants,
        }

    async def _persist_technical_delta(
        self,
        document: DocumentModel,
        delta_dict: dict[str, str],
        db: AsyncSession | None,
    ) -> None:
        """Persist extracted technical delta into parsed_metadata and commit."""
        current_meta = getattr(document, "parsed_metadata", None)
        if isinstance(current_meta, dict):
            updated_meta = dict(current_meta)
        else:
            updated_meta = {}

        updated_meta["technical_delta"] = delta_dict
        document.parsed_metadata = updated_meta

        try:
            flag_modified(document, "parsed_metadata")
        except Exception:
            pass

        if db is not None:
            try:
                add_res = db.add(document)
                if inspect.iscoroutine(add_res):
                    add_res.close()
            except Exception:
                pass
            try:
                await db.commit()
            except Exception as exc:
                logger.warning("technical_delta_commit_failed", error=str(exc))

    async def _extract_technical_delta_llm(
        self,
        document: DocumentModel,
        db: AsyncSession | None,
    ) -> dict[str, str]:
        """Invoke canonical gpt-6-luna to extract 3-point technical delta."""
        context_text = await self._gather_document_context(document, db)
        doc_title = (
            getattr(document, "title", None)
            or getattr(document, "filename", None)
            or "Academic Research Paper"
        )

        user_content = f"Title: {doc_title}\n\nContent:\n{context_text}"
        pub_year = getattr(document, "publication_year", None)
        prompt = get_prompt_manager().get_prompt(
            "delta/technical_delta",
            variables={
                "title": doc_title,
                "year": str(pub_year) if pub_year else "N/A",
                "abstract": context_text,
                "first_chunk": context_text[:1000],
            },
        )
        messages = [
            {"role": "system", "content": prompt.system_prompt},
            {"role": "user", "content": prompt.user_prompt or user_content},
        ]

        from api.services.ai_tracing_service import (
            PromptRef,
            extract_openai_usage,
            get_ai_tracing_service,
        )

        ai_tracing = get_ai_tracing_service()
        delta_prompt_ref = PromptRef.from_text(
            "delta/technical_delta", prompt.system_prompt, version=prompt.version
        )

        # 1. Try injected or configured AsyncOpenAI client
        if self.openai_client is not None:
            chat_mod = getattr(self.openai_client, "chat", None)
            comp_mod = getattr(chat_mod, "completions", None) if chat_mod else None
            if comp_mod is not None:
                with ai_tracing.generation(
                    name="graph.delta.compute",
                    model="gpt-6-luna",
                    prompt_ref=delta_prompt_ref,
                    input={"title": doc_title},
                    metadata={"workspace": "graph", "feature": "technical_delta"},
                ) as delta_span:
                    try:
                        dispatch_params = get_openai_dispatch_params("gpt-6-luna")
                        resp = await comp_mod.create(
                            model="gpt-6-luna",
                            messages=messages,
                            response_format={
                                "type": "json_schema",
                                "json_schema": TECHNICAL_DELTA_JSON_SCHEMA,
                            },
                            **dispatch_params,
                        )
                        delta_span.set_normalized_usage(extract_openai_usage(resp))
                        content = resp.choices[0].message.content
                        if not content:
                            raise ValueError("Empty LLM content")
                        data = json.loads(content)
                        delta_res = {
                            "inherited_foundation": str(data["inherited_foundation"]),
                            "breakthrough_delta": str(data["breakthrough_delta"]),
                            "unsolved_bottleneck": str(data["unsolved_bottleneck"]),
                        }
                        delta_span.set_output(delta_res)
                        return delta_res
                    except Exception as exc:
                        delta_span.record_exception(exc)
                        logger.warning("openai_client_extraction_failed", error=str(exc))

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
                    "model": "gpt-6-luna",
                    "messages": messages,
                    "response_format": {
                        "type": "json_schema",
                        "json_schema": TECHNICAL_DELTA_JSON_SCHEMA,
                    },
                    **get_openai_dispatch_params("gpt-6-luna"),
                }
                async with httpx.AsyncClient(timeout=15.0) as client:
                    res = await client.post(
                        f"{base_url}/chat/completions", json=payload, headers=headers
                    )
                    if res.status_code == 200:
                        data = res.json()["choices"][0]["message"]["content"]
                        if not data:
                            raise ValueError("Empty LLM content")
                        parsed = json.loads(data)
                        return {
                            "inherited_foundation": str(parsed["inherited_foundation"]),
                            "breakthrough_delta": str(parsed["breakthrough_delta"]),
                            "unsolved_bottleneck": str(parsed["unsolved_bottleneck"]),
                        }
            except Exception as exc:
                logger.warning("http_openai_extraction_failed", error=str(exc))

        # 3. Deterministic rule-based fallback
        return self._heuristic_fallback(document)

    async def _gather_document_context(
        self,
        document: DocumentModel,
        db: AsyncSession | None,
    ) -> str:
        """Gather abstract or initial paper chunks for extraction."""
        meta = getattr(document, "parsed_metadata", None)
        if isinstance(meta, dict) and meta.get("abstract"):
            return str(meta["abstract"])[:4000]

        if db is not None:
            try:
                doc_id = getattr(document, "id", None)
                if doc_id:
                    doc_uuid = UUID(str(doc_id)) if not isinstance(doc_id, UUID) else doc_id
                    stmt = (
                        select(DocumentChunkModel.content)
                        .where(DocumentChunkModel.document_id == doc_uuid)
                        .order_by(DocumentChunkModel.chunk_index)
                        .limit(3)
                    )
                    res = await db.execute(stmt)
                    chunks = _safe_scalars(res)
                    if chunks:
                        return "\n\n".join(str(c) for c in chunks)[:4000]
            except Exception as exc:
                logger.debug("gather_document_chunks_fallback", error=str(exc))

        return str(
            getattr(document, "title", None) or getattr(document, "filename", "Academic Research")
        )

    def _heuristic_fallback(self, document: DocumentModel) -> dict[str, str]:
        """Deterministic heuristic delta when LLM extraction is unavailable."""
        title = (
            getattr(document, "title", None)
            or getattr(document, "filename", None)
            or "công trình nghiên cứu"
        )
        return {
            "inherited_foundation": f"Kế thừa các công trình lý thuyết tiền đề và phương pháp luận tiêu chuẩn trước {title}.",
            "breakthrough_delta": (
                f"Đề xuất bước nhảy kiến trúc và đóng góp thực nghiệm quan trọng được kiểm chứng trong {title}."
            ),
            "unsolved_bottleneck": (
                "Giới hạn lý thuyết dưới quy mô dữ liệu cực lớn và độ phức tạp tính toán tiệm cận (asymptotic complexity) vẫn là bài toán mở."
            ),
        }

    async def _get_lineage(
        self,
        document: DocumentModel,
        db: AsyncSession | None,
    ) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
        """Query 1-hop outbound edges (Ancestors) and 1-hop inbound edges (Descendants).

        In VeriScholar's citation schema (source=citing_paper, target=cited_paper):
        - Outbound edges (this -> target): This paper cites target => target is an Ancestor.
        - Inbound edges (source -> this): Source paper cites this => source is a Descendant.
        """
        if db is None:
            return [], []

        doc_id = getattr(document, "id", None)
        if not doc_id:
            return [], []

        user_id = getattr(document, "user_id", None)
        try:
            doc_uuid = UUID(str(doc_id)) if not isinstance(doc_id, UUID) else doc_id
        except Exception:
            doc_uuid = doc_id

        try:
            user_uuid = UUID(str(user_id)) if user_id and not isinstance(user_id, UUID) else user_id
        except Exception:
            user_uuid = user_id

        try:
            # 1. Resolve all GraphNodeModel IDs representing this document (tenant-isolated)
            node_filter = or_(
                GraphNodeModel.document_id == doc_uuid,
                GraphNodeModel.id == doc_uuid,
            )
            if user_uuid:
                node_stmt = select(GraphNodeModel.id).where(
                    node_filter, GraphNodeModel.user_id == user_uuid
                )
            else:
                node_stmt = select(GraphNodeModel.id).where(node_filter)

            node_res = await db.execute(node_stmt)
            node_ids = _safe_scalars(node_res)
            this_node_ids = set(node_ids)
            this_node_ids.add(doc_uuid)

            # 2. Query 1-hop outbound edges: this -> target (Ancestors / prior works)
            outbound_filter = GraphEdgeModel.source_node_id.in_(this_node_ids)
            if user_uuid:
                outbound_stmt = select(GraphEdgeModel).where(
                    outbound_filter, GraphEdgeModel.user_id == user_uuid
                )
            else:
                outbound_stmt = select(GraphEdgeModel).where(outbound_filter)

            out_res = await db.execute(outbound_stmt)
            outbound_edges: list[GraphEdgeModel] = _safe_scalars(out_res)

            # 3. Query 1-hop inbound edges: source -> this (Descendants / derivative works)
            inbound_filter = GraphEdgeModel.target_node_id.in_(this_node_ids)
            if user_uuid:
                inbound_stmt = select(GraphEdgeModel).where(
                    inbound_filter, GraphEdgeModel.user_id == user_uuid
                )
            else:
                inbound_stmt = select(GraphEdgeModel).where(inbound_filter)

            in_res = await db.execute(inbound_stmt)
            inbound_edges: list[GraphEdgeModel] = _safe_scalars(in_res)

            # Collect IDs of adjacent nodes to resolve their titles and doc IDs
            other_node_ids = set()
            for e in outbound_edges:
                other_node_ids.add(e.target_node_id)
            for e in inbound_edges:
                other_node_ids.add(e.source_node_id)
            for tid in this_node_ids:
                other_node_ids.discard(tid)

            nodes_map: dict[Any, GraphNodeModel] = {}
            docs_map: dict[Any, DocumentModel] = {}

            if other_node_ids:
                n_filter = GraphNodeModel.id.in_(other_node_ids)
                if user_uuid:
                    n_stmt = select(GraphNodeModel).where(
                        n_filter, GraphNodeModel.user_id == user_uuid
                    )
                else:
                    n_stmt = select(GraphNodeModel).where(n_filter)

                n_res = await db.execute(n_stmt)
                fetched_nodes = _safe_scalars(n_res)
                for n in fetched_nodes:
                    nodes_map[n.id] = n

                doc_ids_to_fetch = set()
                for n in fetched_nodes:
                    if n.document_id:
                        doc_ids_to_fetch.add(n.document_id)
                for nid in other_node_ids:
                    if nid not in nodes_map:
                        doc_ids_to_fetch.add(nid)

                if doc_ids_to_fetch:
                    d_filter = DocumentModel.id.in_(doc_ids_to_fetch)
                    if user_uuid:
                        d_stmt = select(DocumentModel).where(
                            d_filter, DocumentModel.user_id == user_uuid
                        )
                    else:
                        d_stmt = select(DocumentModel).where(d_filter)

                    d_res = await db.execute(d_stmt)
                    fetched_docs = _safe_scalars(d_res)
                    for d in fetched_docs:
                        docs_map[d.id] = d

            def resolve_node_meta(nid: Any) -> tuple[str, str]:
                if nid in docs_map:
                    d = docs_map[nid]
                    return str(d.id), d.title or d.filename or "Untitled Document"
                if nid in nodes_map:
                    n = nodes_map[nid]
                    if n.document_id and n.document_id in docs_map:
                        d = docs_map[n.document_id]
                        return str(d.id), d.title or d.filename or n.display_name
                    meta_json = n.metadata_json or {}
                    title_str = meta_json.get("title") or n.display_name or n.canonical_name
                    return str(n.document_id or n.id), title_str
                return str(nid), "Unknown Related Work"

            # Outbound edges -> Ancestors (this paper cites target)
            ancestors: list[dict[str, str]] = []
            seen_ancestors: set[tuple[str, str]] = set()
            for e in outbound_edges:
                if e.target_node_id in this_node_ids:
                    continue  # Self-loop guard
                res_id, res_title = resolve_node_meta(e.target_node_id)
                key = (res_id, e.edge_type)
                if key not in seen_ancestors:
                    seen_ancestors.add(key)
                    ancestors.append(
                        {
                            "id": res_id,
                            "title": res_title,
                            "relation": e.edge_type,
                        }
                    )

            # Inbound edges -> Descendants (source paper cites this)
            descendants: list[dict[str, str]] = []
            seen_descendants: set[tuple[str, str]] = set()
            for e in inbound_edges:
                if e.source_node_id in this_node_ids:
                    continue  # Self-loop guard
                res_id, res_title = resolve_node_meta(e.source_node_id)
                key = (res_id, e.edge_type)
                if key not in seen_descendants:
                    seen_descendants.add(key)
                    descendants.append(
                        {
                            "id": res_id,
                            "title": res_title,
                            "relation": e.edge_type,
                        }
                    )

            return ancestors, descendants
        except Exception as exc:
            logger.debug("lineage_resolution_skipped", error=str(exc))
            return [], []
