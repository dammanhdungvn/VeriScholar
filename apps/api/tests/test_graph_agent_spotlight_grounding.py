"""Regression tests for GraphAgent library paper grounding and spotlight parity."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from api.agents.graph_agent import GraphAgent


class _FakeResult:
    def __init__(self, rows: list[tuple]) -> None:
        self._rows = rows

    def all(self) -> list[tuple]:
        return list(self._rows)


@pytest.mark.asyncio
async def test_search_knowledge_graph_demotes_cited_only_papers_not_in_library() -> None:
    """Cited-only Paper nodes whose title does not match an uploaded document become CitedPaper."""
    user_id = uuid4()
    doc_gat = uuid4()
    doc_flash = uuid4()
    gn_gat = uuid4()
    gn_cited_survey = uuid4()
    gn_flash = uuid4()

    fake_graph_rag = SimpleNamespace(
        query_graph=AsyncMock(
            return_value={
                "status": "success",
                "mode_used": "hybrid",
                "subgraph": {
                    "nodes": [
                        {
                            "id": str(gn_gat),
                            "document_id": str(doc_gat),
                            "type": "Paper",
                            "name": "Graph Attention Networks",
                        },
                        {
                            "id": str(gn_cited_survey),
                            "document_id": str(doc_gat),
                            "type": "Paper",
                            "name": "Deep Learning on Graphs: A Survey",
                        },
                        {
                            "id": str(gn_flash),
                            "document_id": str(doc_flash),
                            "type": "Paper",
                            "name": "FlashAttention: Fast and Memory-Efficient Exact Attention",
                        },
                    ],
                    "edges": [],
                },
                "evidence_chunks": [],
            }
        )
    )
    fake_db = SimpleNamespace(
        execute=AsyncMock(
            return_value=_FakeResult(
                [
                    (doc_gat, "Graph Attention Networks"),
                    (doc_flash, "FlashAttention: Fast and Memory-Efficient Exact Attention"),
                ]
            )
        )
    )

    agent = GraphAgent(graph_rag_service=fake_graph_rag)
    result = await agent.search_knowledge_graph(
        query="deep learning roadmap",
        mode="hybrid",
        db=fake_db,
        user_id=user_id,
    )
    nodes_by_name = {n["name"]: n for n in result["nodes"]}

    assert nodes_by_name["Graph Attention Networks"]["in_library"] is True
    assert nodes_by_name["Graph Attention Networks"]["type"] == "Paper"
    assert (
        nodes_by_name["FlashAttention: Fast and Memory-Efficient Exact Attention"]["in_library"]
        is True
    )
    assert nodes_by_name["Deep Learning on Graphs: A Survey"]["in_library"] is False
    assert nodes_by_name["Deep Learning on Graphs: A Survey"]["type"] == "CitedPaper"
    assert (
        nodes_by_name["Deep Learning on Graphs: A Survey"]["cited_by_library_paper"]
        == "Graph Attention Networks"
    )


@pytest.mark.asyncio
async def test_spotlight_canvas_subgraph_canonicalizes_and_drops_non_library_ids() -> None:
    """spotlight_canvas_subgraph resolves real library docs and drops cited-only/corrupted IDs."""
    user_id = uuid4()
    doc_gcn = uuid4()
    doc_gat = uuid4()
    gn_gcn = uuid4()
    gn_gat = uuid4()
    gn_cited_survey = uuid4()
    corrupted_uuid = str(uuid4())

    fake_db = SimpleNamespace(
        execute=AsyncMock(
            side_effect=[
                # 1st query: persistent library documents
                _FakeResult(
                    [
                        (
                            doc_gcn,
                            "Semi-Supervised Classification with Graph Convolutional Networks",
                        ),
                        (doc_gat, "Graph Attention Networks"),
                    ]
                ),
                # 2nd query: graph_nodes lookup
                _FakeResult(
                    [
                        (
                            gn_gcn,
                            "Paper",
                            "Semi-Supervised Classification with Graph Convolutional Networks",
                            doc_gcn,
                        ),
                        (gn_gat, "Paper", "Graph Attention Networks", doc_gat),
                        (gn_cited_survey, "Paper", "Deep Learning on Graphs: A Survey", doc_gat),
                    ]
                ),
            ]
        )
    )

    agent = GraphAgent()
    res = await agent.spotlight_canvas_subgraph(
        node_ids=[str(gn_gcn), str(gn_cited_survey), str(gn_gat), corrupted_uuid],
        path_order=[str(gn_gcn), str(gn_cited_survey), corrupted_uuid, str(gn_gat)],
        db=fake_db,
        user_id=user_id,
    )

    assert res["status"] == "success"
    assert res["spotlighted"] is True
    assert res["node_ids"] == [str(doc_gcn), str(doc_gat)]
    assert res["path_order"] == [str(doc_gcn), str(doc_gat)]
    assert [p["title"] for p in res["spotlighted_papers"]] == [
        "Semi-Supervised Classification with Graph Convolutional Networks",
        "Graph Attention Networks",
    ]
    assert set(res["dropped_ids"]) == {str(gn_cited_survey), corrupted_uuid}


def test_graph_agent_prompt_supports_cited_paper_disclosure_and_explicit_import() -> None:
    """System prompt instructs GraphAgent to separate CitedPaper and allow explicit import."""
    from api.agents.graph_agent import DEFAULT_GRAPH_AGENT_SYSTEM

    assert "cited_by_library_paper" in DEFAULT_GRAPH_AGENT_SYSTEM
    assert "CitedPaper" in DEFAULT_GRAPH_AGENT_SYSTEM
    assert "Import" in DEFAULT_GRAPH_AGENT_SYSTEM
