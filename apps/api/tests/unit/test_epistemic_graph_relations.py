from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from api.db.models.document import DocumentModel
from api.db.models.graph import GraphEdgeModel
from api.db.models.reference import ReferenceItemModel, ReferenceModel
from api.services.document_service import DocumentService
from api.services.graph_rag_service import (
    EpistemicRelationType,
    GraphRAGService,
    classify_epistemic_relation,
)


def test_classify_epistemic_extends():
    ctx = (
        "Building directly upon the self-attention architecture introduced by "
        "Vaswani et al. [1], we extend the model to..."
    )
    rel = classify_epistemic_relation(ctx)
    assert rel == EpistemicRelationType.EXTENDS
    assert rel == "EXTENDS"


def test_classify_epistemic_challenges():
    ctx = (
        "However, contrary to the claims of emergent abilities in Wei et al. [15], "
        "our empirical findings demonstrate that..."
    )
    rel = classify_epistemic_relation(ctx)
    assert rel == EpistemicRelationType.CHALLENGES
    assert rel == "CHALLENGES"


def test_classify_epistemic_solves():
    ctx = (
        "To address the quadratic memory bottleneck identified as a core limitation "
        "in prior Transformer works [3], we introduce..."
    )
    rel = classify_epistemic_relation(ctx)
    assert rel == EpistemicRelationType.SOLVES
    assert rel == "SOLVES"


def test_classify_epistemic_competes():
    ctx = (
        "We benchmark against contemporaneous models and competitive baselines [4], "
        "achieving comparable accuracy with a superior Pareto trade-off."
    )
    rel = classify_epistemic_relation(ctx)
    assert rel == EpistemicRelationType.COMPETES
    assert rel == "COMPETES"


def test_classify_epistemic_fallback_defaults_to_extends():
    ctx_empty = ""
    assert classify_epistemic_relation(ctx_empty) == EpistemicRelationType.EXTENDS

    ctx_generic = "See also reference [10] for related discussion."
    assert classify_epistemic_relation(ctx_generic) == EpistemicRelationType.EXTENDS


def test_graph_edge_model_constraint_includes_epistemic_and_legacy_types():
    """Verify that ck_graph_edges_type includes both legacy and new epistemic edge types."""
    constraint = None
    for arg in GraphEdgeModel.__table_args__:
        if hasattr(arg, "name") and arg.name == "ck_graph_edges_type":
            constraint = arg
            break

    assert constraint is not None, "ck_graph_edges_type constraint must exist on GraphEdgeModel"
    sqltext = str(constraint.sqltext)

    # Legacy types
    for legacy_type in ["PROPOSES", "EVALUATED_ON", "ACHIEVES", "REQUIRES", "CITES"]:
        assert legacy_type in sqltext, (
            f"Legacy edge type {legacy_type} must be in ck_graph_edges_type"
        )

    # Epistemic types
    for epistemic_type in ["EXTENDS", "CHALLENGES", "SOLVES", "COMPETES"]:
        assert epistemic_type in sqltext, (
            f"Epistemic edge type {epistemic_type} must be in ck_graph_edges_type"
        )


def test_reference_model_alias_exists():
    """Verify ReferenceModel is accessible as alias for ReferenceItemModel."""
    assert ReferenceModel is ReferenceItemModel


@pytest.mark.asyncio
async def test_document_service_create_or_update_epistemic_edge():
    """Verify DocumentService produces GraphEdgeModel with epistemic relation types."""
    user_id = uuid4()
    doc_a = DocumentModel(
        id=uuid4(),
        user_id=user_id,
        filename="flash_attn.pdf",
        title="FlashAttention",
        authors=["Tri Dao"],
        publication_year=2022,
    )
    doc_b = DocumentModel(
        id=uuid4(),
        user_id=user_id,
        filename="transformer.pdf",
        title="Attention Is All You Need",
        authors=["Ashish Vaswani"],
        publication_year=2017,
    )
    ref = ReferenceModel(
        id=uuid4(),
        user_id=user_id,
        document_id=doc_a.id,
        ref_index=1,
        raw_text="Vaswani et al. (2017). Attention is all you need.",
        parsed_title="Attention is all you need",
        resolved_document_id=doc_b.id,
    )

    service = DocumentService(storage=MagicMock())
    db = AsyncMock()
    db.add = MagicMock()

    # Mock execute results:
    # 1. _ensure_paper_node for doc_a: returns none -> creates node
    # 2. tgt_doc_stmt: returns doc_b
    # 3. _ensure_paper_node for doc_b: returns none -> creates node
    # 4. edge_stmt: returns none -> creates edge
    res_mock = MagicMock()
    res_mock.scalars.return_value.first.return_value = None
    res_mock.scalar_one_or_none.return_value = doc_b
    db.execute.return_value = res_mock

    ctx = "To address the quadratic memory bottleneck identified in prior Transformer works [1]..."
    edge = await service.create_or_update_epistemic_edge(
        db=db,
        user_id=user_id,
        source_doc=doc_a,
        target_doc_id=doc_b.id,
        ref_item=ref,
        citation_context=ctx,
    )

    assert edge is not None
    assert edge.edge_type == EpistemicRelationType.SOLVES
    assert edge.metadata_json["citation_context"] == ctx
    assert edge.metadata_json["epistemic_type"] == "SOLVES"
    assert db.add.called


@pytest.mark.asyncio
async def test_formula_nodes_filtered_from_primary_graph():
    """Verify GraphRAGService filters out Formula entity nodes from the primary subgraph."""
    service = GraphRAGService()
    db = AsyncMock()
    user_id = uuid4()

    paper_id = uuid4()
    formula_id = uuid4()
    method_id = uuid4()

    # Raw DB response containing a Paper, a Method, and a loose Formula node
    anchors = [
        {
            "id": str(paper_id),
            "node_type": "Paper",
            "canonical_name": "Attention Is All You Need",
            "display_name": "Attention Is All You Need",
            "metadata_json": {"year": 2017},
        }
    ]
    neighbors = [
        {
            "id": str(method_id),
            "node_type": "Method",
            "canonical_name": "Self-Attention",
            "display_name": "Self-Attention",
            "metadata_json": {},
        },
        {
            "id": str(formula_id),
            "node_type": "Formula",
            "canonical_name": "Softmax(QK^T / sqrt(d_k))V",
            "display_name": "Attention Formula",
            "metadata_json": {"latex": r"\text{softmax}\left(\frac{QK^T}{\sqrt{d_k}}\right)V"},
        },
    ]
    edges = [
        {
            "edge_id": str(uuid4()),
            "source_node_id": str(paper_id),
            "target_node_id": str(method_id),
            "edge_type": "PROPOSES",
            "edge_metadata": {},
        },
        {
            "edge_id": str(uuid4()),
            "source_node_id": str(paper_id),
            "target_node_id": str(formula_id),
            "edge_type": "DEFINED_IN",
            "edge_metadata": {},
        },
    ]

    row_mapping = {
        "anchors": anchors,
        "neighbors": neighbors,
        "edges": edges,
        "evidence": [],
    }
    res_mock = MagicMock()
    res_mock.mappings.return_value.first.return_value = row_mapping
    db.execute.return_value = res_mock

    subgraph = await service.retrieve_subgraph(
        db=db,
        user_id=user_id,
        query="attention formula",
    )

    node_types = [n["type"] for n in subgraph["nodes"]]
    assert "Formula" not in node_types, (
        "Loose formula entities must be excluded from subgraph nodes"
    )
    assert "Paper" in node_types
    assert "Method" in node_types

    edge_targets = [e["target"] for e in subgraph["edges"]]
    assert str(formula_id) not in edge_targets, (
        "Edges connecting to formula nodes must be pruned from subgraph edges"
    )


@pytest.mark.asyncio
async def test_document_service_epistemic_edge_self_loop_guard():
    """Verify that create_or_update_epistemic_edge rejects self-loops."""
    service = DocumentService(storage=MagicMock())
    db = AsyncMock()
    user_id = uuid4()
    doc_id = uuid4()

    doc = DocumentModel(id=doc_id, user_id=user_id, title="Same Paper")
    ref = ReferenceModel(id=uuid4(), user_id=user_id, document_id=doc_id, ref_index=1, raw_text="")

    edge = await service.create_or_update_epistemic_edge(
        db=db,
        user_id=user_id,
        source_doc=doc,
        target_doc_id=doc_id,
        ref_item=ref,
    )
    assert edge is None
    assert not db.add.called


@pytest.mark.asyncio
async def test_resolve_document_references_handles_edge_exception_gracefully(caplog):
    """Verify logger formatting when create_or_update_epistemic_edge encounters an error."""
    service = DocumentService(storage=MagicMock())
    db = AsyncMock()
    user_id = uuid4()
    doc_id = uuid4()
    target_id = uuid4()

    doc = DocumentModel(id=doc_id, user_id=user_id, title="Main Paper")
    ref = ReferenceItemModel(
        id=uuid4(),
        user_id=user_id,
        document_id=doc_id,
        ref_index=1,
        raw_text="Test ref",
        resolved_document_id=target_id,
    )

    # Mock doc fetch & ref items
    res_doc = MagicMock()
    res_doc.scalar_one_or_none.return_value = doc

    res_refs = MagicMock()
    res_refs.scalars.return_value.all.return_value = [ref]

    db.execute.side_effect = [res_doc, res_refs]

    # Force create_or_update_epistemic_edge to raise an exception
    service.create_or_update_epistemic_edge = AsyncMock(side_effect=RuntimeError("DB edge error"))

    mock_resolver = AsyncMock()
    resolved_ref_info = MagicMock()
    resolved_ref_info.ref_index = 1
    resolved_ref_info.raw_text = "Test ref"
    resolved_ref_info.title = "Target Paper"
    resolved_ref_info.authors = ["Author A"]
    resolved_ref_info.year = 2020
    resolved_ref_info.doi = None
    resolved_ref_info.arxiv_id = None
    resolved_ref_info.open_access_pdf_url = None
    resolved_ref_info.abstract = None
    resolved_ref_info.citation_count = 0
    resolved_ref_info.sources = []
    resolved_ref_info.landing_url = None
    mock_resolver.resolve_reference.return_value = resolved_ref_info

    # This call should catch RuntimeError and log warning with standard %s formatting without TypeError
    with caplog.at_level("WARNING"):
        result = await service.resolve_document_references(
            document_id=doc_id,
            user_id=user_id,
            db=db,
            resolver=mock_resolver,
        )

    assert result.total_resolved == 1
    assert any(
        "failed_to_create_epistemic_edge: DB edge error" in record.message
        for record in caplog.records
    )
