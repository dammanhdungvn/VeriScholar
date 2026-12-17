#!/usr/bin/env python3
"""Full corpus indexing, embedding backfill, graph extraction, and eval artifact seeding.

Usage:
    uv run python apps/api/scripts/index_corpus_for_eval.py \
        --email dev@verischolar.edu.vn --seed-artifacts
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import structlog

REPO_ROOT = Path(__file__).resolve().parents[3]
API_SRC = REPO_ROOT / "apps" / "api" / "src"
CORE_SRC = REPO_ROOT / "packages" / "core" / "src"
for path_entry in (REPO_ROOT, API_SRC, CORE_SRC):
    if str(path_entry) not in sys.path:
        sys.path.insert(0, str(path_entry))

from api.db.models.chunk import DocumentChunkModel  # noqa: E402
from api.db.models.document import DocumentModel  # noqa: E402
from api.db.models.draft import DraftModel  # noqa: E402
from api.db.models.folder import FolderModel  # noqa: E402
from api.db.models.graph import GraphEdgeModel, GraphNodeModel  # noqa: E402
from api.db.models.note import ResearchNoteModel  # noqa: E402
from api.db.models.study import LessonFolderModel, StudyLessonModel  # noqa: E402
from api.db.models.user import UserModel  # noqa: E402
from api.db.session import AsyncSessionLocal  # noqa: E402
from api.services.embedding_service import EmbeddingService  # noqa: E402
from api.services.folder_service import CANONICAL_DOMAIN_FOLDERS  # noqa: E402
from api.services.graph_cache_service import get_graph_cache_service  # noqa: E402
from api.services.graph_extraction_service import GraphExtractionService  # noqa: E402
from api.services.graph_rag_service import GraphRAGService  # noqa: E402
from sqlalchemy import func, select  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

from scripts.backfill_chunk_embeddings import backfill_chunk_embeddings  # noqa: E402

logger = structlog.get_logger("scripts.index_corpus_for_eval")

DEFAULT_USER_EMAIL = "dev@verischolar.edu.vn"
_CANONICAL_FOLDER_NAMES = [entry["name"] for entry in CANONICAL_DOMAIN_FOLDERS]


def _select_grounded_chunk(
    chunks: list[DocumentChunkModel],
    keywords: tuple[str, ...],
) -> DocumentChunkModel | None:
    """Pick the richest real document chunk matching domain keywords, or fallback to early chunk."""
    if not chunks:
        return None
    for chunk in chunks:
        lower = (chunk.content or "").lower()
        if len(lower.strip()) >= 120 and any(kw in lower for kw in keywords):
            return chunk
    for chunk in chunks:
        if len((chunk.content or "").strip()) >= 120 and (chunk.chunk_index or 0) >= 1:
            return chunk
    return chunks[0]


def _normalize_excerpt(text: str, max_len: int = 360) -> str:
    compact = " ".join((text or "").split())
    if len(compact) <= max_len:
        return compact
    clipped = compact[:max_len].rsplit(" ", 1)[0].strip()
    return f"{clipped}..."


async def _seed_grounded_artifacts(
    db: AsyncSession,
    user_id: UUID,
) -> dict[str, int]:
    """Seed grounded ResearchNotes (with 2 flaw-injection notes), StudyLessons, and LaTeX Drafts."""
    folders = list(
        (await db.execute(select(FolderModel).where(FolderModel.user_id == user_id)))
        .scalars()
        .all()
    )
    folder_by_id = {f.id: f.name for f in folders}

    docs = list(
        (
            await db.execute(
                select(DocumentModel)
                .where(
                    DocumentModel.user_id == user_id,
                    DocumentModel.is_persistent.is_(True),
                )
                .order_by(DocumentModel.title.asc())
            )
        )
        .scalars()
        .all()
    )
    docs_by_folder: dict[str, list[DocumentModel]] = {name: [] for name in _CANONICAL_FOLDER_NAMES}
    doc_by_title_lower: dict[str, DocumentModel] = {}
    for doc in docs:
        fname = folder_by_id.get(doc.folder_id) if doc.folder_id else None
        if fname in docs_by_folder:
            docs_by_folder[fname].append(doc)
        if doc.title:
            doc_by_title_lower[doc.title.strip().lower()] = doc

    async def _get_doc_chunks(document_id: UUID) -> list[DocumentChunkModel]:
        return list(
            (
                await db.execute(
                    select(DocumentChunkModel)
                    .where(DocumentChunkModel.document_id == document_id)
                    .order_by(DocumentChunkModel.chunk_index.asc())
                    .limit(40)
                )
            )
            .scalars()
            .all()
        )

    existing_notes = list(
        (await db.execute(select(ResearchNoteModel).where(ResearchNoteModel.user_id == user_id)))
        .scalars()
        .all()
    )
    existing_note_keys = {
        (str(n.document_id), (n.user_note or "").strip()[:120]) for n in existing_notes
    }

    # Build 18 grounded notes: 2 intentional misconception notes + 16 accurate notes (7 folders)
    def _find_doc(title_substr: str, fallback_folder: str, index: int = 0) -> DocumentModel | None:
        sub = title_substr.lower()
        for t, d in doc_by_title_lower.items():
            if sub in t:
                return d
        bucket = docs_by_folder.get(fallback_folder, [])
        if bucket:
            return bucket[index % len(bucket)]
        return None

    note_specs: list[dict[str, Any]] = [
        # 2 Intentional Flawed Notes for NOTES-CORRECT misconception testing
        {
            "doc": _find_doc("attention is all you need", "LLMs", 0),
            "keywords": ("bleu", "wmt", "scaled dot-product", "sqrt"),
            "color": "rose",
            "tags": ["attention", "transformer", "benchmark-check", "llms"],
            "user_note": (
                "Study note to verify: On WMT 2014 translation, the Transformer (big) model "
                "achieved 41.8 BLEU on English-to-German and 28.4 BLEU on English-to-French, "
                "and Scaled Dot-Product Attention multiplies QK^T by sqrt(d_k) to sharpen weights."
            ),
        },
        {
            "doc": _find_doc("lora: low-rank adaptation", "LLMs", 1),
            "keywords": ("rank", "frozen", "inference", "latency"),
            "color": "rose",
            "tags": ["lora", "fine-tuning", "rank-analysis", "llms"],
            "user_note": (
                "Study note to verify: LoRA requires a minimum rank r >= 256 to match full "
                "fine-tuning on GPT-3 175B, updates pretrained weights W_0 in-place without "
                "freezing them, and introduces roughly 35% extra inference latency."
            ),
        },
        # Accurate grounded notes spanning all 7 canonical folders
        {
            "doc": _find_doc("direct preference optimization", "LLMs", 2),
            "keywords": ("reward", "preference", "bradley", "rlhf"),
            "color": "amber",
            "tags": ["dpo", "alignment", "llms"],
            "user_note": (
                "DPO reparameterizes the reward model directly in terms of the optimal policy "
                "ratio, avoiding explicit reward-model fitting and unstable PPO sampling loops."
            ),
        },
        {
            "doc": _find_doc("retrieval-augmented generation for knowledge-intensive", "RAG", 0),
            "keywords": ("parametric", "non-parametric", "dpr", "marginalize"),
            "color": "sky",
            "tags": ["rag", "dense-retrieval", "knowledge-intensive"],
            "user_note": (
                "RAG combines parametric seq2seq memory with a non-parametric dense Wikipedia "
                "index (DPR), marginalizing over top-K retrieved passages in RAG-Sequence/Token."
            ),
        },
        {
            "doc": _find_doc("self-rag", "RAG", 1),
            "keywords": ("reflection", "retrieve", "critique", "issup"),
            "color": "sky",
            "tags": ["self-rag", "reflection-tokens", "rag"],
            "user_note": (
                "Self-RAG trains the generator to emit adaptive retrieval and critique tokens "
                "(ISREL, ISSUP, ISUSE) so retrieval happens on-demand rather than unconditionally."
            ),
        },
        {
            "doc": _find_doc("graph rag", "RAG", 2),
            "keywords": ("community", "global", "summarization", "entity"),
            "color": "sky",
            "tags": ["graphrag", "community-summary", "rag"],
            "user_note": (
                "GraphRAG builds hierarchical entity-community summaries at index time to answer "
                "global sensemaking queries that defeat flat top-k vector similarity search."
            ),
        },
        {
            "doc": _find_doc("an image is worth 16x16 words", "Computer Vision", 0),
            "keywords": ("patch", "16x16", "inductive bias", "jft"),
            "color": "amber",
            "tags": ["vit", "vision-transformer", "computer-vision"],
            "user_note": (
                "ViT flattens 16x16 image patches into linear token embeddings; pre-training on "
                "large datasets overcomes the weaker locality inductive bias compared to ResNets."
            ),
        },
        {
            "doc": _find_doc("denoising diffusion probabilistic models", "Computer Vision", 1),
            "keywords": ("markov", "noise", "variational", "epsilon"),
            "color": "amber",
            "tags": ["ddpm", "diffusion", "computer-vision"],
            "user_note": (
                "DDPM simplifies the variational lower bound to predicting the added Gaussian "
                "noise epsilon_theta(x_t, t) with a shared U-Net across diffusion timesteps."
            ),
        },
        {
            "doc": _find_doc("segment anything", "Computer Vision", 2),
            "keywords": ("prompt", "mask", "sa-1b", "ambiguity"),
            "color": "amber",
            "tags": ["sam", "segmentation", "computer-vision"],
            "user_note": (
                "SAM decouples a heavy MAE-pretrained ViT image encoder from a lightweight "
                "prompt-aware mask decoder predicting multiple valid masks for ambiguous prompts."
            ),
        },
        {
            "doc": _find_doc("flashattention:", "AI Systems", 0),
            "keywords": ("sram", "hbm", "tiling", "recomputation"),
            "color": "emerald",
            "tags": ["flashattention", "io-awareness", "ai-systems"],
            "user_note": (
                "FlashAttention keeps exact attention mathematically identical while tiling "
                "Q, K, V inside GPU on-chip SRAM to eliminate O(N^2) HBM reads and writes."
            ),
        },
        {
            "doc": _find_doc("pagedattention", "AI Systems", 1),
            "keywords": ("kv cache", "paging", "memory", "fragmentation"),
            "color": "emerald",
            "tags": ["vllm", "pagedattention", "kv-cache", "ai-systems"],
            "user_note": (
                "PagedAttention manages KV-cache in non-contiguous fixed-size virtual blocks, "
                "eliminating internal fragmentation and enabling copy-on-write prefix sharing."
            ),
        },
        {
            "doc": _find_doc("smoothquant", "AI Systems", 2),
            "keywords": ("outlier", "activation", "migration", "int8"),
            "color": "emerald",
            "tags": ["quantization", "w8a8", "ai-systems"],
            "user_note": (
                "SmoothQuant migrates quantization difficulty from spiky activation channels "
                "into smoother weights via per-channel scaling s, enabling accurate W8A8 GEMMs."
            ),
        },
        {
            "doc": _find_doc("graph convolutional networks", "Graph ML", 0),
            "keywords": ("laplacian", "adjacency", "spectral", "semi-supervised"),
            "color": "violet",
            "tags": ["gcn", "spectral-graph", "graph-ml"],
            "user_note": (
                "GCN approximates localized first-order spectral graph convolutions with a "
                "renormalized adjacency operator D_hat^(-1/2) A_hat D_hat^(-1/2)."
            ),
        },
        {
            "doc": _find_doc("graph attention networks", "Graph ML", 1),
            "keywords": ("attention", "neighborhood", "inductive", "alpha"),
            "color": "violet",
            "tags": ["gat", "graph-attention", "graph-ml"],
            "user_note": (
                "GAT assigns learnable masked self-attention coefficients across 1-hop neighbors "
                "without requiring eigendecomposition or knowing the full graph structure upfront."
            ),
        },
        {
            "doc": _find_doc("how powerful are graph neural networks", "Graph ML", 2),
            "keywords": ("weisfeiler", "injective", "sum", "multiset"),
            "color": "violet",
            "tags": ["gin", "wl-test", "expressivity", "graph-ml"],
            "user_note": (
                "GIN proves sum aggregation plus an MLP achieves the same discriminative "
                "power as the 1-Weisfeiler-Lehman isomorphism test, unlike mean/max pooling."
            ),
        },
        {
            "doc": _find_doc("ray: a distributed framework", "Distributed Systems", 0),
            "keywords": ("actor", "task", "scheduler", "gcs"),
            "color": "blue",
            "tags": ["ray", "actors", "distributed-systems"],
            "user_note": (
                "Ray unifies stateless tasks and stateful actors atop a dynamic task graph with a "
                "sharded Global Control Store and bottom-up distributed scheduling."
            ),
        },
        {
            "doc": _find_doc("alpa:", "Distributed Systems", 1),
            "keywords": ("inter-operator", "intra-operator", "ilp", "parallelism"),
            "color": "blue",
            "tags": ["alpa", "model-parallelism", "distributed-systems"],
            "user_note": (
                "Alpa automates hybrid parallelism by decomposing execution into intra-operator "
                "SPMD partitioning (ILP) and inter-operator pipeline stages (DP)."
            ),
        },
        {
            "doc": _find_doc("swe-bench", "Software Engineering", 0),
            "keywords": ("github", "patch", "issue", "unit test"),
            "color": "teal",
            "tags": ["swe-bench", "program-repair", "software-engineering"],
            "user_note": (
                "SWE-bench evaluates LLMs on real-world GitHub issues requiring multi-file edits "
                "verified deterministically against repository fail-to-pass unit test suites."
            ),
        },
        {
            "doc": _find_doc("code llama", "Software Engineering", 1),
            "keywords": ("infilling", "long context", "python", "fim"),
            "color": "teal",
            "tags": ["codellama", "code-generation", "software-engineering"],
            "user_note": (
                "Code Llama extends Llama 2 with code-specific continuation, fill-in-the-middle "
                "(FIM) training, and RoPE base-period scaling for 100k-token repository context."
            ),
        },
    ]

    notes_created = 0
    seeded_note_ids_by_doc: dict[UUID, UUID] = {}
    for spec in note_specs:
        doc = spec["doc"]
        if doc is None:
            continue
        chunks = await _get_doc_chunks(doc.id)
        chunk = _select_grounded_chunk(chunks, spec["keywords"])
        if chunk is None:
            continue
        user_note = spec["user_note"].strip()
        key = (str(doc.id), user_note[:120])
        if key in existing_note_keys:
            continue

        page_num = max(1, int(chunk.page_number or 1))
        bboxes = chunk.bounding_boxes if isinstance(chunk.bounding_boxes, list) else []
        if not bboxes:
            bboxes = [[0.08, 0.12, 0.92, 0.24, page_num]]

        note = ResearchNoteModel(
            id=uuid4(),
            user_id=user_id,
            document_id=doc.id,
            chunk_id=chunk.id,
            highlight_color=spec["color"],
            selected_text=_normalize_excerpt(chunk.content),
            bounding_boxes=bboxes[:3],
            page_number=page_num,
            user_note=user_note,
            tags=list(spec["tags"]),
            frozen_snapshot={
                "document_id": str(doc.id),
                "document_title": doc.title or doc.filename,
                "folder_id": str(doc.folder_id) if doc.folder_id else None,
                "page_number": page_num,
            },
            is_source_detached=False,
            version=1,
        )
        db.add(note)
        existing_note_keys.add(key)
        seeded_note_ids_by_doc[doc.id] = note.id
        notes_created += 1

    await db.flush()

    # Seed 3 real StudyLessons inside a LessonFolder
    lesson_folder = (
        await db.execute(
            select(LessonFolderModel).where(
                LessonFolderModel.user_id == user_id,
                LessonFolderModel.name == "Core Literature Guides",
            )
        )
    ).scalar_one_or_none()
    if lesson_folder is None:
        lesson_folder = LessonFolderModel(
            id=uuid4(),
            user_id=user_id,
            name="Core Research Guides",
            display_order=1,
        )
        # Reuse existing name if "Core Research Guides" already exists
        existing_lf = (
            await db.execute(
                select(LessonFolderModel).where(
                    LessonFolderModel.user_id == user_id,
                    LessonFolderModel.name == "Core Research Guides",
                )
            )
        ).scalar_one_or_none()
        if existing_lf is not None:
            lesson_folder = existing_lf
        else:
            db.add(lesson_folder)
            await db.flush()

    existing_lesson_titles = set(
        (
            await db.execute(
                select(StudyLessonModel.title).where(StudyLessonModel.user_id == user_id)
            )
        )
        .scalars()
        .all()
    )

    def _attr_for(doc: DocumentModel | None) -> list[dict[str, Any]]:
        if doc is None:
            return []
        return [
            {
                "document_id": str(doc.id),
                "title": doc.title or doc.filename,
                "page_number": 1,
            }
        ]

    d_attn = _find_doc("attention is all you need", "LLMs", 0)
    d_lora = _find_doc("lora: low-rank adaptation", "LLMs", 1)
    d_flash = _find_doc("flashattention:", "AI Systems", 0)
    d_rag = _find_doc("retrieval-augmented generation for knowledge-intensive", "RAG", 0)
    d_selfrag = _find_doc("self-rag", "RAG", 1)
    d_graphrag = _find_doc("graph rag", "RAG", 2)
    d_ray = _find_doc("ray: a distributed framework", "Distributed Systems", 0)
    d_alpa = _find_doc("alpa:", "Distributed Systems", 1)
    d_paged = _find_doc("pagedattention", "AI Systems", 1)

    lesson_specs: list[dict[str, Any]] = [
        {
            "title": "Transformer Attention & LoRA Adaptation: 80/20 Guide",
            "format_type": "80_20_guide",
            "docs": [d_attn, d_lora, d_flash],
            "markdown": (
                "## Core Mental Model\n"
                "- **Scaled Dot-Product Attention** computes "
                "$\\text{softmax}(QK^T / \\sqrt{d_k})V$, where dividing by $\\sqrt{d_k}$ "
                "prevents dot-product variance from saturating softmax gradients.\n"
                "- **FlashAttention** computes exact attention without $O(N^2)$ HBM "
                "materialization via SRAM tiling.\n"
                "- **LoRA** freezes pretrained weights $W_0$ and learns low-rank updates "
                "$\\Delta W = BA$ with $r \\ll \\min(d, k)$ (often $r \\in \\{1,2,4,8\\}$), "
                "mergeable at zero inference latency."
            ),
        },
        {
            "title": "RAG vs Self-RAG vs GraphRAG Literature Matrix",
            "format_type": "literature_matrix",
            "docs": [d_rag, d_selfrag, d_graphrag],
            "markdown": (
                "| Architecture | Retrieval Trigger | Index Structure | Key Strength |\n"
                "| :--- | :--- | :--- | :--- |\n"
                "| Classic RAG (Lewis et al.) | Always top-k | Flat dense DPR index | "
                "Grounded factual QA |\n"
                "| Self-RAG (Asai et al.) | Adaptive reflection tokens | Flat passage index | "
                "Faithfulness & selective retrieval |\n"
                "| GraphRAG (Edge et al.) | Query-focused map-reduce | Entity graph + "
                "communities | Global corpus-wide synthesis |"
            ),
        },
        {
            "title": "Distributed Training & Inference Systems Breakdown",
            "format_type": "math_breakdown",
            "docs": [d_ray, d_alpa, d_paged],
            "markdown": (
                "## Systems Bottlenecks & Solutions\n"
                "1. **Dynamic Actor & Task Graphs (Ray):** Decouples lineage-tracked tasks "
                "from stateful GPU actors.\n"
                "2. **Automated Hybrid Parallelism (Alpa):** Combines intra-op SPMD ILP "
                "with inter-op pipeline DP.\n"
                "3. **KV-Cache Fragmentation (PagedAttention):** Maps logical KV blocks to "
                "non-contiguous physical pages."
            ),
        },
    ]

    lessons_created = 0
    for lspec in lesson_specs:
        if lspec["title"] in existing_lesson_titles:
            continue
        source_docs = [d for d in lspec["docs"] if d is not None]
        source_doc_ids = [str(d.id) for d in source_docs]
        source_note_ids = [
            str(seeded_note_ids_by_doc[d.id]) for d in source_docs if d.id in seeded_note_ids_by_doc
        ]
        attrs: list[dict[str, Any]] = []
        for d in source_docs:
            attrs.extend(_attr_for(d))
        lesson = StudyLessonModel(
            id=uuid4(),
            user_id=user_id,
            folder_id=lesson_folder.id,
            title=lspec["title"],
            format_type=lspec["format_type"],
            markdown_content=lspec["markdown"],
            source_note_ids=source_note_ids,
            source_document_ids=source_doc_ids,
            source_attributions=attrs,
        )
        db.add(lesson)
        lessons_created += 1

    # Seed 3 real LaTeX Drafts with real references.bib keys matching ingested papers
    existing_draft_titles = set(
        (await db.execute(select(DraftModel.title).where(DraftModel.user_id == user_id)))
        .scalars()
        .all()
    )
    draft_specs: list[dict[str, str]] = [
        {
            "title": "IO-Aware Attention and Paged KV-Cache Serving Synthesis",
            "content": (
                "\\documentclass{article}\n"
                "\\usepackage{booktabs,amsmath}\n"
                "\\title{IO-Aware Attention and Paged KV-Cache Serving Synthesis}\n"
                "\\begin{document}\n\\maketitle\n"
                "\\section{Introduction}\n"
                "Modern autoregressive Transformer serving \\cite{vaswani2017attention} faces "
                "two primary hardware bottlenecks: quadratic HBM I/O during attention "
                "\\cite{dao2022flashattention} and severe KV-cache memory fragmentation "
                "\\cite{kwon2023efficient}.\n"
                "\\section{Distributed Execution}\n"
                "Hybrid intra- and inter-operator partitioning \\cite{zheng2022alpa} built atop "
                "actor schedulers \\cite{moritz2018ray} scales throughput across clusters.\n"
                "\\bibliographystyle{plain}\n\\bibliography{references}\n\\end{document}\n"
            ),
            "bib_content": (
                "@inproceedings{vaswani2017attention,\n"
                "  title={Attention Is All You Need},\n"
                "  author={Vaswani, Ashish and Shazeer, Noam and Parmar, Niki},\n"
                "  booktitle={NeurIPS},\n  year={2017}\n}\n\n"
                "@inproceedings{dao2022flashattention,\n"
                "  title={FlashAttention: Fast and Memory-Efficient Exact Attention "
                "with IO-Awareness},\n"
                "  author={Dao, Tri and Fu, Daniel Y. and Ermon, Stefano and R{\\'e}, C.},\n"
                "  booktitle={NeurIPS},\n  year={2022}\n}\n\n"
                "@inproceedings{kwon2023efficient,\n"
                "  title={Efficient Memory Management for Large Language Model Serving "
                "with PagedAttention},\n"
                "  author={Kwon, Woosuk and Li, Zhuohan and Zhuang, Siyuan and Stoica, Ion},\n"
                "  booktitle={SOSP},\n  year={2023}\n}\n\n"
                "@inproceedings{zheng2022alpa,\n"
                "  title={Alpa: Automating Inter- and Intra-Operator Parallelism for "
                "Distributed Deep Learning},\n"
                "  author={Zheng, Lianmin and Li, Zhuohan and Zhang, Hao and Stoica, Ion},\n"
                "  booktitle={OSDI},\n  year={2022}\n}\n\n"
                "@inproceedings{moritz2018ray,\n"
                "  title={Ray: A Distributed Framework for Emerging AI Applications},\n"
                "  author={Moritz, Philipp and Nishihara, Robert and Stoica, Ion},\n"
                "  booktitle={OSDI},\n  year={2018}\n}\n"
            ),
        },
        {
            "title": "Adaptive and Graph-Structured Retrieval-Augmented Generation",
            "content": (
                "\\documentclass{article}\n"
                "\\usepackage{booktabs,amsmath}\n"
                "\\title{Adaptive and Graph-Structured Retrieval-Augmented Generation}\n"
                "\\begin{document}\n\\maketitle\n"
                "\\section{Background}\n"
                "Standard retrieval-augmented generation \\cite{lewis2020retrieval} "
                "conditions decoding on dense passage retrieval \\cite{karpukhin2020dense}, "
                "while adaptive self-reflection \\cite{asai2023selfrag} and hierarchical "
                "community summarization \\cite{edge2024graphrag} address faithfulness and "
                "global corpus sensemaking.\n"
                "\\bibliographystyle{plain}\n\\bibliography{references}\n\\end{document}\n"
            ),
            "bib_content": (
                "@inproceedings{lewis2020retrieval,\n"
                "  title={Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks},\n"
                "  author={Lewis, Patrick and Perez, Ethan and Piktus, Aleksandra},\n"
                "  booktitle={NeurIPS},\n  year={2020}\n}\n\n"
                "@inproceedings{karpukhin2020dense,\n"
                "  title={Dense Passage Retrieval for Open-Domain Question Answering},\n"
                "  author={Karpukhin, Vladimir and Oguz, Barlas and Min, Sewon},\n"
                "  booktitle={EMNLP},\n  year={2020}\n}\n\n"
                "@inproceedings{asai2023selfrag,\n"
                "  title={Self-RAG: Learning to Retrieve, Generate, and Critique "
                "through Self-Reflection},\n"
                "  author={Asai, Akari and Wu, Zeqiu and Wang, Yizhong},\n"
                "  booktitle={ICLR},\n  year={2024}\n}\n\n"
                "@article{edge2024graphrag,\n"
                "  title={From Local to Global: A Graph RAG Approach to "
                "Query-Focused Summarization},\n"
                "  author={Edge, Darren and Trinh, Ha and Cheng, Newman},\n"
                "  journal={arXiv preprint arXiv:2404.16130},\n  year={2024}\n}\n"
            ),
        },
        {
            "title": "Parameter-Efficient Adaptation and Repository-Scale Code Agents",
            "content": (
                "\\documentclass{article}\n"
                "\\usepackage{booktabs,amsmath}\n"
                "\\title{Parameter-Efficient Adaptation and Repository-Scale Code Agents}\n"
                "\\begin{document}\n\\maketitle\n"
                "\\section{Overview}\n"
                "Low-rank adaptation \\cite{hu2022lora} and quantized fine-tuning "
                "\\cite{dettmers2023qlora} enable domain specialization for code models "
                "evaluated on GitHub benchmarks \\cite{jimenez2024swebench} and "
                "agent-computer interfaces \\cite{yang2024sweagent}.\n"
                "\\bibliographystyle{plain}\n\\bibliography{references}\n\\end{document}\n"
            ),
            "bib_content": (
                "@inproceedings{hu2022lora,\n"
                "  title={LoRA: Low-Rank Adaptation of Large Language Models},\n"
                "  author={Hu, Edward J. and Shen, Yelong and Wallis, Phillip},\n"
                "  booktitle={ICLR},\n  year={2022}\n}\n\n"
                "@inproceedings{dettmers2023qlora,\n"
                "  title={QLoRA: Efficient Finetuning of Quantized LLMs},\n"
                "  author={Dettmers, Tim and Pagnoni, Artidoro and Zettlemoyer, Luke},\n"
                "  booktitle={NeurIPS},\n  year={2023}\n}\n\n"
                "@inproceedings{jimenez2024swebench,\n"
                "  title={SWE-bench: Can Language Models Resolve Real-World GitHub Issues?},\n"
                "  author={Jimenez, Carlos E. and Yang, John and Wettig, Alexander},\n"
                "  booktitle={ICLR},\n  year={2024}\n}\n\n"
                "@article{yang2024sweagent,\n"
                "  title={SWE-agent: Agent-Computer Interfaces Enable Automated "
                "Software Engineering},\n"
                "  author={Yang, John and Jimenez, Carlos E. and Narasimhan, Karthik},\n"
                "  journal={arXiv preprint arXiv:2405.15793},\n  year={2024}\n}\n"
            ),
        },
    ]

    drafts_created = 0
    for dspec in draft_specs:
        if dspec["title"] in existing_draft_titles:
            continue
        draft = DraftModel(
            id=uuid4(),
            user_id=user_id,
            title=dspec["title"],
            content=dspec["content"],
            bib_content=dspec["bib_content"],
            format="latex",
            template="article",
            version=1,
        )
        db.add(draft)
        drafts_created += 1

    await db.commit()
    return {
        "notes_created": notes_created,
        "lessons_created": lessons_created,
        "drafts_created": drafts_created,
    }


async def index_corpus_for_user(
    *,
    email: str,
    skip_embeddings: bool = False,
    max_graph_docs: int | None = None,
    seed_artifacts: bool = False,
) -> dict[str, Any]:
    """Backfill chunk/node embeddings, extract multi-section graphs, and seed artifacts."""
    if not skip_embeddings:
        exit_code = await backfill_chunk_embeddings(batch_size=128)
        if exit_code != 0:
            raise RuntimeError("backfill_chunk_embeddings failed.")

    embedding_service = None if skip_embeddings else EmbeddingService()
    graph_service = GraphExtractionService(embedding_service=embedding_service)
    rag_service = GraphRAGService(embedding_service=embedding_service)

    async with AsyncSessionLocal() as session:
        user = (
            await session.execute(select(UserModel).where(UserModel.email == email))
        ).scalar_one_or_none()
        if user is None:
            raise SystemExit(f"User with email {email!r} not found.")
        user_id = user.id
        user_email = user.email

        docs = list(
            (
                await session.execute(
                    select(DocumentModel)
                    .where(
                        DocumentModel.user_id == user_id,
                        DocumentModel.is_persistent.is_(True),
                    )
                    .order_by(DocumentModel.created_at.asc())
                )
            )
            .scalars()
            .all()
        )

        # Identify docs missing non-Paper graph nodes or missing edges
        doc_non_paper_rows = (
            await session.execute(
                select(GraphNodeModel.document_id, func.count(GraphNodeModel.id))
                .where(
                    GraphNodeModel.user_id == user_id,
                    GraphNodeModel.document_id.is_not(None),
                    GraphNodeModel.node_type != "Paper",
                )
                .group_by(GraphNodeModel.document_id)
            )
        ).all()
        non_paper_counts = {did: cnt for did, cnt in doc_non_paper_rows}

        doc_edge_rows = (
            await session.execute(
                select(GraphEdgeModel.document_id, func.count(GraphEdgeModel.id))
                .where(
                    GraphEdgeModel.user_id == user_id,
                    GraphEdgeModel.document_id.is_not(None),
                )
                .group_by(GraphEdgeModel.document_id)
            )
        ).all()
        edge_counts = {did: cnt for did, cnt in doc_edge_rows}

        pending_docs = [
            d for d in docs if non_paper_counts.get(d.id, 0) == 0 or edge_counts.get(d.id, 0) == 0
        ]
        if max_graph_docs is not None and max_graph_docs >= 0:
            pending_docs = pending_docs[:max_graph_docs]

        # Prepare sampled texts and run LLM extractions in bounded concurrent batches
        sem = asyncio.Semaphore(5)

        async def _extract_one(doc_id: UUID, sampled: str):
            async with sem:
                return await graph_service.extract_paper_entities(doc_id, sampled)

        docs_extracted = 0
        docs_failed = 0
        total_nodes_created = 0
        total_nodes_merged = 0
        total_edges_created = 0

        batch_size = 10
        for start in range(0, len(pending_docs), batch_size):
            batch_docs = pending_docs[start : start + batch_size]
            tasks_meta: list[tuple[UUID, str | None, asyncio.Task[Any]]] = []
            for doc in batch_docs:
                doc_id = doc.id
                doc_title = doc.title
                chunk_texts = list(
                    (
                        await session.execute(
                            select(DocumentChunkModel.content)
                            .where(
                                DocumentChunkModel.document_id == doc_id,
                                DocumentChunkModel.user_id == user_id,
                            )
                            .order_by(DocumentChunkModel.chunk_index.asc())
                        )
                    )
                    .scalars()
                    .all()
                )
                full_text = "\n\n".join(t for t in chunk_texts if t and t.strip()).strip()
                if not full_text:
                    continue
                sampled = GraphExtractionService.sample_multisection_text(
                    full_text, max_chars=18000
                )
                tasks_meta.append(
                    (doc_id, doc_title, asyncio.create_task(_extract_one(doc_id, sampled)))
                )

            for doc_id, doc_title, task in tasks_meta:
                try:
                    payload = await task
                    ingest_stats = await graph_service.ingest_paper_graph(
                        db=session,
                        user_id=user_id,
                        document_id=doc_id,
                        payload=payload,
                    )
                    await session.commit()
                    docs_extracted += 1
                    total_nodes_created += ingest_stats["nodes_created"]
                    total_nodes_merged += ingest_stats["nodes_merged"]
                    total_edges_created += ingest_stats["edges_created"]
                except Exception as exc:
                    await session.rollback()
                    docs_failed += 1
                    logger.warning(
                        "index_corpus.doc_graph_failed",
                        document_id=str(doc_id),
                        title=doc_title,
                        error=str(exc),
                    )

            logger.info(
                "index_corpus.batch_progress",
                completed=min(start + batch_size, len(pending_docs)),
                total_pending=len(pending_docs),
                docs_extracted=docs_extracted,
                total_edges_created=total_edges_created,
            )

        # Backfill ALL remaining NULL embeddings on graph_nodes (including Paper nodes)
        backfilled_graph_nodes = 0
        if not skip_embeddings:
            backfilled_graph_nodes = await graph_service.backfill_missing_node_embeddings(
                db=session,
                user_id=user_id,
                batch_size=128,
            )
            await session.commit()

        # Refresh folder community summaries for all 7 canonical folders + root
        folders = list(
            (await session.execute(select(FolderModel).where(FolderModel.user_id == user_id)))
            .scalars()
            .all()
        )
        summaries_refreshed = 0
        for folder in folders:
            await rag_service.refresh_folder_community_summary(
                db=session,
                user_id=user_id,
                folder_id=folder.id,
            )
            summaries_refreshed += 1
        await rag_service.refresh_folder_community_summary(
            db=session,
            user_id=user_id,
            folder_id=None,
        )
        await session.commit()
        await get_graph_cache_service().invalidate_user_graph(user_id)

        artifact_stats: dict[str, int] = {}
        if seed_artifacts:
            artifact_stats = await _seed_grounded_artifacts(session, user_id)

        return {
            "user_email": user_email,
            "persistent_docs_total": len(docs),
            "graph_docs_pending": len(pending_docs),
            "graph_docs_extracted": docs_extracted,
            "graph_docs_failed": docs_failed,
            "nodes_created": total_nodes_created,
            "nodes_merged": total_nodes_merged,
            "edges_created": total_edges_created,
            "backfilled_graph_nodes": backfilled_graph_nodes,
            "summaries_refreshed": summaries_refreshed,
            **artifact_stats,
        }


async def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Index VeriScholar corpus: chunk/node embeddings, multi-section graph "
            "extraction, community summaries, and grounded eval artifacts."
        )
    )
    parser.add_argument(
        "--email",
        default=DEFAULT_USER_EMAIL,
        help=f"Target user email (default: {DEFAULT_USER_EMAIL}).",
    )
    parser.add_argument(
        "--skip-embeddings",
        action="store_true",
        help="Skip chunk and graph node embedding backfill.",
    )
    parser.add_argument(
        "--max-graph-docs",
        type=int,
        default=None,
        help="Optional cap on number of documents to run graph extraction on.",
    )
    parser.add_argument(
        "--seed-artifacts",
        action="store_true",
        help=(
            "Seed grounded ResearchNotes (incl. 2 misconception notes), "
            "StudyLessons, and LaTeX Drafts."
        ),
    )
    args = parser.parse_args()
    result = await index_corpus_for_user(
        email=args.email,
        skip_embeddings=bool(args.skip_embeddings),
        max_graph_docs=args.max_graph_docs,
        seed_artifacts=bool(args.seed_artifacts),
    )
    print(result)


if __name__ == "__main__":
    asyncio.run(main())
