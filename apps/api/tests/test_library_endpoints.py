"""Integration and contract tests for Library Endpoints, GraphRAG Queries,
Bibliometrics, Star-toggle, and Cycle Detection.
"""

from __future__ import annotations

from uuid import uuid4

import pytest
import pytest_asyncio
from api.db.models.document import DocumentModel
from api.db.models.folder import FolderModel
from api.db.models.user import UserModel
from api.services.auth_service import AuthService
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession


@pytest_asyncio.fixture
async def current_user(auth_headers: dict[str, str], db_session: AsyncSession) -> UserModel:
    token = auth_headers["Authorization"].split(" ")[1]
    claims = AuthService.decode_token(token)
    user_id = claims["sub"]
    user = await db_session.get(UserModel, user_id)
    assert user is not None
    return user


# ==============================================================================
# 1. POST /api/v1/library/graph:query & /api/v1/library/graph-query
# ==============================================================================


@pytest.mark.asyncio
@pytest.mark.parametrize("route", ["/api/v1/library/graph:query", "/api/v1/library/graph-query"])
async def test_library_graph_query_valid_modes(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    route: str,
) -> None:
    for mode in ["hybrid", "local", "global"]:
        res = await async_client.post(
            route,
            headers=auth_headers,
            json={
                "query": f"Kiến trúc Transformer trong chế độ {mode}",
                "mode": mode,
                "top_k": 5,
            },
        )
        assert res.status_code == 200, res.text
        data = res.json()
        payload = data.get("data", data)
        assert "subgraph" in payload or "subgraph" in data
        assert "answer" in payload or "answer" in data
        assert "meta" in payload or "meta" in data
        subgraph = payload.get("subgraph") or data.get("subgraph")
        assert "nodes" in subgraph
        assert "edges" in subgraph


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "invalid_query",
    ["", "  ", "ab"],
)
async def test_library_graph_query_invalid_query_length_min(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    invalid_query: str,
) -> None:
    res = await async_client.post(
        "/api/v1/library/graph:query",
        headers=auth_headers,
        json={"query": invalid_query, "mode": "hybrid", "top_k": 5},
    )
    assert res.status_code == 400
    body = res.json()
    err_code = body.get("error", {}).get("code") or body.get("detail", {}).get("code")
    assert err_code == "INVALID_SYNTHESIS_QUERY"


@pytest.mark.asyncio
async def test_library_graph_query_invalid_query_length_max(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    too_long = "x" * 1001
    res = await async_client.post(
        "/api/v1/library/graph:query",
        headers=auth_headers,
        json={"query": too_long, "mode": "hybrid", "top_k": 5},
    )
    assert res.status_code == 400
    body = res.json()
    err_code = body.get("error", {}).get("code") or body.get("detail", {}).get("code")
    assert err_code == "INVALID_SYNTHESIS_QUERY"


@pytest.mark.asyncio
@pytest.mark.parametrize("invalid_top_k", [0, -1, 51, 100])
async def test_library_graph_query_invalid_top_k(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    invalid_top_k: int,
) -> None:
    res = await async_client.post(
        "/api/v1/library/graph:query",
        headers=auth_headers,
        json={
            "query": "Các mô hình Vision Transformer hiệu quả nhất",
            "mode": "hybrid",
            "top_k": invalid_top_k,
        },
    )
    assert res.status_code == 400
    body = res.json()
    err_code = body.get("error", {}).get("code") or body.get("detail", {}).get("code")
    assert err_code == "INVALID_TOP_K"


@pytest.mark.asyncio
async def test_library_graph_query_folder_not_found(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    fake_folder_id = uuid4()
    res = await async_client.post(
        "/api/v1/library/graph:query",
        headers=auth_headers,
        json={
            "query": "Các mô hình Vision Transformer hiệu quả nhất",
            "mode": "hybrid",
            "folder_id": str(fake_folder_id),
            "top_k": 5,
        },
    )
    assert res.status_code == 404
    body = res.json()
    err_code = body.get("error", {}).get("code") or body.get("detail", {}).get("code")
    assert err_code == "FOLDER_NOT_FOUND"


# ==============================================================================
# 2. GET /api/v1/folders/{id}/bibliometrics
# ==============================================================================


@pytest.mark.asyncio
async def test_get_folder_bibliometrics_success(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    # Create folder for user
    folder = FolderModel(
        id=uuid4(),
        user_id=current_user.id,
        name="Computer Vision Folder",
        color="#3B82F6",
    )
    db_session.add(folder)
    await db_session.commit()

    res = await async_client.get(
        f"/api/v1/folders/{folder.id}/bibliometrics",
        headers=auth_headers,
    )
    assert res.status_code == 200, res.text
    body = res.json()
    payload = body.get("data", body)
    assert str(payload.get("folder_id") or body.get("folder_id")) == str(folder.id)
    assert "prior_works" in payload or "prior_works" in body
    assert "derivative_works" in payload or "derivative_works" in body
    assert "coupling_edges" in payload or "coupling_edges" in body


@pytest.mark.asyncio
async def test_get_folder_bibliometrics_not_found(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    fake_folder_id = uuid4()
    res = await async_client.get(
        f"/api/v1/folders/{fake_folder_id}/bibliometrics",
        headers=auth_headers,
    )
    assert res.status_code == 404
    body = res.json()
    err_code = body.get("error", {}).get("code") or body.get("detail", {}).get("code")
    assert err_code == "FOLDER_NOT_FOUND"


# ==============================================================================
# 3. POST /api/v1/documents/{id}:toggle-star
# ==============================================================================


@pytest.mark.asyncio
async def test_toggle_star_document_lifecycle(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    # 1. Create unstarred document
    doc = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        filename="test_paper.pdf",
        title="Attention Is All You Need",
        content_hash="hash_test_paper_star_01",
        file_size_bytes=2048,
        status="ready",
        access_status="open_access_pdf",
        is_starred=False,
        is_persistent=False,
    )
    folder = FolderModel(
        id=uuid4(),
        user_id=current_user.id,
        name="NLP Folder",
        color="#10B981",
    )
    db_session.add_all([doc, folder])
    await db_session.commit()

    # 2. Toggle Star ON
    res_on = await async_client.post(
        f"/api/v1/documents/{doc.id}:toggle-star",
        headers=auth_headers,
        json={"folder_id": str(folder.id)},
    )
    assert res_on.status_code == 200, res_on.text
    data_on = res_on.json()
    payload_on = data_on.get("data", data_on)
    assert payload_on.get("is_starred") is True or data_on.get("is_starred") is True
    assert (
        payload_on.get("graph_extraction_status") == "queued"
        or data_on.get("graph_extraction_status") == "queued"
    )

    # Verify db state updated
    await db_session.refresh(doc)
    assert doc.is_starred is True
    assert doc.folder_id == folder.id

    # 3. Toggle Star OFF
    res_off = await async_client.post(
        f"/api/v1/documents/{doc.id}:toggle-star",
        headers=auth_headers,
        json={},
    )
    assert res_off.status_code == 200, res_off.text
    data_off = res_off.json()
    payload_off = data_off.get("data", data_off)
    assert payload_off.get("is_starred") is False or data_off.get("is_starred") is False
    assert (
        payload_off.get("graph_extraction_status") == "pruned"
        or data_off.get("graph_extraction_status") == "pruned"
    )

    # Verify db state updated: is_starred is False, but is_persistent remains True (paper not deleted/evicted from library)
    await db_session.refresh(doc)
    assert doc.is_starred is False
    assert doc.is_persistent is True

    # 4. Direct library document (is_persistent=True, is_starred=False): toggle star ON and OFF
    doc_direct = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        filename="direct_lib_paper.pdf",
        title="Direct Library Paper",
        content_hash="hash_direct_lib_01",
        file_size_bytes=4096,
        status="ready",
        access_status="open_access_pdf",
        is_starred=False,
        is_persistent=True,
    )
    db_session.add(doc_direct)
    await db_session.commit()

    # Toggle Star ON on direct library paper
    res_direct_on = await async_client.post(
        f"/api/v1/documents/{doc_direct.id}:toggle-star",
        headers=auth_headers,
        json={},
    )
    assert res_direct_on.status_code == 200
    await db_session.refresh(doc_direct)
    assert doc_direct.is_starred is True
    assert doc_direct.is_persistent is True

    # Toggle Star OFF on direct library paper
    res_direct_off = await async_client.post(
        f"/api/v1/documents/{doc_direct.id}:toggle-star",
        headers=auth_headers,
        json={},
    )
    assert res_direct_off.status_code == 200
    await db_session.refresh(doc_direct)
    assert doc_direct.is_starred is False
    assert doc_direct.is_persistent is True


@pytest.mark.asyncio
async def test_toggle_star_document_not_found(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    fake_doc_id = uuid4()
    res = await async_client.post(
        f"/api/v1/documents/{fake_doc_id}:toggle-star",
        headers=auth_headers,
        json={},
    )
    assert res.status_code == 404
    body = res.json()
    err_code = body.get("error", {}).get("code") or body.get("detail", {}).get("code")
    assert err_code == "DOCUMENT_NOT_FOUND"


# ==============================================================================
# 4. PATCH /api/v1/folders/{id} Cycle Detection
# ==============================================================================


@pytest.mark.asyncio
async def test_update_folder_cyclic_hierarchy_rejected(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    # Create folder hierarchy: Parent (A) -> Child (B) -> Grandchild (C)
    folder_a = FolderModel(id=uuid4(), user_id=current_user.id, name="A", parent_id=None)
    folder_b = FolderModel(id=uuid4(), user_id=current_user.id, name="B", parent_id=folder_a.id)
    folder_c = FolderModel(id=uuid4(), user_id=current_user.id, name="C", parent_id=folder_b.id)
    db_session.add_all([folder_a, folder_b, folder_c])
    await db_session.commit()

    # Attempt 1: Move A into itself
    res_self = await async_client.patch(
        f"/api/v1/folders/{folder_a.id}",
        headers=auth_headers,
        json={"parent_id": str(folder_a.id)},
    )
    assert res_self.status_code == 400
    body_self = res_self.json()
    code_self = body_self.get("error", {}).get("code") or body_self.get("detail", {}).get("code")
    assert code_self == "CYCLIC_FOLDER_HIERARCHY"

    # Attempt 2: Move A into its descendant C
    res_descendant = await async_client.patch(
        f"/api/v1/folders/{folder_a.id}",
        headers=auth_headers,
        json={"parent_id": str(folder_c.id)},
    )
    assert res_descendant.status_code == 400
    body_desc = res_descendant.json()
    code_desc = body_desc.get("error", {}).get("code") or body_desc.get("detail", {}).get("code")
    assert code_desc == "CYCLIC_FOLDER_HIERARCHY"


@pytest.mark.asyncio
async def test_upload_duplicate_document_inherits_persistence(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    # 1. Upload first time
    files = {"file": ("attention.pdf", b"%PDF-1.4 minimal test duplicate body", "application/pdf")}
    res1 = await async_client.post("/api/v1/documents", headers=auth_headers, files=files)
    assert res1.status_code in (200, 201, 202)
    doc1_id = res1.json()["data"]["id"]

    # Star / save to library
    star_res = await async_client.post(
        f"/api/v1/documents/{doc1_id}:star",
        headers=auth_headers,
        json={"toggle": True},
    )
    assert star_res.status_code == 200

    # 2. Upload same content second time
    files2 = {
        "file": (
            "attention_duplicate.pdf",
            b"%PDF-1.4 minimal test duplicate body",
            "application/pdf",
        )
    }
    res2 = await async_client.post("/api/v1/documents", headers=auth_headers, files=files2)
    assert res2.status_code in (200, 201, 202)
    doc2_data = res2.json()["data"]

    # Unique document record sharing underlying CAS blob, inheriting is_persistent=True!
    assert doc2_data["id"] != doc1_id
    assert doc2_data["is_persistent"] is True


@pytest.mark.asyncio
async def test_direct_upload_without_session_marks_is_persistent_true(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    files = {
        "file": (
            "direct_library_paper.pdf",
            b"%PDF-1.4 direct library upload test body",
            "application/pdf",
        )
    }
    res = await async_client.post("/api/v1/documents", headers=auth_headers, files=files)
    assert res.status_code in (200, 201, 202)
    doc_data = res.json()["data"]
    # Direct upload from /library without session_id must be persistent!
    assert doc_data["is_persistent"] is True


@pytest.mark.asyncio
async def test_get_library_graph_empty_and_with_documents(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    # 1. Fetch graph when no persistent documents exist for a new user
    res_empty = await async_client.get("/api/v1/library/graph", headers=auth_headers)
    assert res_empty.status_code == 200
    empty_data = res_empty.json()["data"]
    assert "nodes" in empty_data
    assert "edges" in empty_data
    assert "communities" in empty_data
    assert isinstance(empty_data["communities"], list)
    assert empty_data["communities"] == []

    # 2. Upload two persistent documents
    files1 = {
        "file": (
            "graph_paper_1.pdf",
            b"%PDF-1.4 graph paper one contents",
            "application/pdf",
        )
    }
    res1 = await async_client.post("/api/v1/documents", headers=auth_headers, files=files1)
    assert res1.status_code in (200, 201, 202)
    doc1_id = res1.json()["data"]["id"]

    files2 = {
        "file": (
            "graph_paper_2.pdf",
            b"%PDF-1.4 graph paper two contents",
            "application/pdf",
        )
    }
    res2 = await async_client.post("/api/v1/documents", headers=auth_headers, files=files2)
    assert res2.status_code in (200, 201, 202)
    doc2_id = res2.json()["data"]["id"]

    # 3. Fetch graph again - should contain Paper nodes for both documents
    res_graph = await async_client.get("/api/v1/library/graph", headers=auth_headers)
    assert res_graph.status_code == 200
    graph_data = res_graph.json()["data"]
    node_ids = [n["id"] for n in graph_data["nodes"]]
    assert doc1_id in node_ids
    assert doc2_id in node_ids
    assert graph_data["total_nodes"] >= 2

    assert "communities" in graph_data
    assert isinstance(graph_data["communities"], list)
    assert len(graph_data["communities"]) >= 1
    for comm in graph_data["communities"]:
        assert "id" in comm
        assert "label" in comm
        assert "paper_count" in comm
        assert "node_ids" in comm

    for node in graph_data["nodes"]:
        assert "community_id" in node
        assert "community_label" in node
        assert "citation_count" in node
        assert "metadata" in node
        assert "publication_year" in node["metadata"]
        assert "abstract" in node["metadata"]
        assert "filename" in node["metadata"]


@pytest.mark.asyncio
async def test_get_library_graph_citation_counts_and_communities(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    from api.db.models.reference import ReferenceItemModel

    # Create two persistent documents in DB
    doc_a = DocumentModel(
        user_id=current_user.id,
        filename="bert_paper.pdf",
        title="BERT: Pre-training of Deep Bidirectional Transformers",
        publication_year=2018,
        parsed_metadata={"abstract": "We introduce BERT, a language representation model."},
        content_hash="hash_bert_" + uuid4().hex,
        file_size_bytes=1024,
        is_persistent=True,
        status="completed",
        stage="completed",
        progress=100,
    )
    doc_b = DocumentModel(
        user_id=current_user.id,
        filename="attention_paper.pdf",
        title="Attention Is All You Need",
        publication_year=2017,
        parsed_metadata={
            "abstract": "The dominant sequence transduction models are based on RNNs."
        },
        content_hash="hash_attn_" + uuid4().hex,
        file_size_bytes=1024,
        is_persistent=True,
        status="completed",
        stage="completed",
        progress=100,
    )
    db_session.add_all([doc_a, doc_b])
    await db_session.flush()

    # doc_a CITES doc_b via ReferenceItemModel
    ref = ReferenceItemModel(
        user_id=current_user.id,
        document_id=doc_a.id,
        ref_index=1,
        raw_text="Vaswani et al. Attention is all you need.",
        parsed_title="Attention Is All You Need",
        resolved_document_id=doc_b.id,
    )
    db_session.add(ref)
    await db_session.commit()

    res = await async_client.get("/api/v1/library/graph", headers=auth_headers)
    assert res.status_code == 200
    data = res.json()["data"]

    assert "communities" in data
    assert len(data["communities"]) >= 1

    nodes_by_id = {n["id"]: n for n in data["nodes"]}
    assert str(doc_a.id) in nodes_by_id
    assert str(doc_b.id) in nodes_by_id

    # doc_b is cited by doc_a, so citation_count >= 1
    node_b = nodes_by_id[str(doc_b.id)]
    assert node_b["citation_count"] >= 1
    assert node_b["metadata"]["publication_year"] == 2017
    assert "sequence transduction" in node_b["metadata"]["abstract"]

    node_a = nodes_by_id[str(doc_a.id)]
    assert node_a["metadata"]["publication_year"] == 2018
    assert "language representation" in node_a["metadata"]["abstract"]
    assert node_a["community_id"] is not None
    assert node_b["community_id"] is not None


# ==============================================================================
# 5. GET /api/v1/documents with folder_id pagination filter
# ==============================================================================


@pytest.mark.asyncio
async def test_list_documents_with_folder_id_filters_correctly(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    # 1. Create folders
    folder_target = FolderModel(
        id=uuid4(),
        user_id=current_user.id,
        name="Target Folder",
        color="#3B82F6",
    )
    folder_other = FolderModel(
        id=uuid4(),
        user_id=current_user.id,
        name="Other Folder",
        color="#EF4444",
    )
    db_session.add_all([folder_target, folder_other])
    await db_session.flush()

    # 2. Create documents: 2 in target folder, 1 in other folder, 1 unassigned
    doc_in_target_1 = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        filename="folder_doc_1.pdf",
        title="Folder Paper 1",
        content_hash="hash_folder_doc_1_" + uuid4().hex,
        file_size_bytes=1024,
        is_persistent=True,
        folder_id=folder_target.id,
        status="completed",
    )
    doc_in_target_2 = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        filename="folder_doc_2.pdf",
        title="Folder Paper 2",
        content_hash="hash_folder_doc_2_" + uuid4().hex,
        file_size_bytes=1024,
        is_persistent=True,
        folder_id=folder_target.id,
        status="completed",
    )
    doc_in_other = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        filename="other_doc.pdf",
        title="Other Paper",
        content_hash="hash_other_doc_" + uuid4().hex,
        file_size_bytes=1024,
        is_persistent=True,
        folder_id=folder_other.id,
        status="completed",
    )
    doc_unassigned = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        filename="unassigned_doc.pdf",
        title="Unassigned Paper",
        content_hash="hash_unassigned_doc_" + uuid4().hex,
        file_size_bytes=1024,
        is_persistent=True,
        folder_id=None,
        status="completed",
    )
    db_session.add_all([doc_in_target_1, doc_in_target_2, doc_in_other, doc_unassigned])
    await db_session.commit()

    # Query /api/v1/documents with folder_id
    res = await async_client.get(
        f"/api/v1/documents?folder_id={folder_target.id}&page=1&per_page=10",
        headers=auth_headers,
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["meta"]["total"] == 2
    assert body["meta"]["page"] == 1
    assert len(body["data"]) == 2
    returned_ids = {doc["id"] for doc in body["data"]}
    assert str(doc_in_target_1.id) in returned_ids
    assert str(doc_in_target_2.id) in returned_ids
    assert str(doc_in_other.id) not in returned_ids
    assert str(doc_unassigned.id) not in returned_ids


@pytest.mark.asyncio
async def test_get_library_graph_deduplicates_duplicate_paper_nodes(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """Verify that multiple GraphNodeModel entries for the same paper are merged to a single canonical node and edges are remapped."""
    from api.db.models.graph import GraphEdgeModel, GraphNodeModel

    # 1. Create two persistent documents
    doc_transformer = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        filename="Attention Is All You Need.pdf",
        title="Attention Is All You Need",
        content_hash="hash_transformer_" + uuid4().hex,
        file_size_bytes=1024,
        is_persistent=True,
        status="completed",
        publication_year=2017,
        parsed_metadata={"abstract": "Transformer model based on attention."},
    )
    doc_bert = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        filename="BERT.pdf",
        title="BERT: Pre-training",
        content_hash="hash_bert_" + uuid4().hex,
        file_size_bytes=1024,
        is_persistent=True,
        status="completed",
        publication_year=2018,
        parsed_metadata={"abstract": "Bidirectional encoder representations."},
    )
    db_session.add_all([doc_transformer, doc_bert])

    # 2. Primary GraphNode for Transformer (has document_id)
    node_trans_primary = GraphNodeModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc_transformer.id,
        canonical_name="Attention Is All You Need",
        display_name="Attention Is All You Need",
        node_type="Paper",
        metadata_json={"source": "seed"},
    )
    # 3. Ghost duplicate GraphNode for Transformer (document_id is None, created from citation extraction)
    node_trans_ghost = GraphNodeModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=None,
        canonical_name="attention is all you need",
        display_name="Attention Is All You Need",
        node_type="Paper",
        metadata_json={"source": "reference_extraction"},
    )
    # 4. Primary GraphNode for BERT
    node_bert_primary = GraphNodeModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc_bert.id,
        canonical_name="BERT: Pre-training",
        display_name="BERT: Pre-training",
        node_type="Paper",
        metadata_json={"source": "seed"},
    )
    db_session.add_all([node_trans_primary, node_trans_ghost, node_bert_primary])
    await db_session.flush()

    # 5. Citation edge: BERT cites the ghost node (not the primary node)
    edge_citation = GraphEdgeModel(
        id=uuid4(),
        user_id=current_user.id,
        source_node_id=node_bert_primary.id,
        target_node_id=node_trans_ghost.id,
        edge_type="CITES",
        weight=1.0,
    )
    db_session.add(edge_citation)
    await db_session.commit()

    # 6. Fetch graph via API
    res = await async_client.get("/api/v1/library/graph", headers=auth_headers)
    assert res.status_code == 200
    data = res.json()["data"]

    # Deduplication assertions:
    paper_nodes = [n for n in data["nodes"] if n["type"] == "Paper"]
    paper_labels = [n["label"] for n in paper_nodes]

    # Exactly 2 distinct paper labels, zero duplicates
    assert len(paper_nodes) == 2
    assert "Attention Is All You Need" in paper_labels
    assert "BERT: Pre-training" in paper_labels

    # Primary node was preserved, ghost node was removed
    paper_ids = {n["id"] for n in paper_nodes}
    assert str(node_trans_primary.id) in paper_ids
    assert str(node_trans_ghost.id) not in paper_ids

    # Citation edge was remapped from ghost node to primary node
    assert len(data["edges"]) == 1
    edge = data["edges"][0]
    assert edge["source"] == str(node_bert_primary.id)
    assert edge["target"] == str(node_trans_primary.id)
    assert edge["relation"] == "CITES"
