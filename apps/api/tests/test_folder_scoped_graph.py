"""Tests for Folder Scoping, Recursive Subfolder Inclusion, and Folder Lifecycle Sync.

Asserts:
1. Empty folder GET /api/v1/library/graph?folder_id={empty_id} returns nodes: [], edges: [], total_nodes: 0.
2. Folder A papers + hubs vs Folder B papers + hubs: requesting folder_id=A never returns Folder B papers or hubs.
3. Parent folder with child folder: include_subfolders=true includes child folder papers, include_subfolders=false excludes them.
4. Default include_benchmarks=false excludes Dataset & MetricResult canvas nodes while keeping benchmarks inside Paper.metadata,
   while include_benchmarks=true includes raw Dataset & MetricResult nodes.
5. Cross-folder citation edge does not leak external paper or edge into scoped graph queries.
"""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from api.db.models.document import DocumentModel
from api.db.models.folder import FolderModel
from api.db.models.graph import GraphEdgeModel, GraphNodeModel
from api.db.models.user import UserModel
from api.services.auth_service import AuthService
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession


@pytest_asyncio.fixture
async def current_user(auth_headers: dict[str, str], db_session: AsyncSession) -> UserModel:
    """Resolve UserModel for current test auth session."""
    token = auth_headers["Authorization"].split(" ")[1]
    claims = AuthService.decode_token(token)
    user_id = UUID(claims["sub"])
    user = await db_session.get(UserModel, user_id)
    assert user is not None
    return user


@pytest.mark.asyncio
async def test_empty_folder_graph_returns_empty_response_without_leaks(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """Requirement 1: Empty folder GET /api/v1/library/graph?folder_id={empty_id}

    returns nodes: [], edges: [], total_nodes: 0 (even when user has seeded papers elsewhere).
    """
    # 1. Create a populated folder with a paper
    populated_folder = FolderModel(
        id=uuid4(),
        user_id=current_user.id,
        name="Populated AI Folder",
    )
    doc_pop = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        folder_id=populated_folder.id,
        title="Attention Is All You Need",
        filename="vaswani2017.pdf",
        status="ready",
        content_hash=f"hash_{uuid4().hex[:6]}",
        file_size_bytes=1024,
        is_persistent=True,
    )
    node_pop = GraphNodeModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc_pop.id,
        node_type="Paper",
        canonical_name="attention_is_all_you_need",
        display_name="Attention Is All You Need",
    )

    # 2. Create an empty folder
    empty_folder = FolderModel(
        id=uuid4(),
        user_id=current_user.id,
        name="Empty Research Folder",
    )

    db_session.add_all([populated_folder, doc_pop, node_pop, empty_folder])
    await db_session.commit()

    # Request graph for empty folder
    resp = await async_client.get(
        f"/api/v1/library/graph?folder_id={empty_folder.id}",
        headers=auth_headers,
    )
    assert resp.status_code == 200, resp.text
    payload = resp.json()["data"]

    assert payload["nodes"] == [], "Empty folder graph must have no nodes"
    assert payload["edges"] == [], "Empty folder graph must have no edges"
    assert payload["total_nodes"] == 0
    assert payload["total_edges"] == 0


@pytest.mark.asyncio
async def test_folder_isolation_excludes_other_folders_papers_and_orphan_hubs(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """Requirement 2: Folder A papers + hubs vs Folder B papers + hubs:

    requesting folder_id=A never returns Paper or orphan Method/Formula/Dataset hubs belonging exclusively to Folder B.
    """
    folder_a = FolderModel(id=uuid4(), user_id=current_user.id, name="AI Folder A")
    folder_b = FolderModel(id=uuid4(), user_id=current_user.id, name="Architecture Folder B")

    # Paper & Hub in Folder A
    doc_a = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        folder_id=folder_a.id,
        title="Paper A (Transformers)",
        filename="paper_a.pdf",
        status="ready",
        content_hash=f"hash_a_{uuid4().hex[:6]}",
        file_size_bytes=1024,
        is_persistent=True,
    )
    node_paper_a = GraphNodeModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc_a.id,
        node_type="Paper",
        canonical_name="paper_a",
        display_name="Paper A (Transformers)",
    )
    node_method_a = GraphNodeModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc_a.id,
        node_type="Method",
        canonical_name="multi_head_attention",
        display_name="Multi-Head Attention",
    )
    edge_a = GraphEdgeModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc_a.id,
        source_node_id=node_paper_a.id,
        target_node_id=node_method_a.id,
        edge_type="PROPOSES",
    )

    # Paper & Hubs in Folder B (including an unattached document_id=None hub)
    doc_b = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        folder_id=folder_b.id,
        title="Paper B (Microservices)",
        filename="paper_b.pdf",
        status="ready",
        content_hash=f"hash_b_{uuid4().hex[:6]}",
        file_size_bytes=1024,
        is_persistent=True,
    )
    node_paper_b = GraphNodeModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc_b.id,
        node_type="Paper",
        canonical_name="paper_b",
        display_name="Paper B (Microservices)",
    )
    node_method_b = GraphNodeModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc_b.id,
        node_type="Method",
        canonical_name="service_mesh",
        display_name="Service Mesh",
    )
    # Orphan hub associated with folder B through an edge
    node_formula_b = GraphNodeModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=None,
        node_type="Formula",
        canonical_name="latency_distribution_eq",
        display_name="Latency Distribution Eq",
    )
    edge_b1 = GraphEdgeModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc_b.id,
        source_node_id=node_paper_b.id,
        target_node_id=node_method_b.id,
        edge_type="PROPOSES",
    )
    edge_b2 = GraphEdgeModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc_b.id,
        source_node_id=node_method_b.id,
        target_node_id=node_formula_b.id,
        edge_type="REQUIRES",
    )

    db_session.add_all([folder_a, folder_b, doc_a, doc_b])
    await db_session.flush()

    db_session.add_all([node_paper_a, node_method_a, node_paper_b, node_method_b, node_formula_b])
    await db_session.flush()

    db_session.add_all([edge_a, edge_b1, edge_b2])
    await db_session.commit()

    # Query Graph for Folder A
    resp = await async_client.get(
        f"/api/v1/library/graph?folder_id={folder_a.id}",
        headers=auth_headers,
    )
    assert resp.status_code == 200, resp.text
    nodes = resp.json()["data"]["nodes"]
    node_names = [n["label"] for n in nodes]

    assert "Paper A (Transformers)" in node_names
    assert "Multi-Head Attention" in node_names
    # Folder B nodes must NEVER leak into Folder A!
    assert "Paper B (Microservices)" not in node_names
    assert "Service Mesh" not in node_names
    assert "Latency Distribution Eq" not in node_names


@pytest.mark.asyncio
async def test_subfolder_inclusion_parameter_controls_descendant_papers(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """Requirement 3: Parent folder Systems containing child folder Architecture with doc_arch:

    GET /api/v1/library/graph?folder_id={systems_id}&include_subfolders=true includes doc_arch,
    while include_subfolders=false excludes it.
    """
    systems_folder = FolderModel(id=uuid4(), user_id=current_user.id, name="Systems")
    arch_folder = FolderModel(
        id=uuid4(),
        user_id=current_user.id,
        parent_id=systems_folder.id,
        name="Architecture",
    )

    doc_arch = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        folder_id=arch_folder.id,
        title="Software Architecture Patterns",
        filename="arch_patterns.pdf",
        status="ready",
        content_hash=f"hash_arch_{uuid4().hex[:6]}",
        file_size_bytes=1024,
        is_persistent=True,
    )
    node_arch = GraphNodeModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc_arch.id,
        node_type="Paper",
        canonical_name="software_architecture_patterns",
        display_name="Software Architecture Patterns",
    )

    db_session.add_all([systems_folder, arch_folder, doc_arch, node_arch])
    await db_session.commit()

    # include_subfolders=true should include child doc_arch
    resp_sub = await async_client.get(
        f"/api/v1/library/graph?folder_id={systems_folder.id}&include_subfolders=true",
        headers=auth_headers,
    )
    assert resp_sub.status_code == 200
    labels_sub = [n["label"] for n in resp_sub.json()["data"]["nodes"]]
    assert "Software Architecture Patterns" in labels_sub

    # include_subfolders=false should exclude child doc_arch and return empty since Systems has no direct docs
    resp_nosub = await async_client.get(
        f"/api/v1/library/graph?folder_id={systems_folder.id}&include_subfolders=false",
        headers=auth_headers,
    )
    assert resp_nosub.status_code == 200
    labels_nosub = [n["label"] for n in resp_nosub.json()["data"]["nodes"]]
    assert "Software Architecture Patterns" not in labels_nosub
    assert resp_nosub.json()["data"]["total_nodes"] == 0


@pytest.mark.asyncio
async def test_include_benchmarks_parameter_filters_canvas_nodes_and_attaches_paper_metadata(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """Requirement 4: Default include_benchmarks=false excludes Dataset & MetricResult canvas nodes

    while keeping benchmarks inside Paper.metadata, and include_benchmarks=true includes raw Dataset & MetricResult nodes.
    """
    folder = FolderModel(id=uuid4(), user_id=current_user.id, name="Benchmark Folder")
    doc = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        folder_id=folder.id,
        title="BERT: Pre-training of Deep Bidirectional Transformers",
        filename="bert.pdf",
        status="ready",
        content_hash=f"hash_bert_{uuid4().hex[:6]}",
        file_size_bytes=1024,
        is_persistent=True,
    )
    node_paper = GraphNodeModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc.id,
        node_type="Paper",
        canonical_name="bert",
        display_name="BERT Paper",
        metadata_json={
            "benchmarks": [
                {"dataset": "GLUE", "metric": "Score", "value": 80.5, "unit": "pts"},
            ]
        },
    )
    node_dataset = GraphNodeModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc.id,
        node_type="Dataset",
        canonical_name="glue",
        display_name="GLUE Benchmark",
        metadata_json={},
    )
    node_metric = GraphNodeModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc.id,
        node_type="MetricResult",
        canonical_name="glue_score_80_5",
        display_name="GLUE Score 80.5",
        metadata_json={"dataset": "GLUE", "value": 80.5},
    )
    edge_p_d = GraphEdgeModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc.id,
        source_node_id=node_paper.id,
        target_node_id=node_dataset.id,
        edge_type="EVALUATED_ON",
    )
    edge_p_m = GraphEdgeModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc.id,
        source_node_id=node_paper.id,
        target_node_id=node_metric.id,
        edge_type="ACHIEVES",
    )

    db_session.add_all([folder, doc])
    await db_session.flush()

    db_session.add_all([node_paper, node_dataset, node_metric])
    await db_session.flush()

    db_session.add_all([edge_p_d, edge_p_m])
    await db_session.commit()

    # 1. Default (include_benchmarks=false)
    resp_default = await async_client.get(
        f"/api/v1/library/graph?folder_id={folder.id}",
        headers=auth_headers,
    )
    assert resp_default.status_code == 200
    nodes_default = resp_default.json()["data"]["nodes"]
    types_default = {n["type"] for n in nodes_default}

    assert "Dataset" not in types_default, (
        "Dataset node must be excluded when include_benchmarks=false"
    )
    assert "MetricResult" not in types_default, (
        "MetricResult node must be excluded when include_benchmarks=false"
    )

    paper_node_data = next((n for n in nodes_default if n["type"] == "Paper"), None)
    assert paper_node_data is not None
    assert "benchmarks" in paper_node_data["metadata"]
    assert len(paper_node_data["metadata"]["benchmarks"]) >= 1

    # 2. include_benchmarks=true
    resp_benchmarks = await async_client.get(
        f"/api/v1/library/graph?folder_id={folder.id}&include_benchmarks=true",
        headers=auth_headers,
    )
    assert resp_benchmarks.status_code == 200
    nodes_b = resp_benchmarks.json()["data"]["nodes"]
    types_b = {n["type"] for n in nodes_b}

    assert "Dataset" in types_b, "Dataset node must be present when include_benchmarks=true"
    assert "MetricResult" in types_b, (
        "MetricResult node must be present when include_benchmarks=true"
    )


@pytest.mark.asyncio
async def test_cross_folder_citation_edge_does_not_leak_external_paper_or_edge(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """Requirement 8: Cross-Folder Citation Scoping Leak Prevention.

    When Paper B in Folder B cites Paper A in Folder A, requesting GET /api/v1/library/graph?folder_id=Folder_A
    MUST NOT include Paper B or the cross-folder CITES edge.
    """
    folder_a = FolderModel(id=uuid4(), user_id=current_user.id, name="Folder A Focus")
    folder_b = FolderModel(id=uuid4(), user_id=current_user.id, name="Folder B External")

    doc_a = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        folder_id=folder_a.id,
        title="Internal Paper A",
        filename="paper_a.pdf",
        status="ready",
        content_hash=f"hash_a_{uuid4().hex[:6]}",
        file_size_bytes=1024,
        is_persistent=True,
    )
    doc_b = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        folder_id=folder_b.id,
        title="External Paper B",
        filename="paper_b.pdf",
        status="ready",
        content_hash=f"hash_b_{uuid4().hex[:6]}",
        file_size_bytes=1024,
        is_persistent=True,
    )
    db_session.add_all([folder_a, folder_b, doc_a, doc_b])
    await db_session.flush()

    node_paper_a = GraphNodeModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc_a.id,
        node_type="Paper",
        canonical_name="internal_paper_a",
        display_name="Internal Paper A",
    )
    node_paper_b = GraphNodeModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc_b.id,
        node_type="Paper",
        canonical_name="external_paper_b",
        display_name="External Paper B",
    )
    db_session.add_all([node_paper_a, node_paper_b])
    await db_session.flush()

    # Paper B (in Folder B) cites Paper A (in Folder A). Edge document_id belongs to doc_b.
    edge_cites = GraphEdgeModel(
        id=uuid4(),
        user_id=current_user.id,
        source_node_id=node_paper_b.id,
        target_node_id=node_paper_a.id,
        document_id=doc_b.id,
        edge_type="CITES",
        weight=1.0,
    )
    db_session.add(edge_cites)
    await db_session.commit()

    resp = await async_client.get(
        f"/api/v1/library/graph?folder_id={folder_a.id}",
        headers=auth_headers,
    )
    assert resp.status_code == 200, resp.text
    payload = resp.json()["data"]

    node_ids = {n["id"] for n in payload["nodes"]}
    edge_pairs = {(e["source"], e["target"]) for e in payload["edges"]}

    assert str(node_paper_a.id) in node_ids, "Paper A must be present in Folder A graph"
    assert str(node_paper_b.id) not in node_ids, "Paper B must NOT leak into Folder A graph"
    assert (str(node_paper_b.id), str(node_paper_a.id)) not in edge_pairs, (
        "Cross-folder CITES edge must NOT leak into Folder A"
    )


@pytest.mark.asyncio
async def test_outgoing_cross_folder_citation_edge_does_not_leak_external_paper(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """Requirement 5b: Outgoing CITES edge from Folder A doc to Folder B paper must not leak Paper B."""
    folder_a = FolderModel(id=uuid4(), user_id=current_user.id, name="Folder A Focus Out")
    folder_b = FolderModel(id=uuid4(), user_id=current_user.id, name="Folder B Target Out")

    doc_a = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        folder_id=folder_a.id,
        title="Internal Paper A Out",
        filename="paper_a_out.pdf",
        status="ready",
        content_hash=f"hash_a_out_{uuid4().hex[:6]}",
        file_size_bytes=1024,
        is_persistent=True,
    )
    doc_b = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        folder_id=folder_b.id,
        title="External Paper B Out",
        filename="paper_b_out.pdf",
        status="ready",
        content_hash=f"hash_b_out_{uuid4().hex[:6]}",
        file_size_bytes=1024,
        is_persistent=True,
    )
    db_session.add_all([folder_a, folder_b, doc_a, doc_b])
    await db_session.flush()

    node_paper_a = GraphNodeModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc_a.id,
        node_type="Paper",
        canonical_name="internal_paper_a_out",
        display_name="Internal Paper A Out",
        metadata_json={"folder_id": str(folder_a.id)},
    )
    node_paper_b = GraphNodeModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc_b.id,
        node_type="Paper",
        canonical_name="external_paper_b_out",
        display_name="External Paper B Out",
        metadata_json={"folder_id": str(folder_b.id)},
    )
    node_method_a = GraphNodeModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc_a.id,
        node_type="Method",
        canonical_name="internal_method_a",
        display_name="Internal Method A",
    )
    db_session.add_all([node_paper_a, node_paper_b, node_method_a])
    await db_session.flush()

    edge_cites_out = GraphEdgeModel(
        id=uuid4(),
        user_id=current_user.id,
        source_node_id=node_paper_a.id,
        target_node_id=node_paper_b.id,
        document_id=doc_a.id,
        edge_type="CITES",
        weight=1.0,
    )
    edge_method = GraphEdgeModel(
        id=uuid4(),
        user_id=current_user.id,
        source_node_id=node_paper_a.id,
        target_node_id=node_method_a.id,
        document_id=doc_a.id,
        edge_type="PROPOSES",
        weight=1.0,
    )
    db_session.add_all([edge_cites_out, edge_method])
    await db_session.commit()

    resp = await async_client.get(
        f"/api/v1/library/graph?folder_id={folder_a.id}",
        headers=auth_headers,
    )
    assert resp.status_code == 200, resp.text
    payload = resp.json()["data"]

    node_ids = {n["id"] for n in payload["nodes"]}
    edge_pairs = {(e["source"], e["target"]) for e in payload["edges"]}

    assert str(node_paper_a.id) in node_ids
    assert str(node_method_a.id) in node_ids
    assert str(node_paper_b.id) not in node_ids, (
        "External Folder B paper referenced by Folder A CITES edge must NOT leak!"
    )
    assert (str(node_paper_a.id), str(node_paper_b.id)) not in edge_pairs, (
        "Outgoing cross-folder CITES edge must NOT leak into Folder A!"
    )
