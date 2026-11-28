"""Tests for 7-domain classifier fixes, 100-paper arXiv corpus expansion, and graph/node indexing."""

from __future__ import annotations

import inspect
import re
import sys
from pathlib import Path
from uuid import uuid4

import fitz
import pytest
from api.db.models.document import DocumentModel
from api.db.models.folder import FolderModel
from api.db.models.graph import GraphNodeModel
from api.db.models.user import UserModel
from api.services.folder_service import CANONICAL_DOMAIN_FOLDERS, classify_paper_domain
from api.services.graph_extraction_service import GraphExtractionService
from core.services.graph_extractor import (
    ExtractedEntity,
    ExtractedFormula,
    ExtractedGraphPayload,
    ExtractedRelation,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _make_valid_scholarly_pdf(paper_title: str, topic_seed: str) -> bytes:
    doc = fitz.open()
    doc.set_metadata({"title": paper_title})
    for idx in range(1, 4):
        page = doc.new_page()
        page.insert_text(
            (72, 72),
            f"{paper_title} — Section {idx}\n"
            + f"This scholarly study investigates {topic_seed} with reproducible benchmarks. " * 24,
        )
    return doc.tobytes()


def test_classify_paper_domain_distributed_systems_swe_and_folder_hint() -> None:
    """Distributed Systems and SWE landmarks classify accurately and prefer_folder_hint is honored."""
    distributed_titles = [
        "Ray: A Distributed Framework for Emerging AI Applications",
        "Alpa: Automating Inter- and Intra-Operator Parallelism for Distributed Deep Learning",
        "Horovod: fast and easy distributed deep learning in TensorFlow",
        "Orca: A Distributed Serving System for Transformer-Based Generative Models",
        "Taming Throughput-Latency Tradeoff in LLM Inference with Sarathi-Serve",
        "DistServe: Disaggregating Prefill and Decoding for Goodput-optimized Large Language Model Serving",
        "GPipe: Efficient Training of Giant Neural Networks using Pipeline Parallelism",
        "FlexGen: High-Throughput Generative Inference of Large Language Models with a Single GPU",
    ]
    for title in distributed_titles:
        assert classify_paper_domain(title) == "Distributed Systems", (
            f"Expected 'Distributed Systems' for {title!r}, got {classify_paper_domain(title)!r}"
        )

    swe_titles = [
        "SWE-agent: Agent-Computer Interfaces Enable Automated Software Engineering",
        "AutoCodeRover: Autonomous Program Improvement",
        "DeepSeek-Coder: When the Large Language Model Meets Programming",
        "Magicoder: Empowering Code Generation with OSS-Instruct",
        "WizardCoder: Empowering Code Large Language Models with Evol-Instruct",
    ]
    for title in swe_titles:
        assert classify_paper_domain(title) == "Software Engineering", (
            f"Expected 'Software Engineering' for {title!r}, got {classify_paper_domain(title)!r}"
        )

    # Curated folder hint override when prefer_folder_hint=True
    sig = inspect.signature(classify_paper_domain)
    assert "prefer_folder_hint" in sig.parameters
    assert (
        classify_paper_domain(
            "Attention Is All You Need",
            current_folder_name="Distributed Systems",
            prefer_folder_hint=True,
        )
        == "Distributed Systems"
    )
    assert (
        classify_paper_domain(
            "Attention Is All You Need",
            current_folder_name="Distributed Systems",
            prefer_folder_hint=False,
        )
        == "LLMs"
    )


def test_curated_arxiv_landmarks_expanded_across_all_7_domains() -> None:
    """CURATED_ARXIV_LANDMARKS has >= 90 unique valid arXiv IDs with >= 14 per domain."""
    from apps.api.scripts import ingest_landmark_arxiv_papers as script_mod

    catalog = script_mod.CURATED_ARXIV_LANDMARKS
    assert len(catalog) >= 90, f"Expected >= 90 entries, got {len(catalog)}"

    arxiv_re = re.compile(r"^[0-9]{4}\.[0-9]{4,5}(?:v[0-9]+)?$")
    seen_ids: set[str] = set()
    domain_counts: dict[str, int] = {entry["name"]: 0 for entry in CANONICAL_DOMAIN_FOLDERS}

    for entry in catalog:
        aid = entry["arxiv_id"].strip()
        assert arxiv_re.match(aid), f"Invalid arXiv ID format: {aid!r}"
        assert aid not in seen_ids, f"Duplicate arXiv ID in catalog: {aid!r}"
        seen_ids.add(aid)

        assert entry["title"].strip()
        domain = entry["domain_hint"].strip()
        assert domain in domain_counts, f"Non-canonical domain_hint: {domain!r}"
        domain_counts[domain] += 1

    for domain, count in domain_counts.items():
        assert count >= 14, f"Domain {domain!r} only has {count} entries (< 14)"


@pytest.mark.asyncio
async def test_ingest_balances_across_7_folders_with_backup_on_failure(
    db_session: AsyncSession,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Balanced quota ingestion reaches target_total across all 7 folders even if one arXiv ID fails."""
    from apps.api.scripts import ingest_landmark_arxiv_papers as script_mod

    empty_papers = tmp_path / "empty_papers"
    empty_papers.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(script_mod, "DATA_PAPERS_DIR", empty_papers)

    # 3 entries per domain (21 total); 1 entry in Distributed Systems fails -> backup fills quota=2
    balanced_catalog: list[dict[str, str]] = []
    for idx, entry in enumerate(CANONICAL_DOMAIN_FOLDERS):
        domain = entry["name"]
        for k in range(3):
            balanced_catalog.append(
                {
                    "arxiv_id": f"240{idx}.0000{k}",
                    "title": f"{domain} Landmark Paper {k}",
                    "domain_hint": domain,
                }
            )
    monkeypatch.setattr(script_mod, "CURATED_ARXIV_LANDMARKS", balanced_catalog)

    async def mock_fetcher(arxiv_id: str) -> bytes | None:
        if arxiv_id == "2405.00000":
            return None
        return _make_valid_scholarly_pdf(f"Paper {arxiv_id}", f"domain research {arxiv_id}")

    user = UserModel(
        id=uuid4(),
        email=f"balance.{uuid4().hex[:8]}@vnu.edu.vn",
        full_name="Balanced Scholar",
        hashed_password="hashed-password",
    )
    db_session.add(user)
    await db_session.commit()

    report = await script_mod.recover_and_ingest_for_user(
        db_session,
        user.id,
        blobs_dir=tmp_path / "blobs",
        execute=True,
        download_arxiv=True,
        fetcher=mock_fetcher,
        target_total=14,
    )
    assert report["ingested_arxiv"] == 14
    assert report["failed_arxiv"] == 1

    folders = list(
        (await db_session.execute(select(FolderModel).where(FolderModel.user_id == user.id)))
        .scalars()
        .all()
    )
    folder_name_by_id = {f.id: f.name for f in folders}
    docs = list(
        (
            await db_session.execute(
                select(DocumentModel).where(
                    DocumentModel.user_id == user.id,
                    DocumentModel.is_persistent.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(docs) == 14
    counts_per_folder: dict[str, int] = {entry["name"]: 0 for entry in CANONICAL_DOMAIN_FOLDERS}
    for doc in docs:
        assert doc.folder_id is not None
        counts_per_folder[folder_name_by_id[doc.folder_id]] += 1
    assert all(cnt == 2 for cnt in counts_per_folder.values()), counts_per_folder


def test_multisection_sampling_covers_intro_middle_and_late_sections() -> None:
    """GraphExtractionService multi-section sampling extracts beyond the first 12k chars."""
    intro = "INTRO_ANCHOR: " + ("A" * 10000)
    middle = "\n\nMETHOD_ANCHOR: " + ("B" * 10000)
    results = "\n\nRESULTS_ANCHOR: " + ("C" * 10000)
    full_text = intro + middle + results

    sampled = GraphExtractionService.sample_multisection_text(full_text, max_chars=18000)
    assert len(sampled) <= 18500
    assert "INTRO_ANCHOR" in sampled
    assert "METHOD_ANCHOR" in sampled
    assert "RESULTS_ANCHOR" in sampled


@pytest.mark.asyncio
async def test_ingest_paper_graph_populates_embeddings_on_all_created_and_matched_nodes(
    db_session: AsyncSession,
) -> None:
    """ingest_paper_graph populates embedding on regular, dynamic REQUIRES/BOTTLENECK, and Paper nodes."""
    user = UserModel(
        id=uuid4(),
        email=f"gembed.{uuid4().hex[:8]}@vnu.edu.vn",
        full_name="Graph Embed Scholar",
        hashed_password="hashed-password",
    )
    db_session.add(user)
    await db_session.flush()

    doc = DocumentModel(
        id=uuid4(),
        user_id=user.id,
        filename="attention.pdf",
        title="Attention Is All You Need",
        content_hash=f"hash_{uuid4().hex[:8]}",
        file_size_bytes=1024,
        status="completed",
        is_persistent=True,
    )
    db_session.add(doc)
    await db_session.flush()

    # Pre-existing Paper node with embedding=None (as created by _ensure_paper_graph_node)
    paper_node = GraphNodeModel(
        id=uuid4(),
        user_id=user.id,
        document_id=doc.id,
        node_type="Paper",
        canonical_name="attention is all you need",
        display_name="Attention Is All You Need",
        embedding=None,
    )
    db_session.add(paper_node)
    await db_session.flush()

    class DeterministicEmbedder:
        async def get_embedding(self, text: str) -> list[float]:
            val = (sum(ord(ch) for ch in text) % 97 + 1) / 100.0
            return [val] + [0.0] * 1535

    payload = ExtractedGraphPayload(
        entities=[
            ExtractedEntity(type="Paper", name="Attention Is All You Need", page_number=1),
            ExtractedEntity(type="Method", name="Transformer", page_number=2),
        ],
        relations=[
            ExtractedRelation(
                source_name="Attention Is All You Need",
                target_name="Transformer",
                type="PROPOSES",
                page_number=2,
            ),
        ],
        formulas=[
            ExtractedFormula(
                name="Scaled Dot-Product Attention",
                latex=r"\text{softmax}(QK^T / \sqrt{d_k})V",
                bottleneck_solved="Recurrent Sequential Bottleneck",
                prerequisite_names=["Matrix Multiplication"],
                page_number=4,
            )
        ],
        concepts=[],
    )

    svc = GraphExtractionService(embedding_service=DeterministicEmbedder())  # type: ignore[arg-type]
    await svc.ingest_paper_graph(db_session, user.id, doc.id, payload)

    nodes = list(
        (await db_session.execute(select(GraphNodeModel).where(GraphNodeModel.user_id == user.id)))
        .scalars()
        .all()
    )
    assert len(nodes) >= 5
    for node in nodes:
        assert node.embedding is not None, (
            f"Node {node.display_name!r} ({node.node_type}) missing embedding"
        )
