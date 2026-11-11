"""Integration tests for Provenance Formula & Concept Extraction and Landmark Formula DAG Seeding.

Verifies:
1. Landmark seeder produces Formula nodes with latex, variables, and prerequisites, alongside
   preserving the canonical 4-entity types (Paper, Method, Dataset, MetricResult).
2. Provenance edges (DERIVES_FROM, REQUIRES, DEFINED_IN, SOLVES_BOTTLENECK) link landmark formulas.
3. Structured 'paper' and 'formula' Wiki pages in wiki_pages with prerequisite_slugs,
   derivative_slugs, formulas, and benchmarks inside yaml_metadata.
4. Core extractor and GraphExtractionService support Formula and Concept extraction,
   handling zero-equation Systems/Architecture concepts gracefully, and summarizing
   benchmarks + formulas into Paper node metadata.
5. Seeding is completely idempotent without unique constraint violations.
"""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from api.db.models.document import DocumentModel
from api.db.models.graph import GraphEdgeModel, GraphNodeModel
from api.db.models.user import UserModel
from api.db.models.wiki import WikiPageModel
from api.services.graph_extraction_service import GraphExtractionService
from api.services.landmark_papers_seeder import seed_landmark_papers_for_user
from core.services.graph_extractor import (
    ExtractedConcept,
    ExtractedEntity,
    ExtractedFormula,
    ExtractedGraphPayload,
    ExtractedRelation,
)
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession


@pytest_asyncio.fixture
async def test_user(db_session: AsyncSession) -> UserModel:
    user = UserModel(
        id=uuid4(),
        email=f"formula.seeder.{uuid4().hex[:8]}@vnu.edu.vn",
        hashed_password="fake_hashed_pw",
        full_name="TS. Formula Provenance",
        role="scholar",
        is_active=True,
    )
    db_session.add(user)
    await db_session.flush()
    return user


@pytest.mark.asyncio
async def test_seeder_creates_formula_nodes_and_preserves_4_entities(
    db_session: AsyncSession, test_user: UserModel
) -> None:
    """Assertion 1: Seeder creates Formula nodes with latex and variables while preserving 4 entities."""
    count = await seed_landmark_papers_for_user(db_session, test_user.id)
    assert count >= 10

    # Query all node types for the user
    stmt = (
        select(GraphNodeModel.node_type, func.count(GraphNodeModel.id))
        .where(GraphNodeModel.user_id == test_user.id)
        .group_by(GraphNodeModel.node_type)
    )
    res = await db_session.execute(stmt)
    node_type_counts = dict(res.all())

    # Preserves canonical 4 entity types
    assert "Paper" in node_type_counts
    assert "Method" in node_type_counts
    assert "Dataset" in node_type_counts
    assert "MetricResult" in node_type_counts

    # Creates Formula and Concept nodes
    assert "Formula" in node_type_counts
    assert node_type_counts["Formula"] >= 4

    # Fetch specific landmark formulas and check latex + variables
    required_formula_names = [
        "Scaled Dot-Product Attention Formula",
        "Bahdanau Additive Attention Formula",
        "LoRA Low-Rank Adaptation Formula",
        "DPO Implicit Reward Loss",
    ]

    for fname in required_formula_names:
        f_stmt = select(GraphNodeModel).where(
            GraphNodeModel.user_id == test_user.id,
            GraphNodeModel.node_type == "Formula",
            GraphNodeModel.display_name == fname,
        )
        f_res = await db_session.execute(f_stmt)
        node = f_res.scalar_one_or_none()
        assert node is not None, f"Formula node '{fname}' not found in seeded graph"
        meta = node.metadata_json or {}
        assert "latex" in meta, f"Formula '{fname}' missing 'latex' in metadata_json"
        assert len(meta["latex"]) > 5, f"Formula '{fname}' latex is empty"
        assert "variables" in meta, f"Formula '{fname}' missing 'variables' in metadata_json"
        assert isinstance(meta["variables"], (dict, list)), (
            f"Formula '{fname}' variables must be dict or list"
        )


@pytest.mark.asyncio
async def test_seeder_creates_provenance_dag_edges(
    db_session: AsyncSession, test_user: UserModel
) -> None:
    """Assertion 2: Seeder creates provenance edges DERIVES_FROM, REQUIRES, DEFINED_IN, SOLVES_BOTTLENECK."""
    await seed_landmark_papers_for_user(db_session, test_user.id)

    # Edge type counts
    stmt = (
        select(GraphEdgeModel.edge_type, func.count(GraphEdgeModel.id))
        .where(GraphEdgeModel.user_id == test_user.id)
        .group_by(GraphEdgeModel.edge_type)
    )
    res = await db_session.execute(stmt)
    edge_type_counts = dict(res.all())

    assert "DERIVES_FROM" in edge_type_counts
    assert "REQUIRES" in edge_type_counts
    assert "DEFINED_IN" in edge_type_counts
    assert "SOLVES_BOTTLENECK" in edge_type_counts

    # Helper to resolve node id by display_name
    async def get_node_id(name: str) -> UUID:
        s = select(GraphNodeModel.id).where(
            GraphNodeModel.user_id == test_user.id,
            GraphNodeModel.display_name == name,
        )
        r = await db_session.execute(s)
        nid = r.scalar_one_or_none()
        assert nid is not None, f"Node '{name}' not found"
        return nid

    sdpa_id = await get_node_id("Scaled Dot-Product Attention Formula")
    bahdanau_id = await get_node_id("Bahdanau Additive Attention Formula")
    lora_id = await get_node_id("LoRA Low-Rank Adaptation Formula")
    dpo_id = await get_node_id("DPO Implicit Reward Loss")

    # 1. Scaled Dot-Product Attention REQUIRES Bahdanau Additive Attention
    req_stmt = select(GraphEdgeModel).where(
        GraphEdgeModel.user_id == test_user.id,
        GraphEdgeModel.source_node_id == sdpa_id,
        GraphEdgeModel.target_node_id == bahdanau_id,
        GraphEdgeModel.edge_type == "REQUIRES",
    )
    req_edge = (await db_session.execute(req_stmt)).scalar_one_or_none()
    assert req_edge is not None, "Missing REQUIRES edge: SDPA -> Bahdanau"

    # 2. LoRA DERIVES_FROM Scaled Dot-Product Attention
    lora_deriv_stmt = select(GraphEdgeModel).where(
        GraphEdgeModel.user_id == test_user.id,
        GraphEdgeModel.source_node_id == lora_id,
        GraphEdgeModel.target_node_id == sdpa_id,
        GraphEdgeModel.edge_type == "DERIVES_FROM",
    )
    lora_edge = (await db_session.execute(lora_deriv_stmt)).scalar_one_or_none()
    assert lora_edge is not None, "Missing DERIVES_FROM edge: LoRA -> SDPA"

    # 3. DPO DEFINED_IN Direct Preference Optimization paper or method
    dpo_defined_stmt = select(GraphEdgeModel).where(
        GraphEdgeModel.user_id == test_user.id,
        GraphEdgeModel.source_node_id == dpo_id,
        GraphEdgeModel.edge_type == "DEFINED_IN",
    )
    dpo_edge = (await db_session.execute(dpo_defined_stmt)).first()
    assert dpo_edge is not None, "Missing DEFINED_IN edge for DPO"

    # 4. Solves bottleneck edge exists from a formula
    solves_stmt = select(GraphEdgeModel).where(
        GraphEdgeModel.user_id == test_user.id,
        GraphEdgeModel.edge_type == "SOLVES_BOTTLENECK",
    )
    solves_edge = (await db_session.execute(solves_stmt)).first()
    assert solves_edge is not None, "Missing SOLVES_BOTTLENECK edge in graph"


@pytest.mark.asyncio
async def test_seeder_creates_paper_and_formula_wiki_pages_with_metadata(
    db_session: AsyncSession, test_user: UserModel
) -> None:
    """Assertion 3: Seeds structured 'paper' and 'formula' Wiki pages with DAG metadata."""
    await seed_landmark_papers_for_user(db_session, test_user.id)

    # Query wiki pages for user
    stmt = select(WikiPageModel).where(WikiPageModel.user_id == test_user.id)
    res = await db_session.execute(stmt)
    pages = res.scalars().all()
    assert len(pages) >= 15

    types = {p.page_type for p in pages}
    assert "paper" in types, "Missing 'paper' page_type in seeded wiki pages"
    assert "formula" in types, "Missing 'formula' page_type in seeded wiki pages"

    # Verify paper wiki page has structured metadata
    paper_pages = [p for p in pages if p.page_type == "paper"]
    assert len(paper_pages) >= 1
    sample_paper = paper_pages[0]
    meta = sample_paper.yaml_metadata
    assert "prerequisite_slugs" in meta, f"Missing prerequisite_slugs in {sample_paper.slug}"
    assert "derivative_slugs" in meta, f"Missing derivative_slugs in {sample_paper.slug}"
    assert "formulas" in meta, f"Missing formulas in {sample_paper.slug}"
    assert "benchmarks" in meta, f"Missing benchmarks in {sample_paper.slug}"

    # Verify formula wiki page has structured metadata
    formula_pages = [p for p in pages if p.page_type == "formula"]
    assert len(formula_pages) >= 1
    sample_formula = formula_pages[0]
    f_meta = sample_formula.yaml_metadata
    assert "prerequisite_slugs" in f_meta, f"Missing prerequisite_slugs in {sample_formula.slug}"
    assert "derivative_slugs" in f_meta, f"Missing derivative_slugs in {sample_formula.slug}"

    # Verify idempotency: re-seeding updates safely without constraint errors
    second_count = await seed_landmark_papers_for_user(db_session, test_user.id)
    assert second_count >= 10

    res_second = await db_session.execute(stmt)
    pages_second = res_second.scalars().all()
    assert len(pages_second) == len(pages)


@pytest.mark.asyncio
async def test_paper_node_metadata_includes_benchmarks_and_formulas_summary(
    db_session: AsyncSession, test_user: UserModel
) -> None:
    """Assertion 3b: Paper nodes have structured benchmarks and formulas in metadata_json."""
    await seed_landmark_papers_for_user(db_session, test_user.id)

    stmt = select(GraphNodeModel).where(
        GraphNodeModel.user_id == test_user.id,
        GraphNodeModel.node_type == "Paper",
        GraphNodeModel.display_name == "Attention Is All You Need",
    )
    res = await db_session.execute(stmt)
    paper_node = res.scalar_one_or_none()
    assert paper_node is not None

    meta = paper_node.metadata_json or {}
    assert "benchmarks" in meta, "Paper node missing benchmarks in metadata_json"
    assert isinstance(meta["benchmarks"], list)
    assert len(meta["benchmarks"]) >= 1
    b0 = meta["benchmarks"][0]
    assert "dataset" in b0
    assert "metric" in b0 or "metric_name" in b0
    assert "value" in b0

    assert "formulas" in meta, "Paper node missing formulas summary in metadata_json"
    assert isinstance(meta["formulas"], list)
    assert len(meta["formulas"]) >= 1


@pytest.mark.asyncio
async def test_graph_extractor_handles_formulas_and_non_math_concepts(
    db_session: AsyncSession, test_user: UserModel
) -> None:
    """Assertion 4: Core extractor models and rule fallback handle formulas and non-math concepts."""
    # 1. Pydantic model validation with formulas and concepts
    payload = ExtractedGraphPayload(
        entities=[
            ExtractedEntity(type="Paper", name="Raft Distributed Consensus", page_number=1),
            ExtractedEntity(
                type="Concept",
                name="Replicated State Machine",
                description="Fault-tolerant consensus abstraction",
                page_number=2,
            ),
        ],
        formulas=[
            ExtractedFormula(
                name="Raft Term Election Condition",
                latex=r"\text{votedFor} \in \{\text{candidateId}, \text{null}\} \land \text{term} \ge \text{currentTerm}",
                variables={"candidateId": "Candidate identifier", "term": "Election term"},
                bottleneck_solved="Split-brain consensus deadlock",
                prerequisite_names=["Paxos Consensus Condition"],
                page_number=3,
            )
        ],
        concepts=[
            ExtractedConcept(
                name="Leader Lease Heartbeat",
                description="Periodic heartbeat mechanism preventing unwarranted election timeouts",
                page_number=4,
            )
        ],
        relations=[
            ExtractedRelation(
                source_name="Raft Distributed Consensus",
                target_name="Replicated State Machine",
                type="PROPOSES",
                page_number=2,
            ),
            ExtractedRelation(
                source_name="Raft Term Election Condition",
                target_name="Split-brain consensus deadlock",
                type="SOLVES_BOTTLENECK",
                page_number=3,
            ),
        ],
    )
    assert len(payload.formulas) == 1
    assert len(payload.concepts) == 1
    assert payload.formulas[0].name == "Raft Term Election Condition"
    assert payload.concepts[0].name == "Leader Lease Heartbeat"

    # 2. Rule fallback parser on text without any math equations (Distributed Systems / Architecture)
    doc = DocumentModel(
        id=uuid4(),
        user_id=test_user.id,
        title="Distributed Systems Paper",
        filename="distributed.pdf",
        status="ready",
        content_hash=f"hash_dist_{uuid4().hex[:6]}",
        file_size_bytes=1024,
        page_count=5,
        chunk_count=2,
        is_starred=True,
    )
    db_session.add(doc)
    await db_session.flush()

    service = GraphExtractionService()
    non_math_text = """
    Paper: Distributed Systems Paper
    Concept: Raft Leader Election
    Concept: Split-Brain Prevention
    Raft Leader Election SOLVES_BOTTLENECK Split-Brain Prevention (p.3)
    """
    parsed = service._fallback_rule_based_parser(non_math_text)
    assert any(e.type == "Concept" for e in parsed.entities)
    assert any(r.type == "SOLVES_BOTTLENECK" for r in parsed.relations)

    # 3. Ingesting through GraphExtractionService preserves Concept and Formula hubs
    ingest_res = await service.ingest_paper_graph(
        db=db_session,
        user_id=test_user.id,
        document_id=doc.id,
        payload=payload,
    )
    assert ingest_res["nodes_created"] >= 3

    # Verify Concept node exists in DB
    c_stmt = select(GraphNodeModel).where(
        GraphNodeModel.user_id == test_user.id,
        GraphNodeModel.node_type == "Concept",
        GraphNodeModel.canonical_name == "replicated state machine",
    )
    c_node = (await db_session.execute(c_stmt)).scalar_one_or_none()
    assert c_node is not None

    # Verify Formula node exists in DB
    f_stmt = select(GraphNodeModel).where(
        GraphNodeModel.user_id == test_user.id,
        GraphNodeModel.node_type == "Formula",
        GraphNodeModel.display_name == "Raft Term Election Condition",
    )
    f_node = (await db_session.execute(f_stmt)).scalar_one_or_none()
    assert f_node is not None
    assert "latex" in f_node.metadata_json
