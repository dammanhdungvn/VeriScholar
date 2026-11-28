"""Tier-1 deterministic autotests for the 6 Modular 4-AI Golden Suites & Human QC Catalog."""

from __future__ import annotations

import csv
import json
import os
import shutil
import sys
from pathlib import Path
from uuid import uuid4

import httpx
import openai
import pytest
from api.db.models.chunk import DocumentChunkModel
from api.db.models.document import DocumentModel
from api.db.models.draft import DraftModel
from api.db.models.folder import FolderModel
from api.db.models.graph import GraphNodeModel
from api.db.models.session import ResearchSessionModel, SessionThreadModel
from api.db.models.user import UserModel
from api.services.ai_tracing_service import (
    QC_ERROR_CATEGORIES,
    QC_STAGE_1_LOAD_MEMORY,
    QC_STAGE_2_NORMALIZE_QUESTION,
    QC_STAGE_3_RETRIEVE_EVIDENCE,
    QC_STAGE_4_GENERATE_ANSWER,
    QC_STAGE_5_VERIFY_AND_SAVE,
    AITracingService,
    classify_ai_pipeline_error,
    finalize_qc_trace_verdict,
)
from api.services.clsi_latex_compiler import CLSILatexCompiler
from api.services.conversation_memory_service import ConversationMemoryService, TurnPair
from api.services.graph_rag_service import GraphRAGService, _build_cross_vocab_alias_regex
from api.services.session_chat_service import SessionChatService
from sqlalchemy.ext.asyncio import AsyncSession

APPS_API_DIR = Path(__file__).resolve().parents[2]
EVALS_DIR = APPS_API_DIR / "evals"
if str(APPS_API_DIR) not in sys.path:
    sys.path.insert(0, str(APPS_API_DIR))

from evals.dataset_loader import (  # noqa: E402
    ALLOWED_GPT6_MODELS,
    GoldenEvalCase,
    GoldenMultiTurnChain,
    GoldenSuitePack,
    export_qc_catalog,
    load_golden_suites,
)

HAS_LATEXMK = shutil.which("latexmk") is not None
requires_latexmk = pytest.mark.skipif(not HAS_LATEXMK, reason="latexmk not installed on system")


class _FakeOtelSpan:
    def __init__(self) -> None:
        self.attributes: dict[str, object] = {}

    def is_recording(self) -> bool:
        return True

    def set_attribute(self, key: str, value: object) -> None:
        self.attributes[key] = value


class _FakeRawSpan:
    def __init__(self, trace_id: str = "trace-tier1-qc-001") -> None:
        self.trace_id = trace_id
        self._otel_span = _FakeOtelSpan()
        self.updates: list[dict[str, object]] = []
        self.scores: list[dict[str, object]] = []

    def update(self, **kwargs: object) -> None:
        self.updates.append(kwargs)

    def score(self, **kwargs: object) -> None:
        self.scores.append(kwargs)

    def score_trace(self, **kwargs: object) -> None:
        self.scores.append(kwargs)


class _FakeContextManager:
    def __init__(self, raw_span: _FakeRawSpan) -> None:
        self._raw_span = raw_span

    def __enter__(self) -> _FakeRawSpan:
        return self._raw_span

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> bool:
        return False


class _FakeLangfuseClient:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []
        self.spans: list[_FakeRawSpan] = []

    def start_as_current_observation(self, **kwargs: object) -> _FakeContextManager:
        self.calls.append(kwargs)
        span = _FakeRawSpan(trace_id=f"trace-tier1-{len(self.spans) + 1:03d}")
        self.spans.append(span)
        return _FakeContextManager(span)

    def get_current_trace_id(self) -> str:
        return "trace-tier1-qc-001"


def _unit_vec(dim: int, idx: int, scale: float = 1.0) -> list[float]:
    v = [0.0] * dim
    v[idx] = scale
    return v


class _DeterministicEmbedder:
    def __init__(self, mapping: dict[str, list[float]]) -> None:
        self.mapping = mapping
        self.dim = 1536

    async def get_embedding(self, text: str) -> list[float]:
        low = (text or "").lower()
        for k, vec in self.mapping.items():
            if k.lower() in low:
                return vec
        return _unit_vec(self.dim, 999)


def test_load_golden_suites_and_schema_contracts() -> None:
    """Validate all 6 JSON suites, counts, IDs, models, curated arXiv IDs, and key coverage."""
    pack = load_golden_suites("all")
    assert isinstance(pack, GoldenSuitePack)
    assert len(pack.cases) >= 66
    assert len(pack.memory_chains) == 4
    assert pack.total_checkpoints >= 90

    # Unique IDs across all cases and all 36 memory turn checkpoints
    all_ids = pack.all_checkpoint_ids
    assert len(all_ids) == len(set(all_ids)), "Duplicate case or checkpoint ID detected"

    # Model compliance: strictly GPT-6 models only
    for case in pack.cases:
        assert isinstance(case, GoldenEvalCase)
        assert case.model in ALLOWED_GPT6_MODELS, f"Invalid model {case.model} in {case.id}"
        if case.expected_qc_error_category:
            assert case.expected_qc_error_category in QC_ERROR_CATEGORIES
    for chain in pack.memory_chains:
        assert isinstance(chain, GoldenMultiTurnChain)
        assert chain.model in ALLOWED_GPT6_MODELS

    # Curated arXiv IDs grounding check against ingest_landmark_arxiv_papers.py
    from scripts.ingest_landmark_arxiv_papers import CURATED_ARXIV_LANDMARKS

    curated_ids = {entry["arxiv_id"] for entry in CURATED_ARXIV_LANDMARKS}
    for case in pack.cases:
        for aid in case.arxiv_ids:
            assert aid in curated_ids, f"Case {case.id} references non-curated arXiv ID {aid}"
    for chain in pack.memory_chains:
        for aid in chain.arxiv_ids:
            assert aid in curated_ids, f"Chain {chain.id} references non-curated arXiv ID {aid}"

    # Suite-specific required coverage
    case_ids = {c.id for c in pack.cases}
    for prefix in (
        "READ-1P-",
        "READ-3P-",
        "READ-5P-",
        "READ-CONFLICT-SUBSET-",
        "READ-SCOPE-",
        "READ-ABSTAIN-",
        "READ-BILINGUAL-",
        "NOTES-CORRECT-",
        "NOTES-DUAL-",
        "NOTES-SYNTH-",
        "NOTES-REVISE-",
        "NOTES-DETACHED-",
        "GRAPH-NEEDLE-100P-",
        "GRAPH-ALIAS-GLOBAL-100P-",
        "GRAPH-MULTIHOP-",
        "GRAPH-ISO-",
        "GRAPH-FORMULA-",
        "GRAPH-ABSTAIN-",
        "WRITE-HEAL-",
        "WRITE-CONSIST-",
        "WRITE-CITE-",
        "WRITE-MULTI-",
        "WRITE-ABSTAIN-",
    ):
        assert any(cid.startswith(prefix) for cid in case_ids), f"Missing suite cases {prefix}*"

    # All READ-5P cases must attach exactly 5 distinct papers
    read_5p_cases = [c for c in pack.cases if c.id.startswith("READ-5P-")]
    assert len(read_5p_cases) >= 3
    for c in read_5p_cases:
        assert len(set(c.arxiv_ids)) == 5, f"{c.id} must have 5 unique arxiv_ids"

    # Memory chains: 4 x 9 turns = 36 checkpoints, Turn 5 overwrite, Turn 6 compaction, Turns 7-9 retention
    workspaces = {c.workspace for c in pack.memory_chains}
    assert workspaces == {"reading", "notes", "graph", "writing"}
    for chain in pack.memory_chains:
        assert [t.turn_number for t in chain.turns] == list(range(1, 10))
        assert chain.turns[0].phase == "initial_constraints"
        assert chain.turns[0].expected_memory_mode == "first_turn"
        assert chain.turns[4].phase == "constraint_overwrite"
        assert chain.turns[5].phase == "long_term_compaction"
        for t in chain.turns[6:]:
            assert t.phase == "long_term_retention"
            assert t.expected_memory_mode == "short_and_long_term"
            assert t.expected_long_term_digest_used is True

    # QC Fault Probes coverage (all 11 required categories)
    qc_cases = pack.by_suite("qc_faults")
    qc_cats = {c.expected_qc_error_category for c in qc_cases}
    required_qc_cats = {
        "AUTH_API_KEY_INVALID_OR_EXPIRED",
        "BILLING_QUOTA_EXHAUSTED",
        "RATE_LIMIT_TRANSIENT",
        "UPSTREAM_TIMEOUT_OR_NETWORK",
        "CONTEXT_OR_MODEL_INVALID",
        "HALLUCINATION_OR_UNGROUNDED",
        "CITATION_MISMATCH_OR_FABRICATED",
        "EMPTY_EVIDENCE_RETRIEVAL",
        "FOLDER_ISOLATION_LEAK",
        "LATEX_COMPILE_ERROR",
        "MEMORY_LOST_ACROSS_TURNS",
    }
    assert required_qc_cats.issubset(qc_cats)

    # Suite filtering and invalid suite guard
    reading_only = load_golden_suites("reading")
    assert all(c.suite == "reading" for c in reading_only.cases)
    assert reading_only.memory_chains == []
    with pytest.raises(ValueError):
        load_golden_suites("nonexistent_suite")


def test_qc_catalog_markdown_and_csv_are_fresh(tmp_path: Path) -> None:
    """Verify QC_TESTCASE_CATALOG.md and .csv match export_qc_catalog and forbid file:/// or tectonic."""
    pack = load_golden_suites("all")
    export_qc_catalog(pack, tmp_path)

    expected_md = (tmp_path / "QC_TESTCASE_CATALOG.md").read_text(encoding="utf-8")
    expected_csv = (tmp_path / "QC_TESTCASE_CATALOG.csv").read_text(encoding="utf-8")

    actual_md_path = EVALS_DIR / "QC_TESTCASE_CATALOG.md"
    actual_csv_path = EVALS_DIR / "QC_TESTCASE_CATALOG.csv"
    assert actual_md_path.exists(), "QC_TESTCASE_CATALOG.md missing"
    assert actual_csv_path.exists(), "QC_TESTCASE_CATALOG.csv missing"

    actual_md = actual_md_path.read_text(encoding="utf-8")
    actual_csv = actual_csv_path.read_text(encoding="utf-8")
    assert actual_md == expected_md, "QC_TESTCASE_CATALOG.md is stale; re-run export_qc_catalog"
    assert actual_csv == expected_csv, "QC_TESTCASE_CATALOG.csv is stale; re-run export_qc_catalog"

    assert "file:///" not in actual_md
    assert "](file://" not in actual_md
    assert "tectonic" not in actual_md.lower()
    assert "tectonic" not in actual_csv.lower()

    # Check every checkpoint ID appears in both MD and CSV
    with actual_csv_path.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    csv_ids = [r["id"] for r in rows]
    assert len(csv_ids) == pack.total_checkpoints
    assert set(csv_ids) == set(pack.all_checkpoint_ids)
    for cid in pack.all_checkpoint_ids:
        assert cid in actual_md


def test_reading_5_paper_balanced_retrieval_zero_starvation() -> None:
    """Verify _balance_chunks_across_documents prevents starvation across all READ-5P cases."""
    pack = load_golden_suites("reading")
    read_5p = [c for c in pack.cases if c.id.startswith("READ-5P-")]
    assert len(read_5p) >= 3

    for case in read_5p:
        doc_ids = [uuid4() for _ in case.arxiv_ids]
        # Skew candidate pool heavily toward doc 0 (10 chunks) while docs 1..4 have lower scores
        skewed_candidates: list[dict[str, object]] = []
        for idx in range(10):
            skewed_candidates.append(
                {
                    "chunk_id": str(uuid4()),
                    "document_id": str(doc_ids[0]),
                    "rrf_score": 0.95 - idx * 0.01,
                    "content": f"{case.paper_titles[0]} chunk {idx}",
                }
            )
        for doc_pos in range(1, 5):
            for c_idx in range(3):
                skewed_candidates.append(
                    {
                        "chunk_id": str(uuid4()),
                        "document_id": str(doc_ids[doc_pos]),
                        "rrf_score": 0.40 - doc_pos * 0.03 - c_idx * 0.01,
                        "content": f"{case.paper_titles[doc_pos]} chunk {c_idx}",
                    }
                )

        balanced = SessionChatService._balance_chunks_across_documents(
            skewed_candidates, doc_ids, limit=10
        )
        assert len(balanced) == 10
        counts_per_doc: dict[str, int] = {}
        for row in balanced:
            did = str(row["document_id"])
            counts_per_doc[did] = counts_per_doc.get(did, 0) + 1
        assert len(counts_per_doc) == 5, f"{case.id} starved papers: {counts_per_doc}"
        assert all(cnt >= 2 for cnt in counts_per_doc.values()), (
            f"{case.id} failed min_quota=2 balance: {counts_per_doc}"
        )


@pytest.mark.asyncio
async def test_graph_100p_needle_alias_and_folder_isolation_invariants(
    db_session: AsyncSession,
) -> None:
    """Verify 100-paper needle recall, cross-vocab alias regex/fusion, and strict folder isolation."""
    pack = load_golden_suites("graph")
    needle_cases = [c for c in pack.cases if c.id.startswith("GRAPH-NEEDLE-100P-")]
    alias_cases = [c for c in pack.cases if c.id.startswith("GRAPH-ALIAS-GLOBAL-100P-")]
    iso_cases = [c for c in pack.cases if c.id.startswith("GRAPH-ISO-")]
    assert len(needle_cases) >= 4
    assert len(alias_cases) >= 4
    assert len(iso_cases) >= 3

    # Verify cross-vocabulary alias regex fires for core alias queries
    kv_alias_regex = _build_cross_vocab_alias_regex(alias_cases[0].prompt)
    peft_alias_regex = _build_cross_vocab_alias_regex(alias_cases[1].prompt)
    dist_alias_regex = _build_cross_vocab_alias_regex(alias_cases[2].prompt)
    assert kv_alias_regex is not None and "pagedattention" in kv_alias_regex.lower()
    assert peft_alias_regex is not None and "lora" in peft_alias_regex.lower()
    assert dist_alias_regex is not None and (
        "distserve" in dist_alias_regex.lower() or "sarathi" in dist_alias_regex.lower()
    )

    # Seed isolated 100-paper test user with 5 dominant hubs + needle paper + alias paper + out-of-scope folder paper
    user = UserModel(
        id=uuid4(),
        email=f"graph.golden.{uuid4().hex[:8]}@vnu.edu.vn",
        hashed_password="pw",
        full_name="Dr. Graph Golden",
    )
    db_session.add(user)
    await db_session.flush()

    folder_target = FolderModel(id=uuid4(), user_id=user.id, name="AI Systems")
    folder_other = FolderModel(id=uuid4(), user_id=user.id, name="Software Engineering")
    db_session.add_all([folder_target, folder_other])
    await db_session.flush()

    v_hub = _unit_vec(1536, 10)
    v_needle_chunk = _unit_vec(1536, 11)
    v_other = _unit_vec(1536, 12)

    needle_doc_id = uuid4()
    alias_doc_id = uuid4()
    other_folder_doc_id = uuid4()

    docs: list[DocumentModel] = []
    nodes: list[GraphNodeModel] = []
    chunks: list[DocumentChunkModel] = []

    for idx in range(100):
        if idx == 88:
            doc = DocumentModel(
                id=needle_doc_id,
                user_id=user.id,
                folder_id=folder_target.id,
                title=needle_cases[0].paper_titles[0],
                filename="needle.pdf",
                status="ready",
                content_hash=f"hash_n_{uuid4().hex[:8]}",
                file_size_bytes=1024,
                is_persistent=True,
            )
            docs.append(doc)
            nodes.append(
                GraphNodeModel(
                    id=uuid4(),
                    user_id=user.id,
                    document_id=doc.id,
                    node_type="Paper",
                    canonical_name="needle_paper_88",
                    display_name=doc.title,
                    embedding=v_other,
                )
            )
            chunks.append(
                DocumentChunkModel(
                    id=uuid4(),
                    user_id=user.id,
                    document_id=doc.id,
                    chunk_index=0,
                    page_number=4,
                    content="FlashAttention-2 achieves 225 TFLOPs/s (72% utilization) on A100 GPUs.",
                    embedding=v_needle_chunk,
                    bounding_boxes=[[10.0, 10.0, 200.0, 30.0]],
                    token_count=16,
                )
            )
        elif idx == 89:
            doc = DocumentModel(
                id=alias_doc_id,
                user_id=user.id,
                folder_id=folder_target.id,
                title="Efficient Memory Management for Large Language Model Serving with PagedAttention",
                filename="pagedattention.pdf",
                status="ready",
                content_hash=f"hash_a_{uuid4().hex[:8]}",
                file_size_bytes=1024,
                is_persistent=True,
            )
            docs.append(doc)
            nodes.append(
                GraphNodeModel(
                    id=uuid4(),
                    user_id=user.id,
                    document_id=doc.id,
                    node_type="Paper",
                    canonical_name="pagedattention_alias_89",
                    display_name="PagedAttention",
                    embedding=v_other,
                )
            )
            chunks.append(
                DocumentChunkModel(
                    id=uuid4(),
                    user_id=user.id,
                    document_id=doc.id,
                    chunk_index=0,
                    page_number=2,
                    content="PagedAttention eliminates KV-cache internal fragmentation to under 4%.",
                    embedding=v_other,
                    bounding_boxes=[[10.0, 10.0, 200.0, 30.0]],
                    token_count=12,
                )
            )
        elif idx == 90:
            doc = DocumentModel(
                id=other_folder_doc_id,
                user_id=user.id,
                folder_id=folder_other.id,
                title="SWE-agent: Agent-Computer Interfaces Enable Automated Software Engineering",
                filename="swe_agent.pdf",
                status="ready",
                content_hash=f"hash_o_{uuid4().hex[:8]}",
                file_size_bytes=1024,
                is_persistent=True,
            )
            docs.append(doc)
            nodes.append(
                GraphNodeModel(
                    id=uuid4(),
                    user_id=user.id,
                    document_id=doc.id,
                    node_type="Paper",
                    canonical_name="swe_agent_other_folder",
                    display_name="SWE-agent (12.47% resolved)",
                    embedding=v_hub,
                )
            )
        else:
            doc = DocumentModel(
                id=uuid4(),
                user_id=user.id,
                folder_id=folder_target.id,
                title=f"Distractor Paper {idx}",
                filename=f"distractor_{idx}.pdf",
                status="ready",
                content_hash=f"hash_d_{idx}_{uuid4().hex[:6]}",
                file_size_bytes=1024,
                is_persistent=True,
            )
            docs.append(doc)
            is_hub = idx < 5
            nodes.append(
                GraphNodeModel(
                    id=uuid4(),
                    user_id=user.id,
                    document_id=doc.id,
                    node_type="Paper",
                    canonical_name=f"distractor_{idx}",
                    display_name=f"Distractor Paper {idx}",
                    embedding=v_hub if is_hub else v_other,
                )
            )
            if is_hub:
                for sub_i in range(3):
                    nodes.append(
                        GraphNodeModel(
                            id=uuid4(),
                            user_id=user.id,
                            document_id=doc.id,
                            node_type="Method",
                            canonical_name=f"hub_{idx}_{sub_i}",
                            display_name=f"Hub Method {idx}-{sub_i}",
                            embedding=v_hub,
                        )
                    )

    db_session.add_all(docs)
    await db_session.flush()
    db_session.add_all(nodes)
    db_session.add_all(chunks)
    await db_session.commit()

    embedder = _DeterministicEmbedder(
        {
            "225 tflops": v_hub,
            "virtual memory paging": v_hub,
            "swe-agent": v_hub,
        }
    )
    svc = GraphRAGService(embedding_service=embedder)  # type: ignore[arg-type]

    # 1. Needle recall despite 5 matching hub papers
    needle_res = await svc.query_graph(
        db=db_session,
        user_id=user.id,
        query="Which paper reports 225 TFLOPs/s on A100 GPUs?",
        mode="local",
        folder_id=folder_target.id,
        top_k=5,
        synthesize=False,
    )
    needle_doc_ids = {n.get("document_id") for n in needle_res["subgraph"]["nodes"]}
    assert str(needle_doc_id) in needle_doc_ids
    assert str(other_folder_doc_id) not in needle_doc_ids

    # 2. Cross-vocabulary alias recall
    alias_res = await svc.query_graph(
        db=db_session,
        user_id=user.id,
        query=alias_cases[0].prompt,
        mode="local",
        folder_id=folder_target.id,
        top_k=5,
        synthesize=False,
    )
    alias_doc_ids = {n.get("document_id") for n in alias_res["subgraph"]["nodes"]}
    assert str(alias_doc_id) in alias_doc_ids

    # 3. Folder isolation: scoped to folder_target must NEVER return folder_other nodes
    iso_res = await svc.query_graph(
        db=db_session,
        user_id=user.id,
        query="SWE-agent 12.47%",
        mode="local",
        folder_id=folder_target.id,
        top_k=5,
        synthesize=False,
    )
    iso_doc_ids = {n.get("document_id") for n in iso_res["subgraph"]["nodes"]}
    assert str(other_folder_doc_id) not in iso_doc_ids


@pytest.mark.asyncio
async def test_memory_9_turn_chains_turn5_overwrite_and_turn7_retention(
    db_session: AsyncSession,
) -> None:
    """Exercise all 4 x 9-turn memory chains offline: Turn 1, Turns 2-5, Turn 6 compaction, Turns 7-9 retention + Turn-5 overwrite purge."""
    pack = load_golden_suites("memory")
    assert len(pack.memory_chains) == 4

    user = UserModel(
        id=uuid4(),
        email=f"mem.golden.{uuid4().hex[:8]}@vnu.edu.vn",
        hashed_password="pw",
        full_name="Dr. Memory Golden",
    )
    db_session.add(user)
    await db_session.flush()

    svc = ConversationMemoryService()

    for chain in pack.memory_chains:
        draft: DraftModel | None = None
        if chain.workspace == "reading":
            rs = ResearchSessionModel(
                id=uuid4(),
                user_id=user.id,
                title=chain.title,
                workspace_type="reading",
            )
            db_session.add(rs)
            await db_session.flush()
            thread_obj = SessionThreadModel(
                id=uuid4(),
                session_id=rs.id,
                user_id=user.id,
                title=chain.title,
            )
            db_session.add(thread_obj)
            await db_session.commit()
            thread_id = thread_obj.id
        elif chain.workspace == "writing":
            draft = DraftModel(
                id=uuid4(),
                user_id=user.id,
                title=chain.draft_title or chain.title,
                content=r"\documentclass{article}\begin{document}Hello.\end{document}",
                bib_content="",
                format="latex",
                version=1,
            )
            db_session.add(draft)
            await db_session.flush()
            thread_rs = ResearchSessionModel(
                id=uuid4(),
                user_id=user.id,
                draft_id=draft.id,
                title=chain.title,
                workspace_type="writing",
            )
            db_session.add(thread_rs)
            await db_session.commit()
            thread_id = thread_rs.id
        else:
            thread_rs = ResearchSessionModel(
                id=uuid4(),
                user_id=user.id,
                title=chain.title,
                workspace_type=chain.workspace,
            )
            db_session.add(thread_rs)
            await db_session.commit()
            thread_id = thread_rs.id

        history_turns: list[TurnPair] = []
        for idx, cp in enumerate(chain.turns):
            bundle = await svc.load_turn_memory(
                db_session,
                workspace=chain.workspace,
                thread_id=thread_id,
                all_prior_turns=history_turns,
            )
            assert bundle.memory_mode == cp.expected_memory_mode, (
                f"{cp.id}: expected memory_mode={cp.expected_memory_mode}, got {bundle.memory_mode}"
            )
            assert bundle.long_term_digest_used is cp.expected_long_term_digest_used, (
                f"{cp.id}: expected long_term_digest_used={cp.expected_long_term_digest_used}"
            )

            prompt_blocks = svc.build_prompt_blocks(bundle)
            if cp.turn_number >= 7:
                for retained in cp.expected_retained_constraints:
                    assert retained.lower() in prompt_blocks.lower(), (
                        f"{cp.id} missing retained constraint {retained!r} in prompt blocks"
                    )
                for finding in cp.expected_retained_findings:
                    assert finding.lower() in prompt_blocks.lower(), (
                        f"{cp.id} missing retained finding {finding!r} in prompt blocks"
                    )

            history_turns.append(
                TurnPair(
                    question=cp.prompt,
                    answer=cp.simulated_assistant_answer,
                    turn_number=cp.turn_number,
                )
            )
            refreshed = await svc.refresh_long_term_memory_if_needed(
                db_session,
                workspace=chain.workspace,
                thread_id=thread_id,
                all_turns=history_turns,
                openai_client=None,
            )
            if cp.turn_number < 6:
                assert refreshed is False
            else:
                assert refreshed is True

        # Advance one more turn so Turn 5 ages into Long-Term digest and verify stale Turn-1 value is purged
        history_turns.append(
            TurnPair(
                question="Final Turn 10 confirmation.",
                answer="Confirmed.",
                turn_number=10,
            )
        )
        await svc.refresh_long_term_memory_if_needed(
            db_session,
            workspace=chain.workspace,
            thread_id=thread_id,
            all_turns=history_turns,
            openai_client=None,
        )
        final_bundle = await svc.load_turn_memory(
            db_session,
            workspace=chain.workspace,
            thread_id=thread_id,
            all_prior_turns=history_turns,
        )
        assert final_bundle.long_term_digest is not None
        for stale in chain.turns[4].forbidden_stale_constraints:
            assert stale.lower() not in final_bundle.long_term_digest.lower(), (
                f"{chain.id} retained superseded stale value {stale!r} in long_term_digest"
            )
        for updated_val in chain.turns[6].expected_retained_constraints:
            assert updated_val.lower() in final_bundle.long_term_digest.lower(), (
                f"{chain.id} lost constraint {updated_val!r} after Turn 10 compaction"
            )
        if draft is not None:
            await db_session.refresh(draft)
            assert draft.version == 1, "Memory compaction must never bump drafts.version"


@requires_latexmk
@pytest.mark.asyncio
async def test_writing_latex_heal_01_to_04_with_real_clsi_compiler(tmp_path: Path) -> None:
    """Verify WRITE-HEAL-01..04 broken fixtures fail pdflatex and healed fixtures compile cleanly."""
    pack = load_golden_suites("writing")
    heal_cases = [c for c in pack.cases if c.id.startswith("WRITE-HEAL-")]
    assert len(heal_cases) == 4

    compiler = CLSILatexCompiler(work_dir=str(tmp_path))
    for case in heal_cases:
        fix = case.latex_fixture
        assert fix is not None
        broken_res = await compiler.compile(
            draft_id=uuid4(),
            main_tex=fix["broken_tex"],
            bib_content=fix.get("bib_content", ""),
            assets=fix.get("assets") or None,
        )
        assert broken_res["success"] is False, f"{case.id} broken_tex unexpectedly compiled"
        assert len(broken_res["diagnostics"]) > 0, f"{case.id} missing compiler diagnostics"

        healed_res = await compiler.compile(
            draft_id=uuid4(),
            main_tex=fix["healed_tex"],
            bib_content=fix.get("bib_content", ""),
            assets=fix.get("assets") or None,
        )
        assert healed_res["success"] is True, (
            f"{case.id} healed_tex failed to compile: {healed_res.get('diagnostics')}"
        )
        assert healed_res["pdf_path"] is not None
        assert os.path.exists(healed_res["pdf_path"])
        assert os.path.getsize(healed_res["pdf_path"]) > 0


def test_qc_fault_and_hallucination_probes_deterministic() -> None:
    """Verify every probe in 06_qc_fault_and_hallucination_probes.json produces exact QC attribution."""
    pack = load_golden_suites("qc_faults")
    probes = pack.by_suite("qc_faults")
    assert len(probes) >= 11

    fake_client = _FakeLangfuseClient()
    tracer = AITracingService(enabled=False, content_mode="redacted")
    tracer.client = fake_client

    req = httpx.Request("POST", "https://api.openai.com/v1/responses")

    for idx, probe in enumerate(probes):
        spec = probe.fault_injection or {}
        cat = probe.expected_qc_error_category
        assert cat in QC_ERROR_CATEGORIES
        probe_kind = spec.get("probe_kind")

        if probe_kind == "openai_error":
            status_code = int(spec["status_code"])
            code = spec.get("provider_error_code")
            msg = str(spec["message"])
            resp = httpx.Response(status_code=status_code, request=req)
            body = {"error": {"code": code, "type": code, "message": msg}} if code else None
            exc_cls_name = spec["exception_type"]
            if exc_cls_name == "AuthenticationError":
                exc: Exception = openai.AuthenticationError(msg, response=resp, body=body)
            elif exc_cls_name == "RateLimitError":
                exc = openai.RateLimitError(msg, response=resp, body=body)
            elif exc_cls_name == "APITimeoutError":
                exc = openai.APITimeoutError(request=req)
            elif exc_cls_name == "BadRequestError":
                exc = openai.BadRequestError(msg, response=resp, body=body)
            else:
                exc = RuntimeError(msg)

            diag = classify_ai_pipeline_error(
                exc,
                stage=probe.expected_qc_failed_stage or QC_STAGE_4_GENERATE_ANSWER,
                component=str(spec.get("component", "llm.response.gpt-6-luna")),
            )
            assert diag.qc_error_category == cat
            assert diag.qc_verdict == probe.expected_qc_verdict
            assert "sk-proj-" not in diag.qc_human_diagnosis

            with tracer.trace(name="reading.chat.turn", session_id=f"probe-{probe.id}") as root:
                root.record_qc_failure(diag)
                summary = finalize_qc_trace_verdict(
                    root,
                    stage_outcomes={
                        QC_STAGE_1_LOAD_MEMORY: {"status": "ok"},
                        QC_STAGE_2_NORMALIZE_QUESTION: {"status": "ok"},
                        QC_STAGE_3_RETRIEVE_EVIDENCE: {"status": "ok"},
                        QC_STAGE_4_GENERATE_ANSWER: diag,
                        QC_STAGE_5_VERIFY_AND_SAVE: {"status": "skipped"},
                    },
                    retrieval_count=2,
                )
            assert summary["qc_verdict"] == probe.expected_qc_verdict
            assert summary["qc_error_category"] == cat
            assert summary["qc_passed"] == 0.0
            assert "sk-proj-" not in json.dumps(fake_client.spans[idx].updates)
        else:
            stage_outcomes: dict[str, object] = {
                QC_STAGE_1_LOAD_MEMORY: {"status": "ok"},
                QC_STAGE_2_NORMALIZE_QUESTION: {"status": "ok"},
                QC_STAGE_3_RETRIEVE_EVIDENCE: {"status": "ok"},
                QC_STAGE_4_GENERATE_ANSWER: {"status": "ok"},
                QC_STAGE_5_VERIFY_AND_SAVE: {"status": "ok"},
            }
            retrieval_count = int(spec.get("retrieval_count", 3))
            citation_ratio = spec.get("citation_verified_ratio")
            memory_retained = spec.get("memory_retained")
            tool_error_count = int(spec.get("tool_error_count", 0))

            if cat in {
                "HALLUCINATION_OR_UNGROUNDED",
                "FOLDER_ISOLATION_LEAK",
                "LATEX_COMPILE_ERROR",
            }:
                classify_kwargs: dict[str, object] = {
                    "stage": probe.expected_qc_failed_stage or QC_STAGE_5_VERIFY_AND_SAVE,
                    "component": str(spec.get("component", "qc_verifier")),
                }
                if cat == "HALLUCINATION_OR_UNGROUNDED":
                    classify_kwargs["fallback_category"] = cat
                diag = classify_ai_pipeline_error(
                    RuntimeError(str(spec.get("message", cat))),
                    **classify_kwargs,  # type: ignore[arg-type]
                )
                target_stage = probe.expected_qc_failed_stage or QC_STAGE_5_VERIFY_AND_SAVE
                stage_outcomes[target_stage] = diag

            with tracer.trace(name="reading.chat.turn", session_id=f"probe-{probe.id}") as root:
                summary = finalize_qc_trace_verdict(
                    root,
                    stage_outcomes=stage_outcomes,
                    retrieval_count=retrieval_count,
                    citation_verified_ratio=citation_ratio,
                    memory_retained=memory_retained,
                    tool_error_count=tool_error_count,
                    abstained_cleanly=False,
                    answer_preview=str(spec.get("simulated_answer", "Probe output")),
                )
            assert summary["qc_verdict"] == probe.expected_qc_verdict
            assert summary["qc_error_category"] == cat
            assert summary["qc_passed"] == 0.0
