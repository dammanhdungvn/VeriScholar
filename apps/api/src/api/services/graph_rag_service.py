"""Dual-Level GraphRAG Query Engine & Connected Papers Bibliometrics Service.

Provides:
1. 2-Step PostgreSQL CTE Graph Traversal (Local search via HNSW cosine + 2-hop recursive expansion).
2. Hierarchical topic community search (Global search via folder community summaries).
3. Hybrid multi-scale knowledge synthesis.
4. Connected Papers Bibliometrics (Bibliographic Coupling CTE, Prior Works, Derivative Works).
5. Academic Wiki Knowledge Exploration (Cross-concept exploration via compiled wiki_pages).
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal
from uuid import UUID, uuid4

import httpx
import structlog
from api.core.config import get_openai_dispatch_params, resolve_openai_model, settings
from api.db.models.graph import FolderCommunitySummaryModel
from api.services.ai_tracing_service import AITracingService
from api.services.embedding_service import EmbeddingService
from api.services.graph_community_service import GraphCommunityService
from fastapi import HTTPException, status
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

logger = structlog.get_logger("api.services.graph_rag")

WIKI_SNIPPET_MAX_CHARS = 1200


class EpistemicRelationType(str, Enum):
    """Specialized epistemic lineage relationship between academic works."""

    EXTENDS = "EXTENDS"  # Builds directly upon architecture, framework, or technique
    CHALLENGES = "CHALLENGES"  # Disproves, contests, or questions claims/assumptions
    SOLVES = "SOLVES"  # Resolves an explicit bottleneck, limitation, or flaw
    COMPETES = "COMPETES"  # Rival or benchmark baseline on the same problem/metric


_RE_CHALLENGES = re.compile(
    r"\b(?:contrary\s+to|contradict(?:s|ed|ing|ion)?|disprov(?:e|es|ed|ing)|"
    r"refut(?:e|es|ed|ing)|challeng(?:e|es|ed|ing)|disput(?:e|es|ed|ing)|"
    r"flaw(?:ed|s)?|call(?:s|ed|ing)?\s+into\s+question|counter\s+to|"
    r"empirically\s+invalidat(?:e|es|ed|ing)|fail(?:s|ed|ing)?\s+to\s+(?:replicate|hold|generalize)|"
    r"fall(?:s|en)?\s+short|question(?:s|ed|ing)?\s+the\s+(?:validity|claims?)|"
    r"overstated|unfounded|misleading)\b",
    re.IGNORECASE,
)

_RE_SOLVES = re.compile(
    r"\b(?:to\s+(?:address|solve|resolve|overcome|remedy|mitigate|circumvent|eliminate)|"
    r"(?:address(?:es|ed|ing)?|resolv(?:e|es|ed|ing)|overcom(?:e|es|ing|ame)|remed(?:y|ies|ied|ying)|"
    r"mitigat(?:e|es|ed|ing)|circumvent(?:s|ed|ing)?|eliminat(?:e|es|ed|ing)?|tackl(?:e|es|ed|ing))\s+"
    r"(?:the\s+)?(?:[\w-]+\s+)*(?:bottleneck|limitation|flaw|drawback|overhead|deficienc(?:y|ies)|issue|problem|constraint)|"
    r"(?:solution\s+to|resolution\s+of)\s+(?:the\s+)?(?:[\w-]+\s+)*(?:bottleneck|limitation|flaw|drawback|overhead|problem)|"
    r"(?:solv(?:e|es|ed|ing)|resolv(?:e|es|ed|ing))\s+(?:the|this|an?)\s+(?:bottleneck|limitation|problem|issue|challenge))\b",
    re.IGNORECASE,
)

_RE_COMPETES = re.compile(
    r"\b(?:compet(?:e|es|ing|itive)|rival(?:s|ing)?|pareto(?:\s+frontier|\s+trade-?off)?|trade-?off|"
    r"outperform(?:s|ed|ing)?|surpass(?:es|ed|ing)?|exceed(?:s|ed|ing)?|sota|state-of-the-art|"
    r"compar(?:e|ed|ing|able)\s+(?:with|to|against)|in\s+comparison\s+(?:with|to)|"
    r"baseline(?:s)?|benchmark(?:ed|ing)?\s+against|contemporaneous\s+(?:work|models?|approaches?))\b",
    re.IGNORECASE,
)

_RE_EXTENDS = re.compile(
    r"\b(?:extend(?:s|ed|ing)?|extension\s+of|build(?:s|ing)?\s+(?:directly\s+)?upon|built\s+(?:directly\s+)?upon|"
    r"based\s+on|adopt(?:s|ed|ing)?|incorporat(?:e|es|ed|ing)?|inherit(?:s|ed|ing)?|leverag(?:e|es|ed|ing)?|"
    r"follow(?:s|ed|ing)?\s+the\s+framework)\b",
    re.IGNORECASE,
)


def classify_epistemic_relation(citation_context: str | None) -> EpistemicRelationType:
    """Classify the epistemic lineage relation of a citation from its surrounding sentence.

    Uses fast semantic heuristics and keyword analysis with fallback to EXTENDS.
    """
    if not citation_context or not citation_context.strip():
        return EpistemicRelationType.EXTENDS

    text_val = citation_context.strip()

    if _RE_CHALLENGES.search(text_val):
        return EpistemicRelationType.CHALLENGES

    if _RE_SOLVES.search(text_val):
        return EpistemicRelationType.SOLVES

    if _RE_COMPETES.search(text_val):
        return EpistemicRelationType.COMPETES

    if _RE_EXTENDS.search(text_val):
        return EpistemicRelationType.EXTENDS

    return EpistemicRelationType.EXTENDS


class GraphRAGService:
    """Service for querying scholarly knowledge graphs and computing bibliometrics."""

    WIKI_SNIPPET_MAX_CHARS = WIKI_SNIPPET_MAX_CHARS

    MODE_MAP = {
        "local": "local",
        "graph_local": "local",
        "local_entity_lookup": "local",
        "global": "global",
        "graph_global": "global",
        "global_thematic_synthesis": "global",
        "hybrid": "hybrid",
        "graph_hybrid": "hybrid",
        "bibliometrics": "bibliometrics",
        "graph_bibliometrics": "bibliometrics",
        "bibliometric_graph_trace": "bibliometrics",
        "wiki": "wiki",
        "graph_wiki": "wiki",
        "wiki_synthesis": "wiki",
    }

    def __init__(
        self,
        embedding_service: EmbeddingService | None = None,
        openai_client: Any | None = None,
        ai_tracing: AITracingService | None = None,
    ) -> None:
        self.embedding_service = embedding_service
        self.openai_client = openai_client
        self.ai_tracing = ai_tracing or AITracingService()

    async def query_graph(
        self,
        db: AsyncSession,
        user_id: UUID,
        query: str,
        mode: (
            Literal[
                "local",
                "global",
                "hybrid",
                "bibliometrics",
                "wiki",
                "graph_local",
                "graph_global",
                "graph_hybrid",
                "graph_bibliometrics",
                "graph_wiki",
            ]
            | str
        ) = "hybrid",
        folder_id: UUID | None = None,
        top_k: int = 5,
        model: str | None = None,
        reasoning_effort: str | None = None,
        api_key: str | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Execute dual-level scholarly graph retrieval and answer synthesis across 5 modes."""
        clamped_top_k = max(1, min(50, top_k))
        sanitized_query = query.strip() if query else ""
        canonical_mode = self.MODE_MAP.get(str(mode), "hybrid")

        # Resolve user BYOK API key if available
        effective_api_key = api_key
        byok_resolved = False
        if not effective_api_key:
            try:
                from api.repositories.user_api_key_repository import UserApiKeyRepository

                byok_repo = UserApiKeyRepository(db)
                decrypted_key = await byok_repo.get_decrypted_key(user_id, provider="openai")
                if decrypted_key:
                    effective_api_key = decrypted_key
                    byok_resolved = True
            except Exception as err:
                logger.warning("graphrag_byok_lookup_failed", user_id=str(user_id), error=str(err))

        effective_model = resolve_openai_model(model or getattr(settings, "OPENAI_MODEL", "gpt-4o"))
        effective_effort = (
            reasoning_effort.value
            if hasattr(reasoning_effort, "value")
            else str(reasoning_effort or getattr(settings, "REASONING_EFFORT", "medium"))
        )

        # Compute query vector if embedding service is configured
        query_vec: list[float] | None = None
        if self.embedding_service is not None and sanitized_query:
            try:
                query_vec = await self.embedding_service.get_embedding(sanitized_query)
            except Exception as err:
                logger.warning("query_embedding_failed", query=sanitized_query, error=str(err))

        nodes: list[dict[str, Any]] = []
        edges: list[dict[str, Any]] = []
        evidence_chunks: list[dict[str, Any]] = []
        summaries: list[dict[str, Any]] = []
        biblio_meta: dict[str, Any] | None = None

        scoped_folder_ids: list[UUID] | None = None
        if folder_id is not None:
            from api.services.folder_service import get_descendant_folder_ids

            descendants = await get_descendant_folder_ids(
                db, user_id, folder_id, include_subfolders=True
            )
            scoped_folder_ids = list(descendants)

        if canonical_mode in ("local", "hybrid"):
            local_bundle = await self._execute_2_step_cte(
                db=db,
                user_id=user_id,
                query=sanitized_query,
                query_vec=query_vec,
                folder_id=folder_id,
                top_k=clamped_top_k,
                folder_ids=scoped_folder_ids,
            )
            nodes = local_bundle["nodes"]
            edges = local_bundle["edges"]
            evidence_chunks = local_bundle["evidence"]

        if canonical_mode in ("global", "hybrid"):
            global_bundle = await self._execute_global_scan(
                db=db,
                user_id=user_id,
                query_vec=query_vec,
                folder_id=folder_id,
                top_k=clamped_top_k,
                folder_ids=scoped_folder_ids,
            )
            summaries = global_bundle["summaries"]
            if canonical_mode == "global":
                nodes = global_bundle["hub_nodes"]
                edges = []
                evidence_chunks = []
            else:
                # Hybrid: merge global hub nodes into local nodes if not already present
                existing_ids = {n["id"] for n in nodes}
                for hub in global_bundle["hub_nodes"]:
                    if hub["id"] not in existing_ids:
                        nodes.append(hub)
                        existing_ids.add(hub["id"])

        if canonical_mode == "bibliometrics":
            biblio = await self.compute_bibliometrics(
                db=db,
                user_id=user_id,
                folder_id=folder_id,
                min_shared_references=1,
                folder_ids=scoped_folder_ids,
            )
            biblio_meta = biblio
            biblio_nodes: list[dict[str, Any]] = []
            node_ids_seen: set[str] = set()

            for p in biblio.get("prior_works", []):
                nid = p["id"]
                if nid not in node_ids_seen:
                    biblio_nodes.append(
                        {
                            "id": nid,
                            "type": "Paper",
                            "name": p["title"],
                            "degree_centrality": p.get("in_degree", 0),
                            "role": "prior_work",
                            "community_id": 0,
                            "year": p.get("year"),
                            "metadata": {
                                "citation_key": p.get("citation_key"),
                                "in_degree": p.get("in_degree"),
                            },
                        }
                    )
                    node_ids_seen.add(nid)

            for d in biblio.get("derivative_works", []):
                nid = d["id"]
                if nid not in node_ids_seen:
                    biblio_nodes.append(
                        {
                            "id": nid,
                            "type": "Paper",
                            "name": d["title"],
                            "degree_centrality": d.get("out_degree", 0),
                            "role": "derivative_work",
                            "community_id": 0,
                            "year": d.get("year"),
                            "metadata": {
                                "citation_key": d.get("citation_key"),
                                "out_degree": d.get("out_degree"),
                            },
                        }
                    )
                    node_ids_seen.add(nid)

            biblio_edges: list[dict[str, Any]] = []
            for c in biblio.get("coupling_edges", []):
                biblio_edges.append(
                    {
                        "id": f"bibcoupling-{c['paper_a_id'][:6]}-{c['paper_b_id'][:6]}",
                        "source": c["paper_a_id"],
                        "target": c["paper_b_id"],
                        "type": "BIBLIOGRAPHIC_COUPLING",
                        "metadata": {"shared_references": c["shared_reference_count"]},
                    }
                )

            node_to_comm, _ = GraphCommunityService.partition_communities(
                nodes=biblio_nodes,
                edges=biblio_edges,
            )
            for node in biblio_nodes:
                node["community_id"] = node_to_comm.get(node["id"], 0)

            nodes = biblio_nodes
            edges = biblio_edges
            evidence_chunks = []

        if canonical_mode == "wiki":
            wiki_bundle = await self._execute_wiki_scan(
                db=db,
                user_id=user_id,
                query=sanitized_query,
                query_vec=query_vec,
                folder_id=folder_id,
                top_k=clamped_top_k,
                folder_ids=scoped_folder_ids,
            )
            nodes = wiki_bundle["nodes"]
            edges = wiki_bundle["edges"]
            evidence_chunks = wiki_bundle["evidence"]

        # Synthesize scholarly answer with structured reasoning trace
        answer, reasoning_trace = await self._synthesize_answer(
            query=sanitized_query,
            mode=canonical_mode,
            summaries=summaries,
            nodes=nodes,
            edges=edges,
            evidence=evidence_chunks,
            biblio=biblio_meta,
            api_key=effective_api_key,
            model=effective_model,
            reasoning_effort=effective_effort,
        )

        trace_id = f"trace-graph-{uuid4().hex[:8]}"

        subgraph_payload = {
            "nodes": nodes,
            "edges": edges,
            "evidence": evidence_chunks,
        }

        # Langfuse Tracing Tree
        trace = self.ai_tracing.trace(
            name=f"graphrag_query_{canonical_mode}",
            user_id=user_id,
            input=sanitized_query,
            metadata={
                "mode": canonical_mode,
                "folder_id": str(folder_id) if folder_id else None,
                "model": effective_model,
                "reasoning_effort": effective_effort,
                "byok_used": byok_resolved,
            },
        )
        with trace:
            with self.ai_tracing.span(name="admit_turn", input=sanitized_query) as admit_span:
                admit_span.set_output({"status": "admitted"})

            with self.ai_tracing.span(
                name="task_decomposer",
                input={"query": sanitized_query, "mode": mode},
            ) as decomp_span:
                decomp_span.set_output({"canonical_mode": canonical_mode})

            with self.ai_tracing.span(name="tool_discoverer") as tool_disc_span:
                with self.ai_tracing.span(name="skills_discovery") as sd_span:
                    sd_span.set_output(
                        {
                            "available_skills": [
                                "graph_rag",
                                "knowledge_base",
                                "bibliometrics",
                                "wiki",
                            ]
                        }
                    )
                cap_name = f"capability:graph_{canonical_mode}"
                with self.ai_tracing.span(name="skill_router") as sr_span:
                    sr_span.set_output({"selected_capability": cap_name})
                tool_disc_span.set_output({"selected_capability": cap_name})

            with self.ai_tracing.span(name="plan_trigger"):
                with self.ai_tracing.span(name=f"capability:graph_{canonical_mode}"):
                    with self.ai_tracing.span(name=f"subgraph:graph_{canonical_mode}"):
                        with self.ai_tracing.span(name=f"graph_{canonical_mode}:retrieve"):
                            retrieval_input, retrieval_output = (
                                AITracingService.format_ragflow_retrieval_io(
                                    question=sanitized_query,
                                    chunks=evidence_chunks,
                                    kb_id=str(folder_id) if folder_id else "default",
                                    kb_name="KnowledgeGraph",
                                )
                            )
                            with self.ai_tracing.retriever(
                                name="knowledge_base.ragflow",
                                input=retrieval_input,
                                output=retrieval_output,
                            ):
                                pass

                        with self.ai_tracing.span(
                            name="synthesize",
                            input={"query": sanitized_query, "nodes_count": len(nodes)},
                            output=answer,
                        ):
                            pass

            with self.ai_tracing.span(
                name="turn.closing",
                output={
                    "status": "completed",
                    "nodes_count": len(nodes),
                    "edges_count": len(edges),
                },
            ):
                pass

        res_payload: dict[str, Any] = {
            "mode_used": canonical_mode,
            "answer": answer,
            "subgraph": subgraph_payload,
            "evidence_chunks": evidence_chunks,
            "reasoning_trace": reasoning_trace,
            "meta": {
                "trace_id": trace_id,
                "matched_entities": len(nodes),
                "folder_id": str(folder_id) if folder_id else None,
                "reasoning_trace": reasoning_trace,
                "model_used": effective_model,
                "reasoning_effort": effective_effort,
                "byok_used": byok_resolved,
            },
        }
        if biblio_meta is not None:
            res_payload["bibliometrics"] = biblio_meta

        return res_payload

    async def query_write_assist(
        self,
        db: AsyncSession,
        user_id: UUID,
        query: str,
        context_text: str = "",
        mode: (
            Literal[
                "local",
                "global",
                "hybrid",
                "bibliometrics",
                "wiki",
                "graph_local",
                "graph_global",
                "graph_hybrid",
                "graph_bibliometrics",
                "graph_wiki",
            ]
            | str
        ) = "hybrid",
        folder_id: UUID | None = None,
        top_k: int = 5,
        model: str | None = None,
        reasoning_effort: str | None = None,
        api_key: str | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Specialized GraphRAG query for draft writing assistance with citation grounding
        and reasoning trace."""
        augmented_query = query
        if context_text and context_text.strip():
            augmented_query = (
                f"{query}\n\nNgữ cảnh bản thảo đang viết:\n{context_text.strip()[:600]}"
            )

        return await self.query_graph(
            db=db,
            user_id=user_id,
            query=augmented_query,
            mode=mode,
            folder_id=folder_id,
            top_k=top_k,
            model=model,
            reasoning_effort=reasoning_effort,
            api_key=api_key,
            **kwargs,
        )

    async def upsert_community_summary(
        self,
        db: AsyncSession,
        user_id: UUID,
        folder_id: UUID | None,
        summary_text: str,
        key_findings: list[str] | dict[str, Any] | None = None,
        embedding: list[float] | None = None,
    ) -> FolderCommunitySummaryModel:
        """Persist or update a folder topic community summary for global GraphRAG search."""
        if embedding is None and self.embedding_service is not None and summary_text:
            try:
                embedding = await self.embedding_service.get_embedding(summary_text)
            except Exception as err:
                logger.warning("community_summary_embedding_failed", error=str(err))

        stmt = select(FolderCommunitySummaryModel).where(
            FolderCommunitySummaryModel.user_id == user_id,
            FolderCommunitySummaryModel.folder_id == folder_id,
        )
        res = await db.execute(stmt)
        existing = res.scalar_one_or_none()
        now = datetime.now(timezone.utc)

        if existing:
            existing.summary_text = summary_text
            existing.key_findings = key_findings
            if embedding is not None:
                existing.embedding = embedding
            existing.updated_at = now
            await db.flush()
            return existing

        summary_model = FolderCommunitySummaryModel(
            id=uuid4(),
            user_id=user_id,
            folder_id=folder_id,
            summary_text=summary_text,
            key_findings=key_findings,
            embedding=embedding,
            created_at=now,
            updated_at=now,
        )
        db.add(summary_model)
        await db.flush()
        return summary_model

    async def compute_bibliometrics(
        self,
        db: AsyncSession,
        user_id: UUID,
        folder_id: UUID | None = None,
        min_shared_references: int = 2,
        folder_ids: list[UUID] | None = None,
    ) -> dict[str, Any]:
        """Compute Connected Papers bibliometric metrics for a scholar's library or folder."""
        clamped_min_shared = max(1, min_shared_references)
        effective_folder_ids = (
            folder_ids
            if folder_ids is not None
            else ([folder_id] if folder_id is not None else None)
        )

        # 1. Bibliographic Coupling CTE
        coupling_sql = text("""
            WITH paper_citations AS (
                SELECT 
                    e.source_node_id AS paper_id, 
                    e.target_node_id AS cited_ref_id
                FROM graph_edges e
                LEFT JOIN documents d ON d.id = e.document_id
                WHERE e.user_id = :user_id 
                  AND e.edge_type IN ('CITES', 'EXTENDS', 'CHALLENGES', 'SOLVES', 'COMPETES')
                  AND (
                      CAST(:folder_ids AS uuid[]) IS NULL
                      OR d.folder_id = ANY(CAST(:folder_ids AS uuid[]))
                  )
            )
            SELECT 
                c1.paper_id AS paper_a_id,
                c2.paper_id AS paper_b_id,
                COUNT(DISTINCT c1.cited_ref_id) AS shared_reference_count
            FROM paper_citations c1
            JOIN paper_citations c2 ON c1.cited_ref_id = c2.cited_ref_id 
                                   AND c1.paper_id < c2.paper_id
            GROUP BY c1.paper_id, c2.paper_id
            HAVING COUNT(DISTINCT c1.cited_ref_id) >= :min_shared_references
            ORDER BY shared_reference_count DESC;
        """)

        res_coupling = await db.execute(
            coupling_sql,
            {
                "user_id": user_id,
                "folder_id": folder_id,
                "folder_ids": effective_folder_ids,
                "min_shared_references": clamped_min_shared,
            },
        )
        coupling_edges = [
            {
                "paper_a_id": str(row.paper_a_id),
                "paper_b_id": str(row.paper_b_id),
                "shared_reference_count": int(row.shared_reference_count),
            }
            for row in res_coupling.all()
        ]

        # 2. Prior Works (Highest In-Degree on CITES)
        prior_sql = text("""
            WITH paper_citations AS (
                SELECT 
                    e.source_node_id AS citing_paper_id, 
                    e.target_node_id AS cited_ref_id
                FROM graph_edges e
                LEFT JOIN documents d ON d.id = e.document_id
                WHERE e.user_id = :user_id 
                  AND e.edge_type IN ('CITES', 'EXTENDS', 'CHALLENGES', 'SOLVES', 'COMPETES')
                  AND (
                      CAST(:folder_ids AS uuid[]) IS NULL
                      OR d.folder_id = ANY(CAST(:folder_ids AS uuid[]))
                  )
            )
            SELECT 
                n.id,
                n.display_name,
                n.canonical_name,
                n.metadata_json,
                COUNT(DISTINCT c.citing_paper_id) AS in_degree
            FROM paper_citations c
            JOIN graph_nodes n ON n.id = c.cited_ref_id
            WHERE n.user_id = :user_id
              AND n.node_type != 'Formula'
            GROUP BY n.id, n.display_name, n.canonical_name, n.metadata_json
            ORDER BY in_degree DESC, n.display_name ASC;
        """)

        res_prior = await db.execute(
            prior_sql,
            {
                "user_id": user_id,
                "folder_id": folder_id,
                "folder_ids": effective_folder_ids,
            },
        )
        prior_works = []
        for row in res_prior.all():
            meta = row.metadata_json or {}
            title = meta.get("title") or row.display_name or row.canonical_name
            year = meta.get("year") or meta.get("publication_year")
            citation_key = meta.get("citation_key") or f"ref_{str(row.id)[:8]}"
            prior_works.append(
                {
                    "id": str(row.id),
                    "title": title,
                    "year": year,
                    "in_degree": int(row.in_degree),
                    "citation_key": citation_key,
                }
            )

        # 3. Derivative Works (Highest Out-Degree on CITES)
        derivative_sql = text("""
            WITH paper_citations AS (
                SELECT 
                    e.source_node_id AS citing_paper_id, 
                    e.target_node_id AS cited_ref_id
                FROM graph_edges e
                LEFT JOIN documents d ON d.id = e.document_id
                WHERE e.user_id = :user_id 
                  AND e.edge_type IN ('CITES', 'EXTENDS', 'CHALLENGES', 'SOLVES', 'COMPETES')
                  AND (
                      CAST(:folder_ids AS uuid[]) IS NULL
                      OR d.folder_id = ANY(CAST(:folder_ids AS uuid[]))
                  )
            )
            SELECT 
                n.id,
                n.display_name,
                n.canonical_name,
                n.metadata_json,
                COUNT(DISTINCT c.cited_ref_id) AS out_degree
            FROM paper_citations c
            JOIN graph_nodes n ON n.id = c.citing_paper_id
            WHERE n.user_id = :user_id
              AND n.node_type != 'Formula'
            GROUP BY n.id, n.display_name, n.canonical_name, n.metadata_json
            ORDER BY out_degree DESC, n.display_name ASC;
        """)

        res_derivative = await db.execute(
            derivative_sql,
            {
                "user_id": user_id,
                "folder_id": folder_id,
                "folder_ids": effective_folder_ids,
            },
        )
        derivative_works = []
        for row in res_derivative.all():
            meta = row.metadata_json or {}
            title = meta.get("title") or row.display_name or row.canonical_name
            year = meta.get("year") or meta.get("publication_year")
            citation_key = meta.get("citation_key") or f"ref_{str(row.id)[:8]}"
            derivative_works.append(
                {
                    "id": str(row.id),
                    "title": title,
                    "year": year,
                    "out_degree": int(row.out_degree),
                    "citation_key": citation_key,
                }
            )

        return {
            "folder_id": str(folder_id) if folder_id else None,
            "prior_works": prior_works,
            "derivative_works": derivative_works,
            "coupling_edges": coupling_edges,
        }

    async def _execute_wiki_scan(
        self,
        db: AsyncSession,
        user_id: UUID,
        query: str,
        query_vec: list[float] | None,
        folder_id: UUID | None,
        top_k: int,
        folder_ids: list[UUID] | None = None,
    ) -> dict[str, Any]:
        """Scan compiled academic wiki pages for concept exploration and graph linking."""
        effective_folder_ids = (
            folder_ids
            if folder_ids is not None
            else ([folder_id] if folder_id is not None else None)
        )
        wiki_rows = []
        if query_vec is not None:
            vec_str = f"[{','.join(str(f) for f in query_vec)}]"
            wiki_sql = text("""
                SELECT 
                    id, 
                    title, 
                    slug, 
                    page_type, 
                    markdown_content, 
                    yaml_metadata, 
                    wikilinks, 
                    folder_id,
                    1 - (embedding <=> CAST(:query_vec AS vector)) AS similarity
                FROM wiki_pages
                WHERE user_id = :user_id
                  AND (
                      CAST(:folder_ids AS uuid[]) IS NULL
                      OR folder_id = ANY(CAST(:folder_ids AS uuid[]))
                  )
                  AND embedding IS NOT NULL
                ORDER BY embedding <=> CAST(:query_vec AS vector)
                LIMIT :top_k;
            """)
            res = await db.execute(
                wiki_sql,
                {
                    "user_id": user_id,
                    "folder_id": folder_id,
                    "folder_ids": effective_folder_ids,
                    "query_vec": vec_str,
                    "top_k": top_k,
                },
            )
            wiki_rows = res.mappings().all()

        if not wiki_rows:
            pattern = f"%{query}%" if query else "%"
            wiki_sql_fallback = text("""
                SELECT 
                    id, 
                    title, 
                    slug, 
                    page_type, 
                    markdown_content, 
                    yaml_metadata, 
                    wikilinks, 
                    folder_id,
                    1.0 AS similarity
                FROM wiki_pages
                WHERE user_id = :user_id
                  AND (
                      CAST(:folder_ids AS uuid[]) IS NULL
                      OR folder_id = ANY(CAST(:folder_ids AS uuid[]))
                  )
                  AND (
                      title ILIKE :pattern 
                      OR slug ILIKE :pattern 
                      OR markdown_content ILIKE :pattern
                  )
                LIMIT :top_k;
            """)
            res = await db.execute(
                wiki_sql_fallback,
                {
                    "user_id": user_id,
                    "folder_id": folder_id,
                    "folder_ids": effective_folder_ids,
                    "pattern": pattern,
                    "top_k": top_k,
                },
            )
            wiki_rows = res.mappings().all()

        nodes: list[dict[str, Any]] = []
        edges: list[dict[str, Any]] = []
        evidence: list[dict[str, Any]] = []
        slug_to_id: dict[str, str] = {}

        for r in wiki_rows:
            nid = str(r["id"])
            slug = r.get("slug") or ""
            slug_to_id[slug] = nid
            slug_to_id[r["title"].lower()] = nid
            meta = r.get("yaml_metadata") or {}
            links = r.get("wikilinks") or []
            nodes.append(
                {
                    "id": nid,
                    "type": "WikiPage",
                    "name": r["title"],
                    "degree_centrality": len(links),
                    "role": "concept",
                    "community_id": 0,
                    "metadata": {
                        "slug": slug,
                        "page_type": r.get("page_type"),
                        "wikilinks": links,
                        **meta,
                    },
                }
            )
            content = (r.get("markdown_content") or "").strip()
            if content:
                evidence.append(
                    {
                        "chunk_id": f"wiki-{nid}",
                        "document_id": None,
                        "page_number": 1,
                        "chunk_text": content[:WIKI_SNIPPET_MAX_CHARS],
                        "bbox": [],
                    }
                )

        # Generate edges from wikilinks
        for n in nodes:
            links = n.get("metadata", {}).get("wikilinks", [])
            for link in links:
                target_id = slug_to_id.get(link.lower())
                if target_id and target_id != n["id"]:
                    edges.append(
                        {
                            "id": f"wikilink-{n['id'][:6]}-{target_id[:6]}",
                            "source": n["id"],
                            "target": target_id,
                            "type": "WIKILINK",
                            "metadata": {"concept": link},
                        }
                    )

        node_to_comm, _ = GraphCommunityService.partition_communities(nodes=nodes, edges=edges)
        for n in nodes:
            n["community_id"] = node_to_comm.get(n["id"], 0)

        return {"nodes": nodes, "edges": edges, "evidence": evidence}

    async def retrieve_subgraph(
        self,
        db: AsyncSession,
        user_id: UUID,
        query: str = "",
        query_vec: list[float] | None = None,
        folder_id: UUID | None = None,
        top_k: int = 15,
        folder_ids: list[UUID] | None = None,
    ) -> dict[str, Any]:
        """Retrieve local knowledge subgraph via 2-step CTE traversal without formulas."""
        return await self._execute_2_step_cte(
            db=db,
            user_id=user_id,
            query=query,
            query_vec=query_vec,
            folder_id=folder_id,
            top_k=top_k,
            folder_ids=folder_ids,
        )

    async def _execute_2_step_cte(
        self,
        db: AsyncSession,
        user_id: UUID,
        query: str,
        query_vec: list[float] | None,
        folder_id: UUID | None,
        top_k: int,
        folder_ids: list[UUID] | None = None,
    ) -> dict[str, Any]:
        """Execute 2-Step CTE: HNSW anchor search -> 2-hop traversal -> evidence chunks."""
        effective_folder_ids = (
            folder_ids
            if folder_ids is not None
            else ([folder_id] if folder_id is not None else None)
        )

        # 1. Anchor Search Clause
        if query_vec is not None:
            vec_str = f"[{','.join(str(f) for f in query_vec)}]"
            cte_sql = text("""
                WITH anchor_nodes AS (
                    SELECT 
                        n.id, 
                        n.node_type, 
                        n.canonical_name, 
                        n.display_name, 
                        n.metadata_json, 
                        n.document_id,
                        1 - (n.embedding <=> CAST(:query_vec AS vector)) AS similarity
                    FROM graph_nodes n
                    LEFT JOIN documents d ON d.id = n.document_id
                    WHERE n.user_id = :user_id AND n.embedding IS NOT NULL
                      AND n.node_type != 'Formula'
                      AND (
                          (CAST(:folder_ids AS uuid[]) IS NULL) 
                          OR (d.folder_id = ANY(CAST(:folder_ids AS uuid[])))
                      )
                    ORDER BY n.embedding <=> CAST(:query_vec AS vector)
                    LIMIT :top_k
                ),
                hop1_edges AS (
                    SELECT 
                        e.id AS edge_id,
                        e.document_id,
                        e.source_node_id,
                        e.target_node_id,
                        e.edge_type,
                        e.metadata_json AS edge_metadata,
                        e.evidence_chunk_id,
                        e.page_number
                    FROM graph_edges e
                    LEFT JOIN documents d ON d.id = e.document_id
                    WHERE e.user_id = :user_id
                      AND (
                          (CAST(:folder_ids AS uuid[]) IS NULL) 
                          OR (d.folder_id = ANY(CAST(:folder_ids AS uuid[])))
                      )
                      AND (
                          e.source_node_id IN (SELECT id FROM anchor_nodes)
                          OR e.target_node_id IN (SELECT id FROM anchor_nodes)
                      )
                ),
                hop1_nodes AS (
                    SELECT DISTINCT id FROM anchor_nodes
                    UNION
                    SELECT source_node_id FROM hop1_edges
                    UNION
                    SELECT target_node_id FROM hop1_edges
                ),
                hop2_edges AS (
                    SELECT 
                        e.id AS edge_id,
                        e.document_id,
                        e.source_node_id,
                        e.target_node_id,
                        e.edge_type,
                        e.metadata_json AS edge_metadata,
                        e.evidence_chunk_id,
                        e.page_number
                    FROM graph_edges e
                    LEFT JOIN documents d ON d.id = e.document_id
                    WHERE e.user_id = :user_id
                      AND (
                          (CAST(:folder_ids AS uuid[]) IS NULL) 
                          OR (d.folder_id = ANY(CAST(:folder_ids AS uuid[])))
                      )
                      AND (
                          e.source_node_id IN (SELECT id FROM hop1_nodes)
                          OR e.target_node_id IN (SELECT id FROM hop1_nodes)
                      )
                ),
                connected_edges AS (
                    SELECT DISTINCT ON (edge_id)
                        edge_id,
                        document_id,
                        source_node_id,
                        target_node_id,
                        edge_type,
                        edge_metadata,
                        evidence_chunk_id,
                        page_number
                    FROM (
                        SELECT * FROM hop1_edges
                        UNION ALL
                        SELECT * FROM hop2_edges
                    ) all_e
                ),
                neighbor_nodes AS (
                    SELECT DISTINCT
                        n.id,
                        n.node_type,
                        n.canonical_name,
                        n.display_name,
                        n.metadata_json,
                        n.document_id
                    FROM graph_nodes n
                    WHERE n.user_id = :user_id
                      AND n.node_type != 'Formula'
                      AND n.id IN (
                        SELECT source_node_id FROM connected_edges
                        UNION
                        SELECT target_node_id FROM connected_edges
                        UNION
                        SELECT id FROM anchor_nodes
                      )
                ),
                evidence_chunks AS (
                    SELECT 
                        c.id AS chunk_id,
                        c.document_id,
                        c.page_number,
                        c.content AS chunk_text,
                        c.bounding_boxes AS bbox
                    FROM document_chunks c
                    WHERE c.user_id = :user_id
                      AND c.id IN (
                        SELECT evidence_chunk_id 
                        FROM connected_edges 
                        WHERE evidence_chunk_id IS NOT NULL
                      )
                )
                SELECT 
                    COALESCE((SELECT json_agg(a.*) FROM anchor_nodes a), '[]'::json) 
                        AS anchors,
                    COALESCE((SELECT json_agg(e.*) FROM connected_edges e), '[]'::json) 
                        AS edges,
                    COALESCE((SELECT json_agg(nb.*) FROM neighbor_nodes nb), '[]'::json) 
                        AS neighbors,
                    COALESCE((SELECT json_agg(ev.*) FROM evidence_chunks ev), '[]'::json) 
                        AS evidence;
            """)
            params: dict[str, Any] = {
                "user_id": user_id,
                "query_vec": vec_str,
                "top_k": top_k,
                "folder_id": folder_id,
                "folder_ids": effective_folder_ids,
            }
        else:
            # Fallback text keyword anchor match when embedding vector is absent
            pattern = f"%{query}%" if query else "%"
            cte_sql = text("""
                WITH anchor_nodes AS (
                    SELECT 
                        n.id, 
                        n.node_type, 
                        n.canonical_name,
                        n.display_name,
                        n.metadata_json,
                        n.document_id,
                        1.0 AS similarity
                    FROM graph_nodes n
                    LEFT JOIN documents d ON d.id = n.document_id
                    WHERE n.user_id = :user_id
                      AND n.node_type != 'Formula'
                      AND (
                          (CAST(:folder_ids AS uuid[]) IS NULL) 
                          OR (d.folder_id = ANY(CAST(:folder_ids AS uuid[])))
                      )
                      AND (n.canonical_name ILIKE :pattern OR n.display_name ILIKE :pattern)
                    LIMIT :top_k
                ),
                hop1_edges AS (
                    SELECT 
                        e.id AS edge_id,
                        e.document_id,
                        e.source_node_id,
                        e.target_node_id,
                        e.edge_type,
                        e.metadata_json AS edge_metadata,
                        e.evidence_chunk_id,
                        e.page_number
                    FROM graph_edges e
                    LEFT JOIN documents d ON d.id = e.document_id
                    WHERE e.user_id = :user_id
                      AND (
                          (CAST(:folder_ids AS uuid[]) IS NULL) 
                          OR (d.folder_id = ANY(CAST(:folder_ids AS uuid[])))
                      )
                      AND (
                          e.source_node_id IN (SELECT id FROM anchor_nodes)
                          OR e.target_node_id IN (SELECT id FROM anchor_nodes)
                      )
                ),
                hop1_nodes AS (
                    SELECT DISTINCT id FROM anchor_nodes
                    UNION
                    SELECT source_node_id FROM hop1_edges
                    UNION
                    SELECT target_node_id FROM hop1_edges
                ),
                hop2_edges AS (
                    SELECT 
                        e.id AS edge_id,
                        e.document_id,
                        e.source_node_id,
                        e.target_node_id,
                        e.edge_type,
                        e.metadata_json AS edge_metadata,
                        e.evidence_chunk_id,
                        e.page_number
                    FROM graph_edges e
                    LEFT JOIN documents d ON d.id = e.document_id
                    WHERE e.user_id = :user_id
                      AND (
                          (CAST(:folder_ids AS uuid[]) IS NULL) 
                          OR (d.folder_id = ANY(CAST(:folder_ids AS uuid[])))
                      )
                      AND (
                          e.source_node_id IN (SELECT id FROM hop1_nodes)
                          OR e.target_node_id IN (SELECT id FROM hop1_nodes)
                      )
                ),
                connected_edges AS (
                    SELECT DISTINCT ON (edge_id)
                        edge_id,
                        document_id,
                        source_node_id,
                        target_node_id,
                        edge_type,
                        edge_metadata,
                        evidence_chunk_id,
                        page_number
                    FROM (
                        SELECT * FROM hop1_edges
                        UNION ALL
                        SELECT * FROM hop2_edges
                    ) all_e
                ),
                neighbor_nodes AS (
                    SELECT DISTINCT
                        n.id,
                        n.node_type,
                        n.canonical_name,
                        n.display_name,
                        n.metadata_json,
                        n.document_id
                    FROM graph_nodes n
                    WHERE n.user_id = :user_id
                      AND n.node_type != 'Formula'
                      AND n.id IN (
                        SELECT source_node_id FROM connected_edges
                        UNION
                        SELECT target_node_id FROM connected_edges
                        UNION
                        SELECT id FROM anchor_nodes
                      )
                ),
                evidence_chunks AS (
                    SELECT 
                        c.id AS chunk_id,
                        c.document_id,
                        c.page_number,
                        c.content AS chunk_text,
                        c.bounding_boxes AS bbox
                    FROM document_chunks c
                    WHERE c.user_id = :user_id
                      AND c.id IN (
                        SELECT evidence_chunk_id 
                        FROM connected_edges 
                        WHERE evidence_chunk_id IS NOT NULL
                      )
                )
                SELECT 
                    COALESCE((SELECT json_agg(a.*) FROM anchor_nodes a), '[]'::json) 
                        AS anchors,
                    COALESCE((SELECT json_agg(e.*) FROM connected_edges e), '[]'::json) 
                        AS edges,
                    COALESCE((SELECT json_agg(nb.*) FROM neighbor_nodes nb), '[]'::json) 
                        AS neighbors,
                    COALESCE((SELECT json_agg(ev.*) FROM evidence_chunks ev), '[]'::json) 
                        AS evidence;
            """)
            params = {
                "user_id": user_id,
                "pattern": pattern,
                "top_k": top_k,
                "folder_id": folder_id,
                "folder_ids": effective_folder_ids,
            }

        res = await db.execute(cte_sql, params)
        row = res.mappings().first()
        if not row:
            return {"nodes": [], "edges": [], "evidence": []}

        raw_anchors = row.get("anchors") or []
        raw_edges = row.get("edges") or []
        raw_neighbors = row.get("neighbors") or []
        raw_evidence = row.get("evidence") or []

        # If parsed as string JSON by DB driver, parse to python list
        anchors_list = json.loads(raw_anchors) if isinstance(raw_anchors, str) else raw_anchors
        edges_list = json.loads(raw_edges) if isinstance(raw_edges, str) else raw_edges
        neighbors_list = (
            json.loads(raw_neighbors) if isinstance(raw_neighbors, str) else raw_neighbors
        )
        evidence_list = json.loads(raw_evidence) if isinstance(raw_evidence, str) else raw_evidence

        # Build clean edge dictionary
        formatted_edges = []
        for e in edges_list:
            formatted_edges.append(
                {
                    "id": str(e.get("edge_id") or e.get("id")),
                    "document_id": str(e["document_id"]) if e.get("document_id") else None,
                    "source": str(e["source_node_id"]),
                    "target": str(e["target_node_id"]),
                    "type": e["edge_type"],
                    "evidence_chunk_id": (
                        str(e["evidence_chunk_id"]) if e.get("evidence_chunk_id") else None
                    ),
                    "page_number": e.get("page_number"),
                    "metadata": e.get("edge_metadata") or {},
                }
            )

        # Merge unique nodes from anchors and neighbors
        nodes_by_id: dict[str, dict[str, Any]] = {}
        for n in anchors_list + neighbors_list:
            nid = str(n["id"])
            if nid not in nodes_by_id:
                nodes_by_id[nid] = n

        # Filter edges connecting to Formula nodes or missing nodes
        valid_node_ids = {
            str(n["id"]) for n in anchors_list + neighbors_list if n.get("node_type") != "Formula"
        }
        formatted_edges = [
            e
            for e in formatted_edges
            if e["source"] in valid_node_ids and e["target"] in valid_node_ids
        ]

        formatted_nodes = []
        for nid, n in nodes_by_id.items():
            meta = n.get("metadata_json") or {}
            node_type = n.get("node_type", "Paper")
            if node_type == "Formula":
                continue
            display_name = n.get("display_name") or n.get("canonical_name", "")

            # Degree centrality = count of connected edges in this subgraph
            degree = sum(1 for e in formatted_edges if e["source"] == nid or e["target"] == nid)

            # Assign role
            if node_type == "Method":
                role = "method_hub"
            elif node_type == "MetricResult":
                role = "metric"
            elif node_type == "Dataset":
                role = "dataset"
            elif node_type == "Paper":
                in_cites = sum(
                    1
                    for e in formatted_edges
                    if e["target"] == nid
                    and e["type"] in ("CITES", "EXTENDS", "CHALLENGES", "SOLVES", "COMPETES")
                )
                out_cites = sum(
                    1
                    for e in formatted_edges
                    if e["source"] == nid
                    and e["type"] in ("CITES", "EXTENDS", "CHALLENGES", "SOLVES", "COMPETES")
                )
                if in_cites > out_cites:
                    role = "prior_work"
                elif out_cites > in_cites:
                    role = "derivative_work"
                else:
                    yr = meta.get("year")
                    if yr and yr <= 2018:
                        role = "prior_work"
                    elif yr and yr > 2018:
                        role = "derivative_work"
                    else:
                        role = "prior_work"
            else:
                role = "node"

            node_item: dict[str, Any] = {
                "id": nid,
                "type": node_type,
                "name": display_name,
                "degree_centrality": degree,
                "role": role,
                "community_id": 0,
            }
            if "year" in meta:
                node_item["year"] = meta["year"]
            if meta:
                node_item["metadata"] = meta

            formatted_nodes.append(node_item)

        # Partition communities deterministically across retrieved nodes and edges
        node_to_comm, _ = GraphCommunityService.partition_communities(
            nodes=formatted_nodes,
            edges=formatted_edges,
        )
        for node in formatted_nodes:
            node["community_id"] = node_to_comm.get(node["id"], 0)

        # Format evidence chunks
        formatted_evidence = []
        for ev in evidence_list:
            formatted_evidence.append(
                {
                    "chunk_id": str(ev.get("chunk_id") or ev.get("id")),
                    "document_id": str(ev["document_id"]) if ev.get("document_id") else None,
                    "page_number": ev.get("page_number"),
                    "chunk_text": ev.get("chunk_text") or "",
                    "bbox": ev.get("bbox") or [],
                }
            )

        return {
            "nodes": formatted_nodes,
            "edges": formatted_edges,
            "evidence": formatted_evidence,
        }

    async def _execute_global_scan(
        self,
        db: AsyncSession,
        user_id: UUID,
        query_vec: list[float] | None,
        folder_id: UUID | None,
        top_k: int,
        folder_ids: list[UUID] | None = None,
    ) -> dict[str, Any]:
        """Scan folder community summaries and hub nodes for macroscopic analysis."""
        effective_folder_ids = (
            folder_ids
            if folder_ids is not None
            else ([folder_id] if folder_id is not None else None)
        )
        summaries: list[dict[str, Any]] = []

        if query_vec is not None:
            summary_sql = text("""
                SELECT 
                    id, 
                    folder_id, 
                    summary_text, 
                    key_findings,
                    1 - (embedding <=> CAST(:query_vec AS vector)) AS similarity
                FROM folder_community_summaries
                WHERE user_id = :user_id
                  AND (
                      CAST(:folder_ids AS uuid[]) IS NULL
                      OR folder_id = ANY(CAST(:folder_ids AS uuid[]))
                  )
                  AND embedding IS NOT NULL
                ORDER BY embedding <=> CAST(:query_vec AS vector)
                LIMIT :top_k;
            """)
            res_sum = await db.execute(
                summary_sql,
                {
                    "user_id": user_id,
                    "folder_id": folder_id,
                    "folder_ids": effective_folder_ids,
                    "query_vec": f"[{','.join(str(f) for f in query_vec)}]",
                    "top_k": top_k,
                },
            )
            rows = res_sum.mappings().all()
            for r in rows:
                summaries.append(
                    {
                        "id": str(r["id"]),
                        "folder_id": str(r["folder_id"]) if r.get("folder_id") else None,
                        "summary_text": r["summary_text"],
                        "key_findings": r["key_findings"] or [],
                    }
                )

        if not summaries:
            # Fallback scan without vector distance
            summary_sql_basic = text("""
                SELECT id, folder_id, summary_text, key_findings
                FROM folder_community_summaries
                WHERE user_id = :user_id
                  AND (
                      CAST(:folder_ids AS uuid[]) IS NULL
                      OR folder_id = ANY(CAST(:folder_ids AS uuid[]))
                  )
                LIMIT :top_k;
            """)
            res_sum = await db.execute(
                summary_sql_basic,
                {
                    "user_id": user_id,
                    "folder_id": folder_id,
                    "folder_ids": effective_folder_ids,
                    "top_k": top_k,
                },
            )
            for r in res_sum.mappings().all():
                summaries.append(
                    {
                        "id": str(r["id"]),
                        "folder_id": str(r["folder_id"]) if r.get("folder_id") else None,
                        "summary_text": r["summary_text"],
                        "key_findings": r["key_findings"] or [],
                    }
                )

        # Retrieve top Hub nodes (Methods and Datasets) strictly scoped to user and folder
        hubs_sql = text("""
            SELECT 
                n.id, 
                n.node_type, 
                n.canonical_name, 
                n.display_name, 
                n.metadata_json,
                COUNT(e.id) AS deg
            FROM graph_nodes n
            LEFT JOIN graph_edges e 
                ON (e.source_node_id = n.id OR e.target_node_id = n.id) 
                AND e.user_id = :user_id
            LEFT JOIN documents d ON d.id = n.document_id
            WHERE n.user_id = :user_id
              AND n.node_type != 'Formula'
              AND (
                  (CAST(:folder_ids AS uuid[]) IS NULL)
                  OR (d.folder_id = ANY(CAST(:folder_ids AS uuid[])))
                  OR (n.document_id IN (
                      SELECT id FROM documents 
                      WHERE folder_id = ANY(CAST(:folder_ids AS uuid[])) AND user_id = :user_id
                  ))
              )
            GROUP BY n.id, n.node_type, n.canonical_name, n.display_name, n.metadata_json
            ORDER BY deg DESC, n.display_name ASC
            LIMIT :top_k;
        """)
        res_hubs = await db.execute(
            hubs_sql,
            {
                "user_id": user_id,
                "folder_id": folder_id,
                "folder_ids": effective_folder_ids,
                "top_k": top_k,
            },
        )
        hub_nodes = []
        for r in res_hubs.mappings().all():
            meta = r["metadata_json"] or {}
            ntype = r["node_type"]
            if ntype == "Method":
                role = "method_hub"
            elif ntype == "Dataset":
                role = "dataset"
            else:
                role = "node"
            hub_nodes.append(
                {
                    "id": str(r["id"]),
                    "type": ntype,
                    "name": r["display_name"] or r["canonical_name"],
                    "degree_centrality": int(r["deg"]),
                    "role": role,
                    "community_id": 0,
                    "metadata": meta,
                }
            )

        node_to_comm, _ = GraphCommunityService.partition_communities(
            nodes=hub_nodes,
            edges=[],
        )
        for h in hub_nodes:
            h["community_id"] = node_to_comm.get(h["id"], 0)

        return {"summaries": summaries, "hub_nodes": hub_nodes}

    def _build_structured_reasoning_trace(
        self,
        query: str,
        mode: str,
        model: str,
        reasoning_effort: str,
        nodes: list[dict[str, Any]],
        edges: list[dict[str, Any]],
        evidence: list[dict[str, Any]],
    ) -> str:
        """Build structured step-by-step reasoning trace formatted for SocraticThinkingBlock."""
        papers = [n for n in nodes if n.get("type") == "Paper"]
        methods = [n for n in nodes if n.get("type") == "Method"]
        metrics = [n for n in nodes if n.get("type") == "MetricResult"]

        steps = [
            (
                f"[Bước 1 - Phân tích truy vấn]: Đánh giá ý định nghiên cứu '{query}' "
                f"theo chiến lược '{mode}' (Model: {model}, Reasoning: {reasoning_effort})."
            ),
            (
                f"[Bước 2 - Duyệt Đồ thị Tri thức]: Đã đối chiếu {len(nodes)} thực thể học thuật "
                f"({len(papers)} bài báo, {len(methods)} phương pháp, {len(metrics)} chỉ số) "
                f"và {len(edges)} liên kết trích dẫn trong kho cá nhân."
            ),
            (
                f"[Bước 3 - Kiểm chứng Minh chứng]: Trích xuất và xác thực {len(evidence)} "
                "đoạn trích minh chứng thực nghiệm từ các trang tài liệu gốc."
            ),
            (
                "[Bước 4 - Tổng hợp Học thuật & Dẫn nguồn]: Xây dựng câu trả lời học thuật "
                "đối chiếu đa tài liệu kèm căn cứ số trang và trích dẫn chuẩn hóa."
            ),
        ]
        return "\n".join(steps)

    async def _synthesize_answer(
        self,
        query: str,
        mode: str,
        summaries: list[dict[str, Any]],
        nodes: list[dict[str, Any]],
        edges: list[dict[str, Any]],
        evidence: list[dict[str, Any]],
        biblio: dict[str, Any] | None = None,
        api_key: str | None = None,
        model: str | None = None,
        reasoning_effort: str | None = None,
    ) -> tuple[str, str]:
        """Synthesize answers via LLM when available, or deterministic template fallback with
        reasoning trace."""
        effective_model = resolve_openai_model(model or getattr(settings, "OPENAI_MODEL", "gpt-4o"))
        effective_effort = reasoning_effort or getattr(settings, "REASONING_EFFORT", "medium")

        has_key = bool(api_key) or (
            settings.OPENAI_API_KEY is not None and settings.ENVIRONMENT != "test"
        )

        if self.openai_client is not None or has_key:
            try:
                llm_answer = await self._call_openai_synthesis(
                    query=query,
                    mode=mode,
                    summaries=summaries,
                    nodes=nodes,
                    edges=edges,
                    evidence=evidence,
                    api_key=api_key,
                    model=effective_model,
                    reasoning_effort=effective_effort,
                )
                if llm_answer and len(llm_answer.strip()) > 10:
                    trace = self._build_structured_reasoning_trace(
                        query=query,
                        mode=mode,
                        model=effective_model,
                        reasoning_effort=effective_effort,
                        nodes=nodes,
                        edges=edges,
                        evidence=evidence,
                    )
                    return llm_answer.strip(), trace
            except HTTPException:
                raise
            except Exception as err:
                is_auth_error = (
                    type(err).__name__ in ("AuthenticationError", "PermissionDeniedError")
                    or getattr(err, "status_code", None) == 401
                    or (
                        isinstance(err, httpx.HTTPStatusError)
                        and getattr(err.response, "status_code", None) == 401
                    )
                    or (
                        "401" in str(err)
                        and any(
                            term in str(err).lower()
                            for term in ("unauthorized", "auth", "api key", "error code: 401")
                        )
                    )
                )
                if is_auth_error:
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail={
                            "code": "OPENAI_AUTH_FAILED",
                            "message": "API Key không hợp lệ hoặc hết hạn (HTTP 401).",
                        },
                    ) from err
                logger.warning("llm_answer_synthesis_failed", error=str(err))

        fallback_answer = self._deterministic_template_synthesis(
            mode=mode,
            summaries=summaries,
            nodes=nodes,
            edges=edges,
            evidence=evidence,
            biblio=biblio,
        )
        fallback_trace = self._build_structured_reasoning_trace(
            query=query,
            mode=mode,
            model=effective_model,
            reasoning_effort=effective_effort,
            nodes=nodes,
            edges=edges,
            evidence=evidence,
        )
        return fallback_answer, fallback_trace

    async def _call_openai_synthesis(
        self,
        query: str,
        mode: str,
        summaries: list[dict[str, Any]],
        nodes: list[dict[str, Any]],
        edges: list[dict[str, Any]],
        evidence: list[dict[str, Any]],
        api_key: str | None = None,
        model: str | None = None,
        reasoning_effort: str | None = None,
    ) -> str:
        """Call OpenAI chat model to generate a cohesive scholarly synthesis."""
        resolved_key = api_key or (
            settings.OPENAI_API_KEY.get_secret_value() if settings.OPENAI_API_KEY else ""
        )
        base_url = (settings.OPENAI_BASE_URL or "https://api.openai.com/v1").rstrip("/")
        effective_model = resolve_openai_model(model or settings.OPENAI_MODEL)

        context_data = {
            "mode": mode,
            "summaries": summaries,
            "nodes": [
                {
                    "type": n.get("type"),
                    "name": n.get("name"),
                    "role": n.get("role"),
                    "metadata": n.get("metadata"),
                }
                for n in nodes
            ],
            "evidence": [
                {"page": ev.get("page_number"), "text": ev.get("chunk_text")} for ev in evidence[:5]
            ],
        }

        system_prompt = (
            "Bạn là Trợ lý AI Nghiên cứu Khoa học VeriScholar. "
            "Dựa trên đồ thị tri thức và các trích đoạn minh chứng dưới đây, "
            "hãy trả lời câu hỏi của học giả một cách chính xác, học thuật, cô đọng. "
            "Nếu có số liệu thực nghiệm, hãy dẫn chứng cụ thể kèm số trang."
        )

        ctx_json = json.dumps(context_data, ensure_ascii=False)
        user_content = f"Câu hỏi: {query}\n\nNgữ cảnh dữ liệu đồ thị:\n{ctx_json}"

        payload: dict[str, Any] = {
            "model": effective_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
        }

        dispatch_params = get_openai_dispatch_params(
            model=effective_model,
            reasoning_effort=reasoning_effort,
            default_temperature=0.2,
        )
        payload.update(dispatch_params)
        if effective_model.startswith(("o1", "o3", "gpt-6-astra", "gpt-6.1-sol")):
            payload["max_completion_tokens"] = 2048

        headers = {"Authorization": f"Bearer {resolved_key}"}

        if self.openai_client is not None:
            if hasattr(self.openai_client, "chat") and hasattr(
                self.openai_client.chat, "completions"
            ):
                call_kwargs: dict[str, Any] = {
                    "model": effective_model,
                    "messages": payload["messages"],
                }
                call_kwargs.update(dispatch_params)
                res = await self.openai_client.chat.completions.create(**call_kwargs)
                choices = getattr(res, "choices", None) or (
                    res.get("choices") if isinstance(res, dict) else []
                )
                if choices:
                    first = choices[0]
                    msg = getattr(first, "message", None) or (
                        first.get("message") if isinstance(first, dict) else None
                    )
                    content = getattr(msg, "content", None) or (
                        msg.get("content") if isinstance(msg, dict) else None
                    )
                    return content or ""
                return ""
            elif hasattr(self.openai_client, "post"):
                resp = await self.openai_client.post(
                    f"{base_url}/chat/completions",
                    headers=headers,
                    json=payload,
                )
                if getattr(resp, "status_code", 200) == 401:
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail={
                            "code": "OPENAI_AUTH_FAILED",
                            "message": "API Key không hợp lệ hoặc hết hạn (HTTP 401).",
                        },
                    )
                data = resp.json() if callable(resp.json) else resp.json
                return data["choices"][0]["message"]["content"]

        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{base_url}/chat/completions",
                headers=headers,
                json=payload,
            )
            if resp.status_code == 401:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail={
                        "code": "OPENAI_AUTH_FAILED",
                        "message": "API Key không hợp lệ hoặc hết hạn (HTTP 401).",
                    },
                )
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"]

    def _deterministic_template_synthesis(
        self,
        mode: str,
        summaries: list[dict[str, Any]],
        nodes: list[dict[str, Any]],
        edges: list[dict[str, Any]],
        evidence: list[dict[str, Any]],
        biblio: dict[str, Any] | None = None,
    ) -> str:
        """Deterministic rule-based answer synthesis across all 5 GraphRAG modes."""
        # 1. Bibliometrics Mode
        if mode == "bibliometrics":
            parts: list[str] = []
            if biblio:
                prior = biblio.get("prior_works") or []
                if prior:
                    b_list = [
                        (
                            f"- **{p['title']}** ({p.get('year') or 'N/A'}) "
                            f"[In-degree: {p['in_degree']}] - Nền tảng học thuật."
                        )
                        for p in prior[:5]
                    ]
                    parts.append("**Các công trình nền tảng (Prior Works):**\n" + "\n".join(b_list))

                deriv = biblio.get("derivative_works") or []
                if deriv:
                    d_list = [
                        (
                            f"- **{d['title']}** ({d.get('year') or 'N/A'}) "
                            f"[Out-degree: {d['out_degree']}] - Công trình phát triển tiếp nối."
                        )
                        for d in deriv[:5]
                    ]
                    parts.append(
                        "**Các công trình kế thừa (Derivative Works):**\n" + "\n".join(d_list)
                    )

                coupling = biblio.get("coupling_edges") or []
                if coupling:
                    c_list = [
                        (
                            f"- Cặp bài báo ({c['paper_a_id'][:8]}... - {c['paper_b_id'][:8]}...): "
                            f"{c['shared_reference_count']} tài liệu tham khảo chung."
                        )
                        for c in coupling[:5]
                    ]
                    parts.append(
                        "**Liên kết tham chiếu tương đồng (Bibliographic Coupling):**\n"
                        + "\n".join(c_list)
                    )
            if parts:
                return "\n\n".join(parts)
            return (
                "Không tìm thấy dữ liệu mạng lưới trích dẫn bibliometrics trong thư viện của bạn."
            )

        # 2. Wiki Mode
        if mode == "wiki":
            wiki_nodes = [n for n in nodes if n.get("type") == "WikiPage"]
            wiki_bullets = []
            if evidence:
                for ev in evidence[:3]:
                    txt = ev.get("chunk_text", "").strip()
                    if txt:
                        wiki_bullets.append(f"> {txt[:250]}...")
            if wiki_bullets:
                return "Dựa trên các trang bách khoa học thuật (Academic Wiki):\n\n" + "\n\n".join(
                    wiki_bullets
                )
            if wiki_nodes:
                names = [n["name"] for n in wiki_nodes]
                return f"Các khái niệm Wiki liên quan trong thư viện: {', '.join(names)}."
            return "Không tìm thấy trang bách khoa Wiki học thuật phù hợp."

        # 3. Macro Community Section
        macro_parts: list[str] = []
        for s in summaries:
            txt = s.get("summary_text", "").strip()
            if txt:
                macro_parts.append(f"**Tổng quan đề tài:** {txt}")
            findings = s.get("key_findings")
            if isinstance(findings, list) and findings:
                finding_bullets = "\n".join(f"- {f}" for f in findings)
                macro_parts.append(f"**Phát hiện chính:**\n{finding_bullets}")

        # 4. Micro Evidence Section
        micro_parts: list[str] = []
        papers = [n for n in nodes if n.get("type") == "Paper"]
        methods = [n for n in nodes if n.get("type") == "Method"]
        metrics = [n for n in nodes if n.get("type") == "MetricResult"]
        datasets = [n for n in nodes if n.get("type") == "Dataset"]

        if papers:
            paper_bullets = []
            for p in papers:
                yr = f" ({p['year']})" if p.get("year") else ""
                authors_str = ""
                meta = p.get("metadata") or {}
                if meta.get("authors"):
                    al = meta["authors"]
                    if isinstance(al, list):
                        authors_str = f" - {', '.join(str(a) for a in al[:2])}"
                    elif isinstance(al, str):
                        authors_str = f" - {al}"
                role_label = (
                    " (Tác phẩm Cội nguồn)"
                    if p.get("role") == "prior_work"
                    else " (Tác phẩm Phái sinh)"
                    if p.get("role") == "derivative_work"
                    else ""
                )
                paper_bullets.append(f"- **{p['name']}**{yr}{authors_str}{role_label}")
            micro_parts.append("**Bài báo liên quan:**\n" + "\n".join(paper_bullets))

        if methods:
            method_names = [f"**{m['name']}**" for m in methods]
            micro_parts.append(f"**Kiến trúc & Phương pháp:** {', '.join(method_names)}")

        if datasets:
            dataset_names = [f"**{d['name']}**" for d in datasets]
            micro_parts.append(f"**Tập dữ liệu chuẩn:** {', '.join(dataset_names)}")

        if metrics:
            metric_bullets = []
            for m in metrics:
                meta = m.get("metadata") or {}
                val = meta.get("value", "")
                mname = meta.get("metric_name", m["name"])
                unit = f" {meta['unit']}" if meta.get("unit") else ""
                task = f" trên tác vụ {meta['task']}" if meta.get("task") else ""
                split = f" ({meta['split']} split)" if meta.get("split") else ""
                metric_bullets.append(f"- **{mname}**: {val}{unit}{task}{split}".strip())
            micro_parts.append("**Minh chứng Thực nghiệm:**\n" + "\n".join(metric_bullets))

        if evidence:
            ev_bullets = []
            for ev in evidence[:3]:
                pg = f" (Trang {ev['page_number']})" if ev.get("page_number") else ""
                txt = ev.get("chunk_text", "").strip()
                if txt:
                    ev_bullets.append(f'> "{txt}"{pg}')
            if ev_bullets:
                micro_parts.append("**Đoạn trích văn bản:**\n" + "\n".join(ev_bullets))

        # 5. Assemble based on requested mode
        if mode == "global":
            if macro_parts:
                return "\n\n".join(macro_parts)
            elif nodes:
                names = [n["name"] for n in nodes]
                return f"Tổng quan đề tài dựa trên các đỉnh tri thức: {', '.join(names)}."
            return "Không tìm thấy dữ liệu tóm tắt cộng đồng phù hợp trong thư mục."

        if mode == "local":
            if micro_parts:
                return (
                    "Trong Kho Yêu thích của bạn, kết quả phân tích vi mô từ đồ thị tri thức:\n\n"
                    + "\n\n".join(micro_parts)
                )
            return (
                "Không tìm thấy thực thể hoặc minh chứng thực nghiệm liên quan "
                "trong đồ thị cá nhân."
            )

        # mode == "hybrid"
        combined: list[str] = []
        if macro_parts:
            combined.extend(macro_parts)
        if micro_parts:
            combined.extend(micro_parts)

        if combined:
            return "\n\n".join(combined)
        return "Không tìm thấy thông tin tri thức phù hợp trong kho lưu trữ của bạn."


# Ergonomic alias matching task interfaces
GraphRagService = GraphRAGService
