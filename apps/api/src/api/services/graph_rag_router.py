"""GraphRAG Query Decomposer and Multi-Intent Router (Module 5).

Decomposes academic queries into macro, micro, bibliometric, and wiki intents,
and routes them through the appropriate 5-mode graph retrieval pipelines:
- Local Entity Lookup (local / graph_local)
- Global Thematic Synthesis (global / graph_global)
- Hybrid Dual Retrieval (hybrid / graph_hybrid)
- Bibliometric Graph Trace (bibliometrics / graph_bibliometrics)
- Academic Wiki Synthesis (wiki / graph_wiki)
"""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

logger = structlog.get_logger("api.services.graph_rag_router")


class AcademicQueryDecomposer:
    """Decomposes an academic search or question into specific retrieval intents."""

    WIKI_KEYWORDS = [
        "wiki",
        "khái niệm",
        "bách khoa",
        "concept",
        "định nghĩa",
        "trang wiki",
        "thuật ngữ",
    ]

    MACRO_KEYWORDS = [
        "tổng quan",
        "so sánh",
        "sota",
        "xu hướng",
        "overview",
        "survey",
        "comparison",
        "benchmark",
        "các mô hình",
        "toàn cảnh",
        "phân tích các",
        "phương pháp tiếp cận",
        "state-of-the-art",
        "cộng đồng",
        "macro",
    ]

    MICRO_KEYWORDS = [
        "công thức",
        "kết quả",
        "số liệu",
        "giảm bộ nhớ",
        "bleu",
        "accuracy",
        "thực thể",
        "chi tiết",
        "metric",
        "selective attention",
        "layer",
        "architecture",
        "loss",
        "dataset",
        "hiệu năng",
        "thực nghiệm",
        "micro",
    ]

    CITATION_KEYWORDS = [
        "trích dẫn",
        "nền tảng",
        "mối liên hệ",
        "citation",
        "reference",
        "prior work",
        "derivative",
        "nguồn gốc",
        "tác giả",
        "dòng họ",
        "bibliometric",
        "thế hệ",
        "phả hệ",
    ]

    def decompose(self, query: str) -> list[str]:
        """Classify scholarly inquiry and return list of dispatched retrieval tool keys."""
        q = (query or "").lower().strip()
        dispatched: list[str] = []

        is_wiki = any(kw in q for kw in self.WIKI_KEYWORDS)
        is_citation = any(kw in q for kw in self.CITATION_KEYWORDS)
        is_macro = any(kw in q for kw in self.MACRO_KEYWORDS)
        is_micro = any(kw in q for kw in self.MICRO_KEYWORDS)

        if is_wiki:
            dispatched.append("wiki_synthesis")
        if is_citation:
            dispatched.append("bibliometric_graph_trace")
        if is_macro:
            dispatched.append("community_macro_scan")
        if is_micro:
            dispatched.append("entity_subgraph_lookup")

        # Default fallback to dual hybrid if no specific keywords matched
        if not dispatched:
            dispatched = ["community_macro_scan", "entity_subgraph_lookup"]

        return dispatched

    def classify_query_intent(self, query: str) -> str:
        """Classify query into canonical intent string for routing."""
        q = (query or "").lower().strip()
        if any(kw in q for kw in self.WIKI_KEYWORDS):
            return "wiki_synthesis"
        if any(kw in q for kw in self.CITATION_KEYWORDS):
            return "bibliometric_graph_trace"
        is_macro = any(kw in q for kw in self.MACRO_KEYWORDS)
        is_micro = any(kw in q for kw in self.MICRO_KEYWORDS)
        if is_macro and is_micro:
            return "hybrid"
        if is_macro:
            return "global_thematic_synthesis"
        if is_micro:
            return "local_entity_lookup"
        return "hybrid"


class GraphRAGRouter:
    """Intelligently routes academic queries to optimal GraphRAG execution pipelines."""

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

    def __init__(self, graph_service: Any = None) -> None:
        self.graph_service = graph_service
        self.decomposer = AcademicQueryDecomposer()

    def classify_query_intent(self, query: str) -> str:
        """Classify scholarly inquiry into a canonical routing intent."""
        return self.decomposer.classify_query_intent(query)

    async def route_and_query(
        self,
        db: AsyncSession | None = None,
        user_id: UUID | None = None,
        query: str = "",
        mode: (
            Literal[
                "auto",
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
        ) = "auto",
        folder_id: UUID | None = None,
        top_k: int = 5,
        model: str | None = None,
        reasoning_effort: str | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Decompose query, resolve mode, execute retrieval, and bundle badges."""
        dispatched_tools = self.decomposer.decompose(query)

        # Resolve mode
        if mode != "auto":
            resolved_mode = self.MODE_MAP.get(str(mode), str(mode))
        else:
            intent = self.decomposer.classify_query_intent(query)
            resolved_mode = self.MODE_MAP.get(intent, "hybrid")

        logger.info(
            "graphrag_query_routed",
            query=query[:60],
            resolved_mode=resolved_mode,
            dispatched_tools=dispatched_tools,
            model=model,
            reasoning_effort=reasoning_effort,
        )

        res: dict[str, Any]
        if self.graph_service is not None and hasattr(self.graph_service, "query_graph"):
            res = await self.graph_service.query_graph(
                db=db,
                user_id=user_id,
                query=query,
                mode=resolved_mode,
                folder_id=folder_id,
                top_k=top_k,
                model=model,
                reasoning_effort=reasoning_effort,
                **kwargs,
            )
        else:
            res = {
                "mode_used": resolved_mode,
                "answer": "",
                "subgraph": {"nodes": [], "edges": [], "evidence": []},
                "evidence_chunks": [],
                "meta": {},
            }

        res["dispatched_tools"] = dispatched_tools
        if "meta" in res and isinstance(res["meta"], dict):
            res["meta"]["dispatched_tools"] = dispatched_tools
            res["meta"]["resolved_mode"] = resolved_mode

        return res
