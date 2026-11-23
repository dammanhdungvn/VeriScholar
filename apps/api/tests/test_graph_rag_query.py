"""Tests for Dual-Level GraphRAG Query Engine (Local, Global, Hybrid & Multi-Tenant Isolation)."""

from uuid import uuid4

import pytest
import pytest_asyncio
from api.db.models.chunk import DocumentChunkModel
from api.db.models.document import DocumentModel
from api.db.models.folder import FolderModel
from api.db.models.graph import (
    FolderCommunitySummaryModel,
    GraphEdgeModel,
    GraphNodeModel,
)
from api.db.models.user import UserModel
from api.services.graph_rag_service import GraphRAGService
from sqlalchemy.ext.asyncio import AsyncSession


def make_unit_vector(dim: int, index: int) -> list[float]:
    """Create a unit vector with 1.0 at index and 0.0 elsewhere."""
    vec = [0.0] * dim
    vec[index] = 1.0
    return vec


class MockEmbeddingService:
    """Mock embedding service returning deterministic vectors."""

    def __init__(self, mapping: dict[str, list[float]] | None = None) -> None:
        self.mapping = mapping or {}
        self.dim = 1536

    async def get_embedding(self, text: str) -> list[float]:
        for k, v in self.mapping.items():
            if k.lower() in text.lower():
                return v
        vec = [0.0] * self.dim
        idx = hash(text) % 500 + 10
        vec[idx] = 1.0
        return vec


@pytest_asyncio.fixture
async def user_a(db_session: AsyncSession) -> UserModel:
    user = UserModel(
        id=uuid4(),
        email=f"scholar_a_{uuid4().hex[:8]}@vnu.edu.vn",
        hashed_password="pw",
        full_name="TS. Học Giả A",
        role="scholar",
        is_active=True,
    )
    db_session.add(user)
    await db_session.flush()
    return user


@pytest_asyncio.fixture
async def user_b(db_session: AsyncSession) -> UserModel:
    user = UserModel(
        id=uuid4(),
        email=f"scholar_b_{uuid4().hex[:8]}@vnu.edu.vn",
        hashed_password="pw",
        full_name="TS. Học Giả B",
        role="scholar",
        is_active=True,
    )
    db_session.add(user)
    await db_session.flush()
    return user


@pytest_asyncio.fixture
async def test_folder(db_session: AsyncSession, user_a: UserModel) -> FolderModel:
    folder = FolderModel(
        id=uuid4(),
        user_id=user_a.id,
        name="NLP Transformers & Attention",
        color="#4F46E5",
        description="Thư mục nghiên cứu kiến trúc chú ý và các mô hình dịch máy",
    )
    db_session.add(folder)
    await db_session.flush()
    return folder


@pytest_asyncio.fixture
async def paper_vaswani(
    db_session: AsyncSession, user_a: UserModel, test_folder: FolderModel
) -> DocumentModel:
    doc = DocumentModel(
        id=uuid4(),
        user_id=user_a.id,
        folder_id=test_folder.id,
        title="Attention Is All You Need",
        filename="vaswani2017.pdf",
        status="ready",
        content_hash=f"hash_vaswani_{uuid4().hex[:6]}",
        file_size_bytes=2048,
        page_count=15,
        chunk_count=10,
        is_starred=True,
        is_persistent=True,
    )
    db_session.add(doc)
    await db_session.flush()
    return doc


@pytest_asyncio.fixture
async def paper_vit(
    db_session: AsyncSession, user_a: UserModel, test_folder: FolderModel
) -> DocumentModel:
    doc = DocumentModel(
        id=uuid4(),
        user_id=user_a.id,
        folder_id=test_folder.id,
        title="An Image is Worth 16x16 Words: Transformers for Image Recognition at Scale",
        filename="dosovitskiy2020.pdf",
        status="ready",
        content_hash=f"hash_vit_{uuid4().hex[:6]}",
        file_size_bytes=4096,
        page_count=22,
        chunk_count=14,
        is_starred=True,
        is_persistent=True,
    )
    db_session.add(doc)
    await db_session.flush()
    return doc


@pytest.mark.asyncio
async def test_local_query_mode_executes_2_step_cte_with_evidence_and_centrality(
    db_session: AsyncSession,
    user_a: UserModel,
    paper_vaswani: DocumentModel,
) -> None:
    """Test Local mode executes 2-step CTE (anchor nodes -> 1-hop edges -> chunks with bbox)."""
    v_query = make_unit_vector(1536, 1)
    v_transformer = make_unit_vector(1536, 1)  # high cosine similarity with query
    v_bleu = make_unit_vector(1536, 2)
    v_wmt = make_unit_vector(1536, 3)

    mock_embeddings = MockEmbeddingService(
        {
            "transformer": v_query,
            "Attention Is All You Need": make_unit_vector(1536, 4),
        }
    )

    # 1. Setup Document Chunks with spatial bounding boxes
    chunk_1 = DocumentChunkModel(
        id=uuid4(),
        user_id=user_a.id,
        document_id=paper_vaswani.id,
        chunk_index=0,
        page_number=3,
        content="The Transformer model relies entirely on self-attention mechanisms without recurrence.",
        bounding_boxes=[[72.0, 100.0, 520.0, 45.0]],
        token_count=18,
    )
    chunk_2 = DocumentChunkModel(
        id=uuid4(),
        user_id=user_a.id,
        document_id=paper_vaswani.id,
        chunk_index=1,
        page_number=8,
        content="On the WMT 2014 English-to-German translation task, the big transformer model achieves BLEU 28.4.",
        bounding_boxes=[[80.0, 240.0, 510.0, 55.0]],
        token_count=22,
    )
    db_session.add_all([chunk_1, chunk_2])
    await db_session.flush()

    # 2. Setup Graph Nodes (Paper, Method, Dataset, MetricResult)
    node_paper = GraphNodeModel(
        id=uuid4(),
        user_id=user_a.id,
        document_id=paper_vaswani.id,
        node_type="Paper",
        canonical_name="attention is all you need",
        display_name="Attention Is All You Need",
        metadata_json={"year": 2017, "citation_key": "vaswani2017"},
        embedding=make_unit_vector(1536, 4),
    )
    node_method = GraphNodeModel(
        id=uuid4(),
        user_id=user_a.id,
        node_type="Method",
        canonical_name="transformer",
        display_name="Transformer",
        metadata_json={"family": "Attention"},
        embedding=v_transformer,
    )
    node_metric = GraphNodeModel(
        id=uuid4(),
        user_id=user_a.id,
        node_type="MetricResult",
        canonical_name="bleu: 28.4",
        display_name="BLEU: 28.4",
        metadata_json={
            "metric_name": "BLEU",
            "value": 28.4,
            "unit": "points",
            "task": "Translation",
            "split": "test",
        },
        embedding=v_bleu,
    )
    node_dataset = GraphNodeModel(
        id=uuid4(),
        user_id=user_a.id,
        node_type="Dataset",
        canonical_name="wmt-2014 en-de",
        display_name="WMT-2014 En-De",
        metadata_json={"domain": "NLP"},
        embedding=v_wmt,
    )
    db_session.add_all([node_paper, node_method, node_metric, node_dataset])
    await db_session.flush()

    # 3. Setup Graph Edges with evidence chunks & page numbers
    edge_proposes = GraphEdgeModel(
        id=uuid4(),
        user_id=user_a.id,
        document_id=paper_vaswani.id,
        source_node_id=node_paper.id,
        target_node_id=node_method.id,
        edge_type="PROPOSES",
        evidence_chunk_id=chunk_1.id,
        page_number=3,
    )
    edge_eval = GraphEdgeModel(
        id=uuid4(),
        user_id=user_a.id,
        document_id=paper_vaswani.id,
        source_node_id=node_method.id,
        target_node_id=node_dataset.id,
        edge_type="EVALUATED_ON",
        evidence_chunk_id=chunk_2.id,
        page_number=8,
    )
    edge_achieves = GraphEdgeModel(
        id=uuid4(),
        user_id=user_a.id,
        document_id=paper_vaswani.id,
        source_node_id=node_method.id,
        target_node_id=node_metric.id,
        edge_type="ACHIEVES",
        evidence_chunk_id=chunk_2.id,
        page_number=8,
    )
    db_session.add_all([edge_proposes, edge_eval, edge_achieves])
    await db_session.flush()

    # 4. Execute query in 'local' mode
    service = GraphRAGService(embedding_service=mock_embeddings)  # type: ignore[arg-type]
    result = await service.query_graph(
        db=db_session,
        user_id=user_a.id,
        query="Kiến trúc Transformer đạt kết quả BLEU như thế nào?",
        mode="local",
        top_k=5,
    )

    # 5. Assertions
    assert result["mode_used"] == "local"
    assert "subgraph" in result
    subgraph = result["subgraph"]
    nodes = subgraph["nodes"]
    edges = subgraph["edges"]
    assert len(nodes) >= 3
    assert len(edges) >= 2

    node_ids = [n["id"] for n in nodes]
    assert str(node_method.id) in node_ids
    assert str(node_metric.id) in node_ids

    # Check degree centrality and roles
    method_entry = next(n for n in nodes if n["id"] == str(node_method.id))
    assert method_entry["role"] == "method_hub"
    assert method_entry["degree_centrality"] >= 2

    metric_entry = next(n for n in nodes if n["id"] == str(node_metric.id))
    assert metric_entry["role"] == "metric"

    # Check evidence chunks with bounding box
    evidence_chunks = result.get("evidence_chunks") or subgraph.get("evidence")
    assert evidence_chunks is not None
    assert len(evidence_chunks) >= 1
    found_chunk_2 = next((c for c in evidence_chunks if c["chunk_id"] == str(chunk_2.id)), None)
    assert found_chunk_2 is not None
    assert found_chunk_2["bbox"] == [[80.0, 240.0, 510.0, 55.0]]
    assert found_chunk_2["page_number"] == 8

    # Check answer synthesis
    assert len(result["answer"]) > 20


@pytest.mark.asyncio
async def test_global_query_mode_scans_folder_summaries_and_hubs(
    db_session: AsyncSession,
    user_a: UserModel,
    test_folder: FolderModel,
    paper_vaswani: DocumentModel,
) -> None:
    """Test Global mode uses folder community summaries and hub nodes to answer macro questions."""
    v_folder = make_unit_vector(1536, 10)
    mock_embeddings = MockEmbeddingService(
        {
            "tổng quan": v_folder,
            "transformer": v_folder,
        }
    )

    # Insert Community Summary
    summary = FolderCommunitySummaryModel(
        id=uuid4(),
        user_id=user_a.id,
        folder_id=test_folder.id,
        summary_text="Các nghiên cứu trong thư mục tập trung khai phá cơ chế Attention không cần hồi quy, đem lại bước nhảy vọt về tốc độ huấn luyện song song và hiệu năng dịch thuật.",
        key_findings=[
            "Cơ chế Multi-Head Attention thay thế hoàn toàn LSTM/GRU",
            "Mở rộng thành công sang bài toán thị giác máy tính qua Vision Transformer",
        ],
        embedding=v_folder,
    )
    # Insert a Method Hub node attached to paper_vaswani in test_folder
    hub_node = GraphNodeModel(
        id=uuid4(),
        user_id=user_a.id,
        document_id=paper_vaswani.id,
        node_type="Method",
        canonical_name="transformer",
        display_name="Transformer",
        metadata_json={"family": "Attention", "aliases": ["Transformer architecture"]},
        embedding=v_folder,
    )
    db_session.add_all([summary, hub_node])
    await db_session.flush()

    service = GraphRAGService(embedding_service=mock_embeddings)  # type: ignore[arg-type]
    result = await service.query_graph(
        db=db_session,
        user_id=user_a.id,
        query="Tổng quan các hướng tiếp cận và xu hướng trong thư mục này?",
        mode="global",
        folder_id=test_folder.id,
        top_k=5,
    )

    assert result["mode_used"] == "global"
    assert "Multi-Head Attention" in result["answer"] or "Attention" in result["answer"]
    assert "subgraph" in result
    hub_ids = [n["id"] for n in result["subgraph"]["nodes"]]
    assert str(hub_node.id) in hub_ids


@pytest.mark.asyncio
async def test_hybrid_query_mode_combines_macro_summary_and_micro_evidence(
    db_session: AsyncSession,
    user_a: UserModel,
    test_folder: FolderModel,
    paper_vaswani: DocumentModel,
) -> None:
    """Test Hybrid mode merges community context and empirical evidence chunks."""
    v_vec = make_unit_vector(1536, 5)
    mock_embeddings = MockEmbeddingService({"transformer": v_vec})

    summary = FolderCommunitySummaryModel(
        id=uuid4(),
        user_id=user_a.id,
        folder_id=test_folder.id,
        summary_text="Chủ đề nghiên cứu chuyển đổi mô hình tuần tự sang kiến trúc tự chú ý.",
        key_findings=["Hiệu năng SOTA trên bài toán dịch máy WMT 2014"],
        embedding=v_vec,
    )
    chunk = DocumentChunkModel(
        id=uuid4(),
        user_id=user_a.id,
        document_id=paper_vaswani.id,
        chunk_index=0,
        page_number=8,
        content="BLEU score of 28.4 on WMT En-De test split.",
        bounding_boxes=[[10.0, 20.0, 200.0, 40.0]],
        token_count=12,
    )
    node_paper = GraphNodeModel(
        id=uuid4(),
        user_id=user_a.id,
        document_id=paper_vaswani.id,
        node_type="Paper",
        canonical_name="attention is all you need",
        display_name="Attention Is All You Need",
        metadata_json={"year": 2017},
        embedding=v_vec,
    )
    node_metric = GraphNodeModel(
        id=uuid4(),
        user_id=user_a.id,
        node_type="MetricResult",
        canonical_name="bleu: 28.4",
        display_name="BLEU: 28.4",
        metadata_json={"metric_name": "BLEU", "value": 28.4},
        embedding=v_vec,
    )
    db_session.add_all([summary, chunk, node_paper, node_metric])
    await db_session.flush()

    edge = GraphEdgeModel(
        id=uuid4(),
        user_id=user_a.id,
        document_id=paper_vaswani.id,
        source_node_id=node_paper.id,
        target_node_id=node_metric.id,
        edge_type="ACHIEVES",
        evidence_chunk_id=chunk.id,
        page_number=8,
    )
    db_session.add(edge)
    await db_session.flush()

    service = GraphRAGService(embedding_service=mock_embeddings)  # type: ignore[arg-type]
    result = await service.query_graph(
        db=db_session,
        user_id=user_a.id,
        query="Transformer BLEU performance",
        mode="hybrid",
        folder_id=test_folder.id,
        top_k=5,
    )

    assert result["mode_used"] == "hybrid"
    assert "28.4" in result["answer"] or "BLEU" in result["answer"]
    assert len(result["subgraph"]["nodes"]) >= 2
    assert len(result["subgraph"]["edges"]) >= 1


@pytest.mark.asyncio
async def test_user_isolation_strictly_enforced_in_query_graph(
    db_session: AsyncSession,
    user_a: UserModel,
    user_b: UserModel,
) -> None:
    """Test user isolation: user_a never receives nodes/edges/chunks belonging to user_b."""
    v_shared = make_unit_vector(1536, 12)
    mock_embeddings = MockEmbeddingService({"secret": v_shared})

    # User B creates secret node and edge
    node_secret_b = GraphNodeModel(
        id=uuid4(),
        user_id=user_b.id,
        node_type="Method",
        canonical_name="secret private algorithm",
        display_name="Secret Algorithm",
        embedding=v_shared,
    )
    db_session.add(node_secret_b)
    await db_session.flush()

    service = GraphRAGService(embedding_service=mock_embeddings)  # type: ignore[arg-type]
    result_a = await service.query_graph(
        db=db_session,
        user_id=user_a.id,
        query="Tell me about secret private algorithm",
        mode="local",
        top_k=5,
    )

    # user_a must see ZERO nodes from user_b
    assert len(result_a["subgraph"]["nodes"]) == 0
    assert len(result_a["subgraph"]["edges"]) == 0
    assert "Secret" not in result_a["answer"]


@pytest.mark.asyncio
async def test_fallback_keyword_query_when_no_embeddings(
    db_session: AsyncSession,
    user_a: UserModel,
    paper_vaswani: DocumentModel,
) -> None:
    """Test keyword fallback in CTE anchor search when embedding_service is None."""
    node_method = GraphNodeModel(
        id=uuid4(),
        user_id=user_a.id,
        node_type="Method",
        canonical_name="transformer",
        display_name="Transformer Architecture",
        metadata_json={"family": "Attention"},
        embedding=None,  # No embedding
    )
    db_session.add(node_method)
    await db_session.flush()

    service = GraphRAGService(embedding_service=None)
    result = await service.query_graph(
        db=db_session,
        user_id=user_a.id,
        query="Transformer",
        mode="local",
        top_k=5,
    )

    assert result["mode_used"] == "local"
    assert len(result["subgraph"]["nodes"]) >= 1
    assert result["subgraph"]["nodes"][0]["name"] == "Transformer Architecture"


@pytest.mark.asyncio
async def test_global_scan_strict_folder_scoping_no_method_dataset_leak(
    db_session: AsyncSession,
    user_a: UserModel,
    test_folder: FolderModel,
) -> None:
    """_execute_global_scan MUST NOT leak Method/Dataset nodes belonging to another folder."""
    # Folder 2: unrelated folder
    folder_2 = FolderModel(
        id=uuid4(),
        user_id=user_a.id,
        name="Computer Vision Folder",
        color="#EF4444",
    )
    doc_cv = DocumentModel(
        id=uuid4(),
        user_id=user_a.id,
        folder_id=folder_2.id,
        title="ResNet Vision",
        filename="resnet.pdf",
        status="ready",
        content_hash=f"hash_resnet_{uuid4().hex[:6]}",
        file_size_bytes=1024,
        is_persistent=True,
    )
    # Node in folder_2 (Method)
    node_method_cv = GraphNodeModel(
        id=uuid4(),
        user_id=user_a.id,
        document_id=doc_cv.id,
        node_type="Method",
        canonical_name="resnet_skip_connection",
        display_name="ResNet Skip Connection",
    )
    # Node in test_folder (Method)
    node_method_nlp = GraphNodeModel(
        id=uuid4(),
        user_id=user_a.id,
        node_type="Method",
        canonical_name="scaled_dot_product_attention",
        display_name="Scaled Dot-Product Attention",
    )
    doc_nlp = DocumentModel(
        id=uuid4(),
        user_id=user_a.id,
        folder_id=test_folder.id,
        title="Transformer NLP",
        filename="trans.pdf",
        status="ready",
        content_hash=f"hash_trans_{uuid4().hex[:6]}",
        file_size_bytes=1024,
        is_persistent=True,
    )
    node_method_nlp.document_id = doc_nlp.id

    # Unattached taxonomy node (document_id=None) must also not leak when folder_id is set
    node_unattached = GraphNodeModel(
        id=uuid4(),
        user_id=user_a.id,
        document_id=None,
        node_type="Dataset",
        canonical_name="unattached_imagenet",
        display_name="Unattached ImageNet",
    )

    db_session.add_all(
        [folder_2, doc_cv, node_method_cv, doc_nlp, node_method_nlp, node_unattached]
    )
    await db_session.flush()

    service = GraphRAGService(embedding_service=None)
    result = await service.query_graph(
        db=db_session,
        user_id=user_a.id,
        query="Attention methods",
        mode="global",
        folder_id=test_folder.id,
        top_k=10,
    )

    hub_names = [n["name"] for n in result["subgraph"]["nodes"]]
    assert "Scaled Dot-Product Attention" in hub_names
    # ResNet Skip Connection from folder_2 and Unattached ImageNet MUST NOT leak!
    assert "ResNet Skip Connection" not in hub_names, (
        "Method from folder_2 leaked into test_folder!"
    )
    assert "Unattached ImageNet" not in hub_names, (
        "Unattached Dataset node leaked into folder-scoped global scan!"
    )


@pytest.mark.asyncio
async def test_2_step_cte_attaches_community_id_and_supports_2_hop(
    db_session: AsyncSession,
    user_a: UserModel,
    paper_vaswani: DocumentModel,
) -> None:
    """Every node in query_graph must include community_id and 2-hop neighbor traversal."""
    n_anchor = GraphNodeModel(
        id=uuid4(),
        user_id=user_a.id,
        document_id=paper_vaswani.id,
        node_type="Paper",
        canonical_name="vaswani_root",
        display_name="Vaswani Root Paper",
    )
    n_hop1 = GraphNodeModel(
        id=uuid4(),
        user_id=user_a.id,
        document_id=paper_vaswani.id,
        node_type="Method",
        canonical_name="self_attention_hop1",
        display_name="Self Attention Hop1",
    )
    n_hop2 = GraphNodeModel(
        id=uuid4(),
        user_id=user_a.id,
        document_id=paper_vaswani.id,
        node_type="Dataset",
        canonical_name="wmt14_dataset_hop2",
        display_name="WMT14 En-De Hop2",
    )
    db_session.add_all([n_anchor, n_hop1, n_hop2])
    await db_session.flush()

    e_hop1 = GraphEdgeModel(
        id=uuid4(),
        user_id=user_a.id,
        document_id=paper_vaswani.id,
        source_node_id=n_anchor.id,
        target_node_id=n_hop1.id,
        edge_type="PROPOSES",
    )
    e_hop2 = GraphEdgeModel(
        id=uuid4(),
        user_id=user_a.id,
        document_id=paper_vaswani.id,
        source_node_id=n_hop1.id,
        target_node_id=n_hop2.id,
        edge_type="EVALUATED_ON",
    )
    db_session.add_all([e_hop1, e_hop2])
    await db_session.flush()

    service = GraphRAGService(embedding_service=None)
    res = await service.query_graph(
        db=db_session,
        user_id=user_a.id,
        query="vaswani_root",
        mode="local",
        top_k=5,
    )

    node_ids = {n["id"] for n in res["subgraph"]["nodes"]}
    # Must retrieve anchor and hop 1
    assert str(n_anchor.id) in node_ids
    assert str(n_hop1.id) in node_ids
    # 2-hop traversal: hop 2 should also be reachable
    assert str(n_hop2.id) in node_ids, "2-hop neighbor was not retrieved"

    # All nodes must have community_id
    for n in res["subgraph"]["nodes"]:
        assert "community_id" in n
        assert isinstance(n["community_id"], int)


@pytest.mark.asyncio
async def test_graph_router_handles_all_5_modes(
    db_session: AsyncSession,
    user_a: UserModel,
) -> None:
    """GraphRAGRouter decomposes query and routes all 5 modes properly."""
    from api.services.graph_rag_router import GraphRAGRouter

    router = GraphRAGRouter(graph_service=None)

    # 1. Classification of query intents
    assert (
        router.classify_query_intent("trích dẫn nền tảng và dòng họ") == "bibliometric_graph_trace"
    )
    assert router.classify_query_intent("khái niệm trang wiki bách khoa") == "wiki_synthesis"
    assert (
        router.classify_query_intent("tổng quan khảo sát toàn cảnh") == "global_thematic_synthesis"
    )
    assert (
        router.classify_query_intent("công thức số liệu bleu thực nghiệm") == "local_entity_lookup"
    )

    # 2. Routing with explicit modes
    for mode in ["local", "global", "hybrid", "wiki"]:
        routed = await router.route_and_query(
            db=db_session,
            user_id=user_a.id,
            query="test query",
            mode=mode,  # type: ignore[arg-type]
        )
        assert routed["mode_used"] == mode

    # Legacy bibliometrics mode routes safely to hybrid without error
    routed_bib = await router.route_and_query(
        db=db_session,
        user_id=user_a.id,
        query="test query",
        mode="bibliometrics",
    )
    assert routed_bib["mode_used"] == "hybrid"


@pytest.mark.asyncio
async def test_query_graph_supports_wiki_and_bibliometrics_fallback(
    db_session: AsyncSession,
    user_a: UserModel,
    paper_vaswani: DocumentModel,
) -> None:
    """query_graph supports wiki mode and routes bibliometrics to hybrid end-to-end."""
    from api.db.models.wiki import WikiPageModel

    # Seed wiki page
    wiki_p = WikiPageModel(
        id=uuid4(),
        user_id=user_a.id,
        slug="transformer-wiki",
        title="Transformer Wiki Architecture",
        markdown_content="# Transformer\n\nKiến trúc Transformer dựa trên Multi-Head Attention.",
        page_type="topic",
        wikilinks=["attention", "feed-forward"],
    )
    db_session.add(wiki_p)
    await db_session.flush()

    service = GraphRAGService(embedding_service=None)

    # Query in wiki mode
    wiki_res = await service.query_graph(
        db=db_session,
        user_id=user_a.id,
        query="Transformer Wiki",
        mode="wiki",
    )
    assert wiki_res["mode_used"] == "wiki"
    assert len(wiki_res["subgraph"]["nodes"]) >= 1
    assert "Transformer" in wiki_res["answer"]

    # Query in bibliometrics mode falls back to hybrid cleanly
    bib_res = await service.query_graph(
        db=db_session,
        user_id=user_a.id,
        query="Citation graph",
        mode="bibliometrics",
    )
    assert bib_res["mode_used"] == "hybrid"
    assert "answer" in bib_res


@pytest.mark.asyncio
async def test_query_graph_model_selector_reasoning_effort_and_byok(
    db_session: AsyncSession,
    user_a: UserModel,
) -> None:
    """Verify GraphRAGService supports model, reasoning_effort, query_write_assist, and BYOK resolution."""
    from unittest.mock import AsyncMock, patch

    from api.core.config import settings
    from api.core.crypto import encrypt_byok_key

    # 1. Setup BYOK key on user_a
    master_key = getattr(settings, "BYOK_ENCRYPTION_KEY", None)
    if master_key:
        user_a.byok_api_key_encrypted = encrypt_byok_key("sk-test-byok-key-999", master_key)
        await db_session.commit()

    service = GraphRAGService(embedding_service=None)

    # 2. Query graph with model override & reasoning effort
    with patch.object(
        service,
        "_call_openai_synthesis",
        new_callable=AsyncMock,
        return_value="Nghiên cứu so sánh Transformer và Attention cho thấy cơ chế tự chú ý giúp xử lý phụ thuộc tầm xa tốt hơn.",
    ):
        res = await service.query_graph(
            db=db_session,
            user_id=user_a.id,
            query="So sánh Transformer và Attention",
            mode="hybrid",
            model="gpt-4o-mini",
            reasoning_effort="high",
        )

    assert res["mode_used"] == "hybrid"
    assert "answer" in res
    assert "reasoning_trace" in res
    assert "[Bước 1" in res["reasoning_trace"]
    assert "gpt-4o-mini" in res["reasoning_trace"]
    assert res["meta"]["model_used"] == "gpt-4o-mini"
    assert res["meta"]["reasoning_effort"] == "high"
    if master_key:
        assert res["meta"]["byok_used"] is True

    # 3. Test query_write_assist method
    with patch.object(
        service,
        "_call_openai_synthesis",
        new_callable=AsyncMock,
        return_value="Cơ chế Attention trong kiến trúc Transformer đã tạo bước đột phá trong xử lý ngôn ngữ tự nhiên.",
    ):
        write_res = await service.query_write_assist(
            db=db_session,
            user_id=user_a.id,
            query="Viết đoạn mở đầu về Attention",
            context_text="Chúng tôi khảo sát kiến trúc Transformer cho dịch máy.",
            model="o3-mini",
            reasoning_effort="medium",
        )
    assert write_res["mode_used"] == "hybrid"
    assert "answer" in write_res
    assert write_res["meta"]["model_used"] == "o3-mini"
    assert write_res["meta"]["reasoning_effort"] == "medium"
    assert "reasoning_trace" in write_res


@pytest.mark.asyncio
async def test_cold_start_out_of_domain_query_returns_empty_in_hybrid_and_local_modes(
    db_session: AsyncSession,
    user_a: UserModel,
    test_folder: FolderModel,
    paper_vaswani: DocumentModel,
) -> None:
    """Out-of-domain Cold-Start query must return 0 nodes/chunks so Tier 2 ArXiv Live triggers cleanly."""
    v_vaswani = make_unit_vector(1536, 1)
    v_cold = make_unit_vector(1536, 99)
    mock_embeddings = MockEmbeddingService(
        {
            "attention": v_vaswani,
            "quantum topological": v_cold,
        }
    )

    doc_code = DocumentModel(
        id=uuid4(),
        user_id=user_a.id,
        folder_id=test_folder.id,
        title="CodeBERT: A Pre-Trained Model for Programming and Natural Languages",
        filename="codebert.pdf",
        status="ready",
        content_hash=f"hash_codebert_{uuid4().hex[:6]}",
        file_size_bytes=1024,
        is_persistent=True,
    )
    db_session.add(doc_code)
    await db_session.flush()

    chunk = DocumentChunkModel(
        id=uuid4(),
        user_id=user_a.id,
        document_id=paper_vaswani.id,
        chunk_index=0,
        page_number=2,
        content="Attention mechanisms allow modeling of dependencies without regard to distance.",
        embedding=v_vaswani,
        token_count=15,
    )
    summary = FolderCommunitySummaryModel(
        id=uuid4(),
        user_id=user_a.id,
        folder_id=test_folder.id,
        summary_text="Transformer attention mechanisms and sequence transduction.",
        key_findings=["Self-attention replaces recurrence"],
        embedding=v_vaswani,
    )
    node_paper = GraphNodeModel(
        id=uuid4(),
        user_id=user_a.id,
        document_id=paper_vaswani.id,
        node_type="Paper",
        canonical_name="attention is all you need",
        display_name="Attention Is All You Need",
        embedding=v_vaswani,
    )
    node_codebert_unembedded = GraphNodeModel(
        id=uuid4(),
        user_id=user_a.id,
        document_id=doc_code.id,
        node_type="Paper",
        canonical_name="codebert",
        display_name="CodeBERT: A Pre-Trained Model for Code",
        embedding=None,
    )
    node_hub = GraphNodeModel(
        id=uuid4(),
        user_id=user_a.id,
        document_id=paper_vaswani.id,
        node_type="Method",
        canonical_name="multi-head attention",
        display_name="Multi-Head Attention",
        embedding=v_vaswani,
    )
    db_session.add_all([chunk, summary, node_paper, node_codebert_unembedded, node_hub])
    await db_session.flush()

    edge = GraphEdgeModel(
        id=uuid4(),
        user_id=user_a.id,
        document_id=paper_vaswani.id,
        source_node_id=node_paper.id,
        target_node_id=node_hub.id,
        edge_type="PROPOSES",
        evidence_chunk_id=chunk.id,
        page_number=2,
    )
    db_session.add(edge)
    await db_session.flush()

    service = GraphRAGService(embedding_service=mock_embeddings)  # type: ignore[arg-type]

    cold_query = (
        "Find papers on Quantum Topological Surface Code Error Decoding 2026 "
        "in my graph or fallback to ArXiv Live."
    )
    hybrid_cold = await service.query_graph(
        db=db_session,
        user_id=user_a.id,
        query=cold_query,
        mode="hybrid",
        synthesize=False,
    )
    assert hybrid_cold["subgraph"]["nodes"] == []
    assert hybrid_cold["subgraph"]["edges"] == []
    assert hybrid_cold["evidence_chunks"] == []

    local_cold = await service.query_graph(
        db=db_session,
        user_id=user_a.id,
        query=cold_query,
        mode="local",
        synthesize=False,
    )
    assert local_cold["subgraph"]["nodes"] == []
    assert local_cold["evidence_chunks"] == []

    writing_cold = await service.retrieve_writing_evidence(
        db=db_session,
        user_id=user_a.id,
        query=cold_query,
        top_k=5,
    )
    assert writing_cold == []

    # Verify in-domain query still retrieves grounded library results
    hybrid_warm = await service.query_graph(
        db=db_session,
        user_id=user_a.id,
        query="Attention",
        mode="hybrid",
        synthesize=False,
    )
    assert len(hybrid_warm["subgraph"]["nodes"]) >= 1
