"""Tier-1 deterministic autotests for the 6 Modular 4-AI Golden Suites & Human QC Catalog."""

from __future__ import annotations

import csv
import json
import os
import re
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
    """Validate all 6 JSON suites (220 checkpoints, 45 smoke), models, arXiv IDs, and coverage."""
    pack = load_golden_suites("all")
    assert isinstance(pack, GoldenSuitePack)
    assert len(pack.by_suite("reading")) == 40
    assert len(pack.by_suite("notes")) == 32
    assert len(pack.by_suite("graph")) == 40
    assert len(pack.by_suite("writing")) == 32
    assert len(pack.memory_chains) == 5
    assert sum(len(c.turns) for c in pack.memory_chains) == 60
    assert len(pack.by_suite("qc_faults")) == 16
    assert pack.total_checkpoints == 220

    # Smoke subset contract: 45 representative checkpoints across all 6 suites
    smoke_pack = load_golden_suites("all", smoke_only=True)
    assert len(smoke_pack.by_suite("reading")) == 8
    assert len(smoke_pack.by_suite("notes")) == 7
    assert len(smoke_pack.by_suite("graph")) == 8
    assert len(smoke_pack.by_suite("writing")) == 6
    assert len(smoke_pack.memory_chains) == 1
    assert sum(len(c.turns) for c in smoke_pack.memory_chains) == 12
    assert len(smoke_pack.by_suite("qc_faults")) == 4
    assert smoke_pack.total_checkpoints == 45

    # Unique IDs across all 220 checkpoints
    all_ids = pack.all_checkpoint_ids
    assert len(all_ids) == len(set(all_ids)), "Duplicate case or checkpoint ID detected"

    # Model compliance: strictly GPT-6 models only AND all 4 official models exercised
    observed_models: set[str] = set()
    for case in pack.cases:
        assert isinstance(case, GoldenEvalCase)
        assert case.model in ALLOWED_GPT6_MODELS, f"Invalid model {case.model} in {case.id}"
        observed_models.add(case.model)
        if case.expected_qc_error_category:
            assert case.expected_qc_error_category in QC_ERROR_CATEGORIES
    for chain in pack.memory_chains:
        assert isinstance(chain, GoldenMultiTurnChain)
        assert chain.model in ALLOWED_GPT6_MODELS
        observed_models.add(chain.model)
    assert observed_models == ALLOWED_GPT6_MODELS, (
        f"Expected all 4 official GPT-6 models exercised, got {sorted(observed_models)}"
    )

    # All 7 canonical domain folders represented
    observed_folders = {c.folder_name for c in pack.cases if c.folder_name}
    expected_folders = {
        "AI Systems",
        "Computer Vision",
        "Distributed Systems",
        "Graph ML",
        "LLMs",
        "RAG",
        "Software Engineering",
    }
    assert expected_folders.issubset(observed_folders), (
        f"Missing domain folders: {sorted(expected_folders - observed_folders)}"
    )

    # Curated arXiv IDs grounding check against ingest_landmark_arxiv_papers.py
    from scripts.ingest_landmark_arxiv_papers import CURATED_ARXIV_LANDMARKS

    curated_ids = {entry["arxiv_id"] for entry in CURATED_ARXIV_LANDMARKS}
    for case in pack.cases:
        for aid in case.arxiv_ids:
            assert aid in curated_ids, f"Case {case.id} references non-curated arXiv ID {aid}"
    for chain in pack.memory_chains:
        for aid in chain.arxiv_ids:
            assert aid in curated_ids, f"Chain {chain.id} references non-curated arXiv ID {aid}"

    # Notes synthesis format contract (must use valid SynthesisFormatType, never "quiz")
    valid_synth_formats = {
        "80_20_guide",
        "literature_matrix",
        "math_breakdown",
        "active_recall",
        "research_gaps",
    }
    for note_case in pack.by_suite("notes"):
        fix = note_case.note_fixture or {}
        if fix.get("synthesis_format"):
            assert fix["synthesis_format"] in valid_synth_formats, (
                f"{note_case.id}: invalid synthesis_format {fix['synthesis_format']!r}"
            )
        if note_case.lesson_fixture is not None:
            assert isinstance(note_case.lesson_fixture, dict)
            fmt = note_case.lesson_fixture.get("format_type", "custom")
            assert fmt in valid_synth_formats | {"custom"}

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
    assert len(read_5p_cases) >= 5
    for c in read_5p_cases:
        assert len(set(c.arxiv_ids)) == 5, f"{c.id} must have 5 unique arxiv_ids"

    # Memory chains: 5 x 12 turns = 60 checkpoints with dual overwrites & dual compactions
    workspaces = {c.workspace for c in pack.memory_chains}
    assert workspaces == {"reading", "notes", "graph", "writing"}
    assert any(
        len(ch.arxiv_ids) >= 2 and any(ord(ch_char) > 127 for ch_char in ch.turns[0].prompt)
        for ch in pack.memory_chains
    ), "Expected at least 1 Vietnamese cross-paper memory chain"
    for chain in pack.memory_chains:
        assert [t.turn_number for t in chain.turns] == list(range(1, 13))
        assert chain.turns[0].phase == "initial_constraints"
        assert chain.turns[0].expected_memory_mode == "first_turn"
        assert chain.turns[0].expected_long_term_digest_used is False
        for t in chain.turns[1:4]:
            assert t.phase == "short_term_coreference"
            assert t.expected_memory_mode == "short_term_only"
            assert t.expected_long_term_digest_used is False
        assert chain.turns[4].phase == "constraint_overwrite"
        assert chain.turns[4].expected_memory_mode == "short_term_only"
        assert chain.turns[4].expected_long_term_digest_used is False
        assert chain.turns[5].phase == "long_term_compaction"
        assert chain.turns[5].expected_memory_mode == "short_term_only"
        assert chain.turns[5].expected_long_term_digest_used is False
        for t in chain.turns[6:8]:
            assert t.phase == "long_term_retention"
            assert t.expected_memory_mode == "short_and_long_term"
            assert t.expected_long_term_digest_used is True
        assert chain.turns[8].phase == "constraint_overwrite"
        assert chain.turns[8].expected_memory_mode == "short_and_long_term"
        assert chain.turns[8].expected_long_term_digest_used is True
        assert chain.turns[9].phase in {"long_term_compaction", "long_term_retention"}
        assert chain.turns[9].expected_memory_mode == "short_and_long_term"
        assert chain.turns[9].expected_long_term_digest_used is True
        assert chain.turns[10].phase == "long_term_compaction"
        assert chain.turns[10].expected_memory_mode == "short_and_long_term"
        assert chain.turns[10].expected_long_term_digest_used is True
        assert chain.turns[11].phase == "long_term_retention"
        assert chain.turns[11].expected_memory_mode == "short_and_long_term"
        assert chain.turns[11].expected_long_term_digest_used is True

    # QC Fault Probes coverage (all 13 QC_ERROR_CATEGORIES)
    qc_cases = pack.by_suite("qc_faults")
    qc_cats = {c.expected_qc_error_category for c in qc_cases}
    assert set(QC_ERROR_CATEGORIES).issubset(qc_cats), (
        f"Missing QC categories: {sorted(set(QC_ERROR_CATEGORIES) - qc_cats)}"
    )

    # Suite filtering, smoke filtering, and invalid suite guard
    reading_only = load_golden_suites("reading")
    assert len(reading_only.cases) == 40
    assert all(c.suite == "reading" for c in reading_only.cases)
    assert reading_only.memory_chains == []
    reading_smoke = load_golden_suites("reading", smoke_only=True)
    assert len(reading_smoke.cases) == 8
    memory_smoke = load_golden_suites("memory", smoke_only=True)
    assert memory_smoke.cases == []
    assert len(memory_smoke.memory_chains) == 1
    with pytest.raises(ValueError):
        load_golden_suites("nonexistent_suite")


def test_writing_heal_fixtures_and_prompt_to_rubric_alignment() -> None:
    """Ensure WRITE-HEAL-* broken_tex lack target fixes and prompts explicitly ask for expected_facts."""
    pack = load_golden_suites("all")

    # 1. WRITE-HEAL-* broken_tex hygiene
    heal_cases = [c for c in pack.cases if c.id.startswith("WRITE-HEAL-")]
    assert len(heal_cases) >= 4
    for case in heal_cases:
        fix = case.latex_fixture or {}
        broken_tex = str(fix.get("broken_tex") or "")
        healed_tex = str(fix.get("healed_tex") or "")
        assert broken_tex and healed_tex and broken_tex != healed_tex, (
            f"{case.id} must define distinct broken_tex and healed_tex"
        )
        assert "tectonic" not in broken_tex.lower() and "tectonic" not in healed_tex.lower()
        fault_type = str(fix.get("fault_type") or "")
        if fault_type == "missing_package_booktabs" or case.id == "WRITE-HEAL-04":
            assert "\\usepackage{booktabs}" not in broken_tex
            assert "\\usepackage{booktabs}" in healed_tex
        if fault_type == "undefined_control_sequence":
            assert "\\bfmath" in broken_tex and "\\bfmath" not in healed_tex
            assert "\\mathbf" in healed_tex
        if fault_type == "unescaped_underscore":
            assert "WMT\\_14" not in broken_tex and "WMT\\_14" in healed_tex
            assert "95\\%" not in broken_tex and "95\\%" in healed_tex
        if fault_type == "unclosed_environment":
            assert "\\end{tabular}" not in broken_tex and "\\end{tabular}" in healed_tex

    # 1b. WRITE-CONSIST-* contradiction injection & citation hygiene
    consist_cases = [c for c in pack.cases if c.id.startswith("WRITE-CONSIST-")]
    assert len(consist_cases) >= 2
    for consist_case in consist_cases:
        fix = consist_case.latex_fixture or {}
        assert str(fix.get("section_a") or "").strip(), (
            f"{consist_case.id} must define non-empty latex_fixture.section_a"
        )
        assert str(fix.get("section_b") or "").strip(), (
            f"{consist_case.id} must define non-empty latex_fixture.section_b"
        )
        if consist_case.expected_citations:
            assert re.search(
                r"cite|citation|bibtex|\bbib\b",
                consist_case.prompt,
                re.IGNORECASE,
            ), (
                f"{consist_case.id} expects citations {consist_case.expected_citations!r} "
                f"not requested in prompt: {consist_case.prompt!r}"
            )

    # 2. Prompt-to-rubric alignment across functional single-turn suites
    quant_fact_re = re.compile(
        r"\b\d+(?:\.\d+)?\s*(?:%|x|×|bleu|tflops|mfu|mrr|pass@|gb|mb|ms|hours|tasks|parameters)(?!\w)",
        re.IGNORECASE,
    )
    quant_prompt_cue_re = re.compile(
        r"(?:metric|score|bleu|tflops|mfu|mrr|pass@|speedup|gain|throughput|latency|utilization|"
        r"waste|saving|reduction|resolved|rate|percent|%|how many|how much|bao nhiêu|tốc độ|"
        r"hiệu năng|lãng phí|compare|contrast|audit|verify|check|consistent|contradict|report|"
        r"benchmark|result|capacity|scaling|footprint|compression|accuracy|perplexity|exact|"
        r"number|figure|count|bullet|quiz|question|context|table|runtime|gpu|memory|storage|"
        r"compression|space|giảm|cải thiện|tối ưu|tiết kiệm|tỷ lệ|độ chính xác|điểm|tham số|"
        r"every claim|all claims|fix|heal|repair|compile)",
        re.IGNORECASE,
    )
    named_secondary_markers = (
        ("bert-large", ("bert-large", "bert", "headline", "every claim", "all metrics")),
        ("gpt-2", ("gpt-2", "gpt2", "headline", "every claim", "all metrics")),
        ("ms marco", ("ms marco", "mrr", "headline", "benchmark")),
        ("humanevalfix", ("humanevalfix", "humaneval", "resolved")),
        ("fill-in-the-middle", ("fill-in-the-middle", "fim")),
        ("175b", ("175b", "runtime", "gpu hours", "calibration", "headline")),
        ("inception score", ("inception score", "headline", "is/fid")),
        ("rt-detr-r18", ("rt-detr", "yolox", "yolov10-s", "headline")),
    )

    for case in pack.cases:
        if case.suite == "qc_faults":
            continue
        assert len(case.expected_facts) >= 1, f"{case.id} must have >=1 expected_facts"
        if case.expected_abstain:
            continue
        prompt_low = case.prompt.lower()
        facts_blob = " ".join(case.expected_facts).lower()

        if quant_fact_re.search(facts_blob):
            assert quant_prompt_cue_re.search(prompt_low), (
                f"{case.id}: expected_facts grades numeric metrics not requested by prompt: "
                f"prompt={case.prompt!r}, expected_facts={case.expected_facts!r}"
            )

        for marker, allowed_cues in named_secondary_markers:
            if marker in facts_blob:
                title_blob = " ".join(case.paper_titles).lower()
                if marker not in title_blob:
                    assert any(cue in prompt_low for cue in allowed_cues), (
                        f"{case.id}: expected_facts mentions secondary benchmark/feature {marker!r} "
                        f"not requested in prompt: {case.prompt!r}"
                    )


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
async def test_memory_12_turn_chains_overwrites_and_compactions(
    db_session: AsyncSession,
) -> None:
    """Exercise all 5 x 12-turn memory chains offline across dual overwrites and dual compactions."""
    pack = load_golden_suites("memory")
    assert len(pack.memory_chains) == 5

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
        for cp in chain.turns:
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
                prior_constraints = chain.turns[cp.turn_number - 2].expected_retained_constraints
                for retained in prior_constraints:
                    assert retained.lower() in prompt_blocks.lower(), (
                        f"{cp.id} missing prior constraint {retained!r} in pre-turn prompt blocks"
                    )
                for early_finding in chain.turns[0].expected_retained_findings:
                    assert early_finding.lower() in prompt_blocks.lower(), (
                        f"{cp.id} missing early finding {early_finding!r} in pre-turn prompt blocks"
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

            if cp.turn_number >= 7:
                post_bundle = await svc.load_turn_memory(
                    db_session,
                    workspace=chain.workspace,
                    thread_id=thread_id,
                    all_prior_turns=history_turns,
                )
                post_blocks = svc.build_prompt_blocks(post_bundle)
                for retained in cp.expected_retained_constraints:
                    assert retained.lower() in post_blocks.lower(), (
                        f"{cp.id} missing retained constraint {retained!r} in post-turn prompt blocks"
                    )
                for finding in cp.expected_retained_findings:
                    assert finding.lower() in post_blocks.lower(), (
                        f"{cp.id} missing retained finding {finding!r} in post-turn prompt blocks"
                    )

            if cp.turn_number == 11:
                rec = (
                    await db_session.get(SessionThreadModel, thread_id)
                    if chain.workspace == "reading"
                    else await db_session.get(ResearchSessionModel, thread_id)
                )
                assert rec is not None
                await db_session.refresh(rec)
                assert (rec.memory_summary_turn_count or 0) >= 6

        # Advance Turns 13-14 so Turn 9 overwrite ages into Long-Term digest
        for extra_turn in (13, 14):
            history_turns.append(
                TurnPair(
                    question=f"Post-session check Turn {extra_turn}.",
                    answer="Confirmed.",
                    turn_number=extra_turn,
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
        assert final_bundle.long_term_digest_turn_count >= 9
        for stale in (
            chain.turns[4].forbidden_stale_constraints + chain.turns[8].forbidden_stale_constraints
        ):
            assert stale.lower() not in final_bundle.long_term_digest.lower(), (
                f"{chain.id} retained superseded stale value {stale!r} in long_term_digest"
            )
        for updated_val in chain.turns[11].expected_retained_constraints:
            assert updated_val.lower() in final_bundle.long_term_digest.lower(), (
                f"{chain.id} lost constraint {updated_val!r} after Turn 14 compaction"
            )
        if draft is not None:
            await db_session.refresh(draft)
            assert draft.version == 1, "Memory compaction must never bump drafts.version"


@requires_latexmk
@pytest.mark.asyncio
async def test_writing_latex_heal_cases_with_real_clsi_compiler(tmp_path: Path) -> None:
    """Verify WRITE-HEAL-* broken fixtures fail pdflatex and healed fixtures compile cleanly."""
    pack = load_golden_suites("writing")
    heal_cases = [c for c in pack.cases if c.id.startswith("WRITE-HEAL-")]
    assert len(heal_cases) >= 4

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
    assert len(probes) == 16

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
