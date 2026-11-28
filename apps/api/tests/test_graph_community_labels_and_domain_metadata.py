"""Tests for concise topic community labels and folder domain_color metadata on GET /library/graph."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from api.db.models.document import DocumentModel
from api.db.models.folder import FolderModel
from api.db.models.graph import GraphNodeModel
from api.db.models.user import UserModel
from api.services.graph_community_service import GraphCommunityService
from api.v1.endpoints import library as library_ep
from api.v1.endpoints.library import get_library_graph


def test_partition_communities_generates_concise_topic_labels_without_cluster_suffix() -> None:
    """Verify concise 2-4 word topic labels, no 'Cluster' suffix, and unique disambiguation."""
    service = GraphCommunityService()

    # Case A: Attention Is All You Need + Transformer + Scaled Dot-Product Attention
    nodes_a = [
        {"id": "p1", "label": "Attention Is All You Need", "type": "Paper"},
        {"id": "c1", "label": "Transformer", "type": "Concept"},
        {"id": "m1", "label": "Scaled Dot-Product Attention", "type": "Method"},
    ]
    edges_a = [
        {"source": "p1", "target": "c1", "weight": 1.0},
        {"source": "p1", "target": "m1", "weight": 1.0},
    ]
    _, comms_a = service.partition_communities(nodes_a, edges_a, seed=42)
    assert len(comms_a) == 1
    label_a = comms_a[0]["label"]
    assert "Cluster" not in label_a
    assert 2 <= len(label_a.split()) <= 4

    # Case B: MapReduce + GFS + Bigtable -> concise <= 4 words, no subtitle, no 'Cluster'
    nodes_b = [
        {
            "id": "p1",
            "label": "MapReduce: Simplified Data Processing on Large Clusters",
            "type": "Paper",
        },
        {"id": "c1", "label": "GFS", "type": "Concept"},
        {"id": "c2", "label": "Bigtable", "type": "Concept"},
    ]
    edges_b = [
        {"source": "p1", "target": "c1", "weight": 1.0},
        {"source": "p1", "target": "c2", "weight": 1.0},
    ]
    _, comms_b = service.partition_communities(nodes_b, edges_b, seed=42)
    assert len(comms_b) == 1
    label_b = comms_b[0]["label"]
    assert not label_b.endswith(" Cluster")
    assert "Cluster" not in label_b
    assert "Simplified Data Processing" not in label_b
    assert 2 <= len(label_b.split()) <= 4

    # Case C: Single paper with colon subtitle -> concise 2-4 words, no 'Cluster'
    nodes_c = [
        {
            "id": "p1",
            "label": "PointNet: Deep Learning on Point Sets for 3D Classification and Segmentation",
            "type": "Paper",
        }
    ]
    _, comms_c = service.partition_communities(nodes_c, [], seed=42)
    assert len(comms_c) == 1
    label_c = comms_c[0]["label"]
    assert "Cluster" not in label_c
    assert "Classification" not in label_c
    assert 2 <= len(label_c.split()) <= 4

    # Case D: Two disconnected identical-topic communities -> second gets ' (2)'
    nodes_d = [
        {"id": "a1", "label": "Attention Is All You Need", "type": "Paper"},
        {"id": "a2", "label": "Transformer", "type": "Concept"},
        {"id": "b1", "label": "Attention Is All You Need", "type": "Paper"},
        {"id": "b2", "label": "Transformer", "type": "Concept"},
    ]
    edges_d = [
        {"source": "a1", "target": "a2", "weight": 1.0},
        {"source": "b1", "target": "b2", "weight": 1.0},
    ]
    _, comms_d = service.partition_communities(nodes_d, edges_d, seed=42)
    assert len(comms_d) == 2
    labels_d = [c["label"] for c in comms_d]
    assert len(set(labels_d)) == 2
    assert labels_d[1] == f"{labels_d[0]} (2)"


@pytest.mark.asyncio
async def test_get_library_graph_enriches_paper_nodes_with_domain_color_and_folder_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify Paper nodes in GET /library/graph include folder_id, folder_name, and domain_color."""
    user_id = uuid4()
    f_id = uuid4()
    doc_with_node_id = uuid4()
    doc_without_node_id = uuid4()
    gnode_id = uuid4()

    user = UserModel(
        id=user_id,
        email="scholar@vnu.edu.vn",
        full_name="Scholar",
        hashed_password="hash",
    )
    folder = FolderModel(id=f_id, user_id=user_id, name="LLMs", color="#8b5cf6")

    doc_with_node = DocumentModel(
        id=doc_with_node_id,
        user_id=user_id,
        folder_id=f_id,
        title="Attention Is All You Need",
        filename="attention.pdf",
        status="completed",
        page_count=15,
        publication_year=2017,
        parsed_metadata={"abstract": "Transformer architecture."},
        content_hash="h1",
        file_size_bytes=1024,
        is_persistent=True,
    )
    doc_without_node = DocumentModel(
        id=doc_without_node_id,
        user_id=user_id,
        folder_id=f_id,
        title="BERT: Pre-training of Deep Bidirectional Transformers",
        filename="bert.pdf",
        status="completed",
        page_count=16,
        publication_year=2018,
        parsed_metadata={"abstract": "Masked language modeling."},
        content_hash="h2",
        file_size_bytes=1024,
        is_persistent=True,
    )
    gnode = GraphNodeModel(
        id=gnode_id,
        user_id=user_id,
        document_id=doc_with_node_id,
        node_type="Paper",
        canonical_name="Attention Is All You Need",
        display_name="Attention Is All You Need",
        description="Transformer architecture.",
        metadata_json={},
    )

    # Route mock DB execute responses by target table/entity in the SQLAlchemy statement
    async def _fake_execute(stmt: object) -> MagicMock:
        stmt_str = str(stmt)
        res = MagicMock()
        if "FROM documents" in stmt_str:
            res.all.return_value = [doc_with_node, doc_without_node]
        elif "FROM folders" in stmt_str:
            res.all.return_value = [
                SimpleNamespace(id=folder.id, name=folder.name, color=folder.color)
            ]
        elif "FROM graph_nodes" in stmt_str:
            res.all.return_value = [gnode]
        elif "FROM graph_edges" in stmt_str:
            res.all.return_value = []
        elif "FROM reference_items" in stmt_str:
            scalars_res = MagicMock()
            scalars_res.all.return_value = []
            res.scalars.return_value = scalars_res
        else:
            res.all.return_value = []
        return res

    mock_db = AsyncMock()
    mock_db.execute.side_effect = _fake_execute

    fake_cache = MagicMock()
    fake_cache.get_cached_graph = AsyncMock(return_value=None)
    fake_cache.set_cached_graph = AsyncMock(return_value=None)
    monkeypatch.setattr(library_ep, "get_graph_cache_service", lambda: fake_cache)

    envelope = await get_library_graph(
        folder_id=None,
        include_subfolders=True,
        include_benchmarks=False,
        current_user=user,
        db=mock_db,
    )

    assert envelope.success is True
    nodes_by_id = {n.id: n for n in envelope.data.nodes}

    # Step A node (backed by GraphNodeModel)
    paper_a = nodes_by_id[str(gnode_id)]
    assert paper_a.type == "Paper"
    assert paper_a.metadata["folder_id"] == str(f_id)
    assert paper_a.metadata["folder_name"] == "LLMs"
    assert paper_a.metadata["domain_color"] == "#8b5cf6"

    # Step B node (document without GraphNodeModel)
    paper_b = nodes_by_id[str(doc_without_node_id)]
    assert paper_b.type == "Paper"
    assert paper_b.metadata["folder_id"] == str(f_id)
    assert paper_b.metadata["folder_name"] == "LLMs"
    assert paper_b.metadata["domain_color"] == "#8b5cf6"
