#!/usr/bin/env python3
"""Real landmark arXiv paper ingestion and account recovery CLI/service script.

Usage:
    uv run python apps/api/scripts/ingest_landmark_arxiv_papers.py --dry-run
    uv run python apps/api/scripts/ingest_landmark_arxiv_papers.py --execute --email u@example.com
    uv run python apps/api/scripts/ingest_landmark_arxiv_papers.py --execute --skip-arxiv-download
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import re
import sys
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

import httpx
import structlog

# Ensure monorepo api and core packages are on sys.path when executed directly
REPO_ROOT = Path(__file__).resolve().parents[3]
API_SRC = REPO_ROOT / "apps" / "api" / "src"
CORE_SRC = REPO_ROOT / "packages" / "core" / "src"
for path_entry in (API_SRC, CORE_SRC):
    if str(path_entry) not in sys.path:
        sys.path.insert(0, str(path_entry))

from api.adapters.chunk_extractor import PyMuPDFChunkExtractor  # noqa: E402
from api.core.config import settings  # noqa: E402
from api.db.models.blob import DocumentStorageBlobModel  # noqa: E402
from api.db.models.chunk import DocumentChunkModel  # noqa: E402
from api.db.models.document import DocumentModel  # noqa: E402
from api.db.models.folder import FolderModel  # noqa: E402
from api.db.models.graph import GraphEdgeModel, GraphNodeModel  # noqa: E402
from api.db.models.note import ResearchNoteModel  # noqa: E402
from api.db.models.reference import ReferenceItemModel  # noqa: E402
from api.db.models.session import ResearchSessionModel, SessionDocumentModel  # noqa: E402
from api.db.models.summary import DocumentSummaryModel  # noqa: E402
from api.db.models.user import UserModel  # noqa: E402
from api.db.session import AsyncSessionLocal  # noqa: E402
from api.services.document_service import validate_scholarly_pdf_quality  # noqa: E402
from api.services.folder_service import (  # noqa: E402
    CANONICAL_DOMAIN_FOLDERS,
    FolderService,
    classify_paper_domain,
)
from api.services.graph_cache_service import get_graph_cache_service  # noqa: E402
from api.services.metadata_extraction_service import MetadataExtractionService  # noqa: E402
from sqlalchemy import delete, or_, select, update  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

logger = structlog.get_logger("scripts.ingest_landmark_arxiv_papers")

DEFAULT_USER_EMAIL = "dev@verischolar.edu.vn"
DATA_PAPERS_DIR = REPO_ROOT / "data" / "papers"
PROMOTION_MIN_CHUNK_COUNT = 50
ARXIV_PDF_URL_TEMPLATE = "https://arxiv.org/pdf/{arxiv_id}.pdf"
ARXIV_USER_AGENT = "VeriScholar/1.0 (+https://verischolar.org; scholarly-corpus-ingestor)"

CURATED_ARXIV_LANDMARKS: list[dict[str, str]] = [
    # --- LLMs (17) ---
    {
        "arxiv_id": "1810.04805",
        "title": "BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding",
        "domain_hint": "LLMs",
    },
    {
        "arxiv_id": "2005.14165",
        "title": "Language Models are Few-Shot Learners",
        "domain_hint": "LLMs",
    },
    {
        "arxiv_id": "2106.09685",
        "title": "LoRA: Low-Rank Adaptation of Large Language Models",
        "domain_hint": "LLMs",
    },
    {
        "arxiv_id": "2201.11903",
        "title": "Chain-of-Thought Prompting Elicits Reasoning in Large Language Models",
        "domain_hint": "LLMs",
    },
    {
        "arxiv_id": "2305.18290",
        "title": "Direct Preference Optimization: Your Language Model is Secretly a Reward Model",
        "domain_hint": "LLMs",
    },
    {
        "arxiv_id": "1707.06347",
        "title": "Proximal Policy Optimization Algorithms",
        "domain_hint": "LLMs",
    },
    {
        "arxiv_id": "2210.03629",
        "title": "ReAct: Synergizing Reasoning and Acting in Language Models",
        "domain_hint": "LLMs",
    },
    {
        "arxiv_id": "1706.03762",
        "title": "Attention Is All You Need",
        "domain_hint": "LLMs",
    },
    {
        "arxiv_id": "2302.13971",
        "title": "LLaMA: Open and Efficient Foundation Language Models",
        "domain_hint": "LLMs",
    },
    {
        "arxiv_id": "2307.09288",
        "title": "Llama 2: Open Foundation and Fine-Tuned Chat Models",
        "domain_hint": "LLMs",
    },
    {
        "arxiv_id": "2203.02155",
        "title": "Training language models to follow instructions with human feedback",
        "domain_hint": "LLMs",
    },
    {
        "arxiv_id": "2305.14314",
        "title": "QLoRA: Efficient Finetuning of Quantized LLMs",
        "domain_hint": "LLMs",
    },
    {
        "arxiv_id": "2312.00752",
        "title": "Mamba: Linear-Time Sequence Modeling with Selective State Spaces",
        "domain_hint": "LLMs",
    },
    {
        "arxiv_id": "2401.04088",
        "title": "Mixtral of Experts",
        "domain_hint": "LLMs",
    },
    {
        "arxiv_id": "2405.04434",
        "title": (
            "DeepSeek-V2: A Strong, Economical, and Efficient Mixture-of-Experts Language Model"
        ),
        "domain_hint": "LLMs",
    },
    {
        "arxiv_id": "2212.08073",
        "title": "Constitutional AI: Harmlessness from AI Feedback",
        "domain_hint": "LLMs",
    },
    {
        "arxiv_id": "2104.09864",
        "title": "RoFormer: Enhanced Transformer with Rotary Position Embedding",
        "domain_hint": "LLMs",
    },
    # --- RAG (18) ---
    {
        "arxiv_id": "2005.11401",
        "title": "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks",
        "domain_hint": "RAG",
    },
    {
        "arxiv_id": "2310.11511",
        "title": "Self-RAG: Learning to Retrieve, Generate, and Critique through Self-Reflection",
        "domain_hint": "RAG",
    },
    {
        "arxiv_id": "2004.04906",
        "title": "Dense Passage Retrieval for Open-Domain Question Answering",
        "domain_hint": "RAG",
    },
    {
        "arxiv_id": "2004.12832",
        "title": (
            "ColBERT: Efficient and Effective Passage Search via Contextualized "
            "Late Interaction over BERT"
        ),
        "domain_hint": "RAG",
    },
    {
        "arxiv_id": "2112.01488",
        "title": "ColBERTv2: Effective and Efficient Retrieval via Lightweight Late Interaction",
        "domain_hint": "RAG",
    },
    {
        "arxiv_id": "2404.16130",
        "title": "From Local to Global: A Graph RAG Approach to Query-Focused Summarization",
        "domain_hint": "RAG",
    },
    {
        "arxiv_id": "2212.10496",
        "title": "Precise Zero-Shot Dense Retrieval without Relevance Labels",
        "domain_hint": "RAG",
    },
    {
        "arxiv_id": "2104.08663",
        "title": (
            "BEIR: A Heterogenous Benchmark for Zero-shot Evaluation of "
            "Information Retrieval Models"
        ),
        "domain_hint": "RAG",
    },
    {
        "arxiv_id": "2309.07597",
        "title": "C-Pack: Packed Resources For General Chinese Embeddings",
        "domain_hint": "RAG",
    },
    {
        "arxiv_id": "2201.10005",
        "title": "Text and Code Embeddings by Contrastive Pre-Training",
        "domain_hint": "RAG",
    },
    {
        "arxiv_id": "2305.06983",
        "title": "Active Retrieval Augmented Generation",
        "domain_hint": "RAG",
    },
    {
        "arxiv_id": "2401.15884",
        "title": "Corrective Retrieval Augmented Generation",
        "domain_hint": "RAG",
    },
    {
        "arxiv_id": "2002.08909",
        "title": "REALM: Retrieval-Augmented Language Model Pre-Training",
        "domain_hint": "RAG",
    },
    {
        "arxiv_id": "2112.04426",
        "title": "Improving language models by retrieving from trillions of tokens",
        "domain_hint": "RAG",
    },
    {
        "arxiv_id": "2208.03299",
        "title": "Atlas: Few-shot Learning with Retrieval Augmented Language Models",
        "domain_hint": "RAG",
    },
    {
        "arxiv_id": "2401.18059",
        "title": "RAPTOR: Recursive Abstractive Processing for Tree-Organized Retrieval",
        "domain_hint": "RAG",
    },
    {
        "arxiv_id": "2312.10997",
        "title": "Retrieval-Augmented Generation for Large Language Models: A Survey",
        "domain_hint": "RAG",
    },
    {
        "arxiv_id": "2007.01282",
        "title": (
            "Leveraging Passage Retrieval with Generative Models for Open Domain Question Answering"
        ),
        "domain_hint": "RAG",
    },
    # --- Computer Vision (18) ---
    {
        "arxiv_id": "2010.11929",
        "title": "An Image is Worth 16x16 Words: Transformers for Image Recognition at Scale",
        "domain_hint": "Computer Vision",
    },
    {
        "arxiv_id": "2006.11239",
        "title": "Denoising Diffusion Probabilistic Models",
        "domain_hint": "Computer Vision",
    },
    {
        "arxiv_id": "2103.00020",
        "title": "Learning Transferable Visual Models From Natural Language Supervision",
        "domain_hint": "Computer Vision",
    },
    {
        "arxiv_id": "2304.02643",
        "title": "Segment Anything",
        "domain_hint": "Computer Vision",
    },
    {
        "arxiv_id": "2003.08934",
        "title": "NeRF: Representing Scenes as Neural Radiance Fields for View Synthesis",
        "domain_hint": "Computer Vision",
    },
    {
        "arxiv_id": "2112.10752",
        "title": "High-Resolution Image Synthesis with Latent Diffusion Models",
        "domain_hint": "Computer Vision",
    },
    {
        "arxiv_id": "1703.06870",
        "title": "Mask R-CNN",
        "domain_hint": "Computer Vision",
    },
    {
        "arxiv_id": "2405.14458",
        "title": "YOLOv10: Real-Time End-to-End Object Detection",
        "domain_hint": "Computer Vision",
    },
    {
        "arxiv_id": "1506.02640",
        "title": "You Only Look Once: Unified, Real-Time Object Detection",
        "domain_hint": "Computer Vision",
    },
    {
        "arxiv_id": "2103.14030",
        "title": "Swin Transformer: Hierarchical Vision Transformer using Shifted Windows",
        "domain_hint": "Computer Vision",
    },
    {
        "arxiv_id": "2308.04079",
        "title": "3D Gaussian Splatting for Real-Time Radiance Field Rendering",
        "domain_hint": "Computer Vision",
    },
    {
        "arxiv_id": "2204.14198",
        "title": "Flamingo: a Visual Language Model for Few-Shot Learning",
        "domain_hint": "Computer Vision",
    },
    {
        "arxiv_id": "2301.12597",
        "title": (
            "BLIP-2: Bootstrapping Language-Image Pre-training with Frozen "
            "Image Encoders and Large Language Models"
        ),
        "domain_hint": "Computer Vision",
    },
    {
        "arxiv_id": "2304.08485",
        "title": "Visual Instruction Tuning",
        "domain_hint": "Computer Vision",
    },
    {
        "arxiv_id": "2104.14294",
        "title": "Emerging Properties in Self-Supervised Vision Transformers",
        "domain_hint": "Computer Vision",
    },
    {
        "arxiv_id": "2111.06377",
        "title": "Masked Autoencoders Are Scalable Vision Learners",
        "domain_hint": "Computer Vision",
    },
    {
        "arxiv_id": "2005.12872",
        "title": "End-to-End Object Detection with Transformers",
        "domain_hint": "Computer Vision",
    },
    {
        "arxiv_id": "2302.05543",
        "title": "Adding Conditional Control to Text-to-Image Diffusion Models",
        "domain_hint": "Computer Vision",
    },
    # --- AI Systems (17) ---
    {
        "arxiv_id": "2205.14135",
        "title": "FlashAttention: Fast and Memory-Efficient Exact Attention with IO-Awareness",
        "domain_hint": "AI Systems",
    },
    {
        "arxiv_id": "2309.06180",
        "title": "Efficient Memory Management for Large Language Model Serving with PagedAttention",
        "domain_hint": "AI Systems",
    },
    {
        "arxiv_id": "2307.08691",
        "title": "FlashAttention-2: Faster Attention with Better Parallelism and Work Partitioning",
        "domain_hint": "AI Systems",
    },
    {
        "arxiv_id": "1909.08053",
        "title": (
            "Megatron-LM: Training Multi-Billion Parameter Language Models Using Model Parallelism"
        ),
        "domain_hint": "AI Systems",
    },
    {
        "arxiv_id": "1910.02054",
        "title": "ZeRO: Memory Optimizations Toward Training Trillion Parameter Models",
        "domain_hint": "AI Systems",
    },
    {
        "arxiv_id": "2211.17192",
        "title": "Fast Inference from Transformers via Speculative Decoding",
        "domain_hint": "AI Systems",
    },
    {
        "arxiv_id": "2306.14048",
        "title": (
            "H2O: Heavy-Hitter Oracle for Efficient Generative Inference of Large Language Models"
        ),
        "domain_hint": "AI Systems",
    },
    {
        "arxiv_id": "2211.10438",
        "title": (
            "SmoothQuant: Accurate and Efficient Post-Training Quantization for "
            "Large Language Models"
        ),
        "domain_hint": "AI Systems",
    },
    {
        "arxiv_id": "2306.00978",
        "title": "AWQ: Activation-aware Weight Quantization for LLM Compression and Acceleration",
        "domain_hint": "AI Systems",
    },
    {
        "arxiv_id": "2210.17323",
        "title": (
            "GPTQ: Accurate Post-Training Quantization for Generative Pre-trained Transformers"
        ),
        "domain_hint": "AI Systems",
    },
    {
        "arxiv_id": "2309.17453",
        "title": "Efficient Streaming Language Models with Attention Sinks",
        "domain_hint": "AI Systems",
    },
    {
        "arxiv_id": "2312.07104",
        "title": "SGLang: Efficient Execution of Structured Language Model Programs",
        "domain_hint": "AI Systems",
    },
    {
        "arxiv_id": "2305.13245",
        "title": (
            "GQA: Training Generalized Multi-Query Transformer Models from Multi-Head Checkpoints"
        ),
        "domain_hint": "AI Systems",
    },
    {
        "arxiv_id": "1911.02150",
        "title": "Fast Transformer Decoding: One Write-Head is All You Need",
        "domain_hint": "AI Systems",
    },
    {
        "arxiv_id": "2401.08671",
        "title": (
            "DeepSpeed-FastGen: High-throughput Text Generation for LLMs via "
            "MII and DeepSpeed-Inference"
        ),
        "domain_hint": "AI Systems",
    },
    {
        "arxiv_id": "2208.07339",
        "title": "LLM.int8(): 8-bit Matrix Multiplication for Transformers at Scale",
        "domain_hint": "AI Systems",
    },
    {
        "arxiv_id": "2407.08608",
        "title": "FlashAttention-3: Fast and Accurate Attention with Asynchrony and Low-precision",
        "domain_hint": "AI Systems",
    },
    # --- Graph ML (18) ---
    {
        "arxiv_id": "1609.02907",
        "title": "Semi-Supervised Classification with Graph Convolutional Networks",
        "domain_hint": "Graph ML",
    },
    {
        "arxiv_id": "1710.10903",
        "title": "Graph Attention Networks",
        "domain_hint": "Graph ML",
    },
    {
        "arxiv_id": "1706.02216",
        "title": "Inductive Representation Learning on Large Graphs",
        "domain_hint": "Graph ML",
    },
    {
        "arxiv_id": "1810.00826",
        "title": "How Powerful are Graph Neural Networks?",
        "domain_hint": "Graph ML",
    },
    {
        "arxiv_id": "1902.10197",
        "title": "RotatE: Knowledge Graph Embedding by Relational Rotation in Complex Space",
        "domain_hint": "Graph ML",
    },
    {
        "arxiv_id": "1606.06357",
        "title": "Complex Embeddings for Simple Link Prediction",
        "domain_hint": "Graph ML",
    },
    {
        "arxiv_id": "1703.06103",
        "title": "Modeling Relational Data with Graph Convolutional Networks",
        "domain_hint": "Graph ML",
    },
    {
        "arxiv_id": "1905.07953",
        "title": (
            "Cluster-GCN: An Efficient Algorithm for Training Deep and Large "
            "Graph Convolutional Networks"
        ),
        "domain_hint": "Graph ML",
    },
    {
        "arxiv_id": "1607.00653",
        "title": "node2vec: Scalable Feature Learning for Networks",
        "domain_hint": "Graph ML",
    },
    {
        "arxiv_id": "1403.6652",
        "title": "DeepWalk: Online Learning of Social Representations",
        "domain_hint": "Graph ML",
    },
    {
        "arxiv_id": "1704.01212",
        "title": "Neural Message Passing for Quantum Chemistry",
        "domain_hint": "Graph ML",
    },
    {
        "arxiv_id": "1611.07308",
        "title": "Variational Graph Auto-Encoders",
        "domain_hint": "Graph ML",
    },
    {
        "arxiv_id": "2005.00687",
        "title": "Open Graph Benchmark: Datasets for Machine Learning on Graphs",
        "domain_hint": "Graph ML",
    },
    {
        "arxiv_id": "2106.05234",
        "title": "Do Transformers Really Perform Bad for Graph Representation?",
        "domain_hint": "Graph ML",
    },
    {
        "arxiv_id": "1809.10341",
        "title": "Deep Graph Infomax",
        "domain_hint": "Graph ML",
    },
    {
        "arxiv_id": "1903.03894",
        "title": "GNNExplainer: Generating Explanations for Graph Neural Networks",
        "domain_hint": "Graph ML",
    },
    {
        "arxiv_id": "2105.14491",
        "title": "How Attentive are Graph Attention Networks?",
        "domain_hint": "Graph ML",
    },
    {
        "arxiv_id": "1907.04931",
        "title": "GraphSAINT: Graph Sampling Based Inductive Learning Method",
        "domain_hint": "Graph ML",
    },
    # --- Distributed Systems (17) ---
    {
        "arxiv_id": "1712.05889",
        "title": "Ray: A Distributed Framework for Emerging AI Applications",
        "domain_hint": "Distributed Systems",
    },
    {
        "arxiv_id": "2201.12023",
        "title": (
            "Alpa: Automating Inter- and Intra-Operator Parallelism for Distributed Deep Learning"
        ),
        "domain_hint": "Distributed Systems",
    },
    {
        "arxiv_id": "1802.05799",
        "title": "Horovod: fast and easy distributed deep learning in TensorFlow",
        "domain_hint": "Distributed Systems",
    },
    {
        "arxiv_id": "1811.06965",
        "title": "GPipe: Efficient Training of Giant Neural Networks using Pipeline Parallelism",
        "domain_hint": "Distributed Systems",
    },
    {
        "arxiv_id": "2303.06865",
        "title": (
            "FlexGen: High-Throughput Generative Inference of Large Language Models "
            "with a Single GPU"
        ),
        "domain_hint": "Distributed Systems",
    },
    {
        "arxiv_id": "2401.09670",
        "title": (
            "DistServe: Disaggregating Prefill and Decoding for Goodput-optimized "
            "Large Language Model Serving"
        ),
        "domain_hint": "Distributed Systems",
    },
    {
        "arxiv_id": "2403.02310",
        "title": "Taming Throughput-Latency Tradeoff in LLM Inference with Sarathi-Serve",
        "domain_hint": "Distributed Systems",
    },
    {
        "arxiv_id": "1812.03651",
        "title": "Serverless Computing: One Step Forward, Two Steps Back",
        "domain_hint": "Distributed Systems",
    },
    {
        "arxiv_id": "1603.04467",
        "title": "TensorFlow: Large-Scale Machine Learning on Heterogeneous Distributed Systems",
        "domain_hint": "Distributed Systems",
    },
    {
        "arxiv_id": "2006.09503",
        "title": "Memory-Efficient Pipeline-Parallel DNN Training",
        "domain_hint": "Distributed Systems",
    },
    {
        "arxiv_id": "2203.12533",
        "title": "Pathways: Asynchronous Distributed Dataflow for ML",
        "domain_hint": "Distributed Systems",
    },
    {
        "arxiv_id": "2402.15627",
        "title": "MegaScale: Scaling Large Language Model Training to More Than 10,000 GPUs",
        "domain_hint": "Distributed Systems",
    },
    {
        "arxiv_id": "1806.03377",
        "title": "PipeDream: Fast and Efficient Pipeline Parallel DNN Training",
        "domain_hint": "Distributed Systems",
    },
    {
        "arxiv_id": "2104.04473",
        "title": "Efficient Large-Scale Language Model Training on GPU Clusters Using Megatron-LM",
        "domain_hint": "Distributed Systems",
    },
    {
        "arxiv_id": "2205.05198",
        "title": "Reducing Activation Recomputation in Large Transformer Models",
        "domain_hint": "Distributed Systems",
    },
    {
        "arxiv_id": "2308.16369",
        "title": "SARATHI: Efficient LLM Inference by Piggybacking Decodes with Chunked Prefills",
        "domain_hint": "Distributed Systems",
    },
    {
        "arxiv_id": "2401.11181",
        "title": (
            "Inference without Interference: Disaggregate LLM Inference for "
            "Mixed Downstream Workloads"
        ),
        "domain_hint": "Distributed Systems",
    },
    # --- Software Engineering (18) ---
    {
        "arxiv_id": "2107.03374",
        "title": "Evaluating Large Language Models Trained on Code",
        "domain_hint": "Software Engineering",
    },
    {
        "arxiv_id": "2002.08155",
        "title": "CodeBERT: A Pre-Trained Model for Programming and Natural Languages",
        "domain_hint": "Software Engineering",
    },
    {
        "arxiv_id": "2009.08366",
        "title": "GraphCodeBERT: Pre-training Code Representations with Data Flow",
        "domain_hint": "Software Engineering",
    },
    {
        "arxiv_id": "2305.06161",
        "title": "StarCoder: may the source be with you!",
        "domain_hint": "Software Engineering",
    },
    {
        "arxiv_id": "2308.12950",
        "title": "Code Llama: Open Foundation Models for Code",
        "domain_hint": "Software Engineering",
    },
    {
        "arxiv_id": "2310.06770",
        "title": "SWE-bench: Can Language Models Resolve Real-World GitHub Issues?",
        "domain_hint": "Software Engineering",
    },
    {
        "arxiv_id": "2405.15793",
        "title": "SWE-agent: Agent-Computer Interfaces Enable Automated Software Engineering",
        "domain_hint": "Software Engineering",
    },
    {
        "arxiv_id": "2203.07814",
        "title": "Competition-Level Code Generation with AlphaCode",
        "domain_hint": "Software Engineering",
    },
    {
        "arxiv_id": "2204.05999",
        "title": "InCoder: A Generative Model for Code Infilling and Synthesis",
        "domain_hint": "Software Engineering",
    },
    {
        "arxiv_id": "2401.14196",
        "title": (
            "DeepSeek-Coder: When the Large Language Model Meets Programming -- "
            "The Rise of Code Intelligence"
        ),
        "domain_hint": "Software Engineering",
    },
    {
        "arxiv_id": "2402.19173",
        "title": "StarCoder 2 and The Stack v2: The Next Generation",
        "domain_hint": "Software Engineering",
    },
    {
        "arxiv_id": "2404.05427",
        "title": "AutoCodeRover: Autonomous Program Improvement",
        "domain_hint": "Software Engineering",
    },
    {
        "arxiv_id": "2303.17568",
        "title": (
            "CodeGeeX: A Pre-Trained Model for Code Generation with Multilingual "
            "Benchmarking on HumanEval-X"
        ),
        "domain_hint": "Software Engineering",
    },
    {
        "arxiv_id": "2109.00859",
        "title": (
            "CodeT5: Identifier-aware Unified Pre-trained Encoder-Decoder Models "
            "for Code Understanding and Generation"
        ),
        "domain_hint": "Software Engineering",
    },
    {
        "arxiv_id": "2306.08568",
        "title": "WizardCoder: Empowering Code Large Language Models with Evol-Instruct",
        "domain_hint": "Software Engineering",
    },
    {
        "arxiv_id": "2312.02120",
        "title": "Magicoder: Empowering Code Generation with OSS-Instruct",
        "domain_hint": "Software Engineering",
    },
    {
        "arxiv_id": "2108.07732",
        "title": "Program Synthesis with Large Language Models",
        "domain_hint": "Software Engineering",
    },
    {
        "arxiv_id": "2207.10397",
        "title": "CodeT: Code Generation with Generated Tests",
        "domain_hint": "Software Engineering",
    },
]


def _normalize_title(title: str | None) -> str:
    """Normalize a paper title for case- and whitespace-insensitive deduplication."""
    if not title:
        return ""
    return re.sub(r"\s+", " ", title.strip().lower())


def _extract_doc_arxiv_id(doc: DocumentModel) -> str | None:
    """Extract an arXiv identifier from document metadata, DOI, or filename if present."""
    parsed = doc.parsed_metadata or {}
    if isinstance(parsed, dict) and parsed.get("arxiv_id"):
        return str(parsed["arxiv_id"]).strip()
    if doc.doi and "arxiv." in doc.doi.lower():
        match = re.search(r"arxiv\.([0-9]{4}\.[0-9]{4,5})", doc.doi, re.IGNORECASE)
        if match:
            return match.group(1)
    if doc.filename:
        match = re.search(r"([0-9]{4}\.[0-9]{4,5})", doc.filename)
        if match:
            return match.group(1)
    return None


def _ensure_cas_blob(content_bytes: bytes, blobs_dir: Path) -> tuple[str, str, int]:
    """Save binary PDF bytes into CAS layout {blobs_dir}/{h[:2]}/{h[2:4]}/{h}."""
    content_hash = hashlib.sha256(content_bytes).hexdigest()
    storage_subpath = Path(content_hash[:2]) / content_hash[2:4] / content_hash
    target_path = blobs_dir / storage_subpath
    target_path.parent.mkdir(parents=True, exist_ok=True)
    if not target_path.exists():
        target_path.write_bytes(content_bytes)
    return content_hash, str(storage_subpath), len(content_bytes)


async def _default_arxiv_fetcher(arxiv_id: str) -> bytes | None:
    """Download a full PDF from arXiv with polite retry/backoff on 429/503."""
    url = ARXIV_PDF_URL_TEMPLATE.format(arxiv_id=arxiv_id)
    headers = {"User-Agent": ARXIV_USER_AGENT}
    max_attempts = 3
    for attempt in range(1, max_attempts + 1):
        try:
            async with httpx.AsyncClient(
                follow_redirects=True,
                timeout=45.0,
                headers=headers,
            ) as client:
                response = await client.get(url)
                if response.status_code in (429, 503):
                    retry_after = response.headers.get("retry-after")
                    try:
                        delay = (
                            max(1.0, min(15.0, float(retry_after)))
                            if retry_after
                            else 2.0 * attempt
                        )
                    except ValueError:
                        delay = 2.0 * attempt
                    logger.warning(
                        "arxiv.rate_limited_retrying",
                        arxiv_id=arxiv_id,
                        status_code=response.status_code,
                        attempt=attempt,
                        delay_seconds=delay,
                    )
                    if attempt < max_attempts:
                        await asyncio.sleep(delay)
                        continue
                    return None
                if response.status_code != 200 or not response.content:
                    logger.warning(
                        "arxiv.fetch_non_200",
                        arxiv_id=arxiv_id,
                        url=url,
                        status_code=response.status_code,
                    )
                    return None
                return response.content
        except Exception as exc:
            logger.warning(
                "arxiv.fetch_failed",
                arxiv_id=arxiv_id,
                url=url,
                attempt=attempt,
                error=str(exc),
            )
            if attempt < max_attempts:
                await asyncio.sleep(0.05)
                continue
            return None
    return None


async def _ensure_paper_graph_node(
    db: AsyncSession,
    *,
    user_id: UUID,
    doc: DocumentModel,
    domain_name: str,
) -> None:
    """Ensure a canonical Paper node exists in graph_nodes for a persistent document."""
    doc_title = (doc.title or doc.filename or "").strip()
    if not doc_title:
        return
    existing_node = (
        (
            await db.execute(
                select(GraphNodeModel).where(
                    GraphNodeModel.user_id == user_id,
                    GraphNodeModel.node_type == "Paper",
                    or_(
                        GraphNodeModel.document_id == doc.id,
                        GraphNodeModel.canonical_name == doc_title.lower()[:255],
                    ),
                )
            )
        )
        .scalars()
        .first()
    )
    if existing_node is not None:
        return

    db.add(
        GraphNodeModel(
            id=uuid4(),
            user_id=user_id,
            document_id=doc.id,
            node_type="Paper",
            canonical_name=doc_title.lower()[:255],
            display_name=doc_title[:255],
            metadata_json={
                "group": "paper",
                "year": doc.publication_year,
                "authors": doc.authors or [],
                "folder_id": str(doc.folder_id) if doc.folder_id else None,
                "folder_name": domain_name,
            },
        )
    )
    await db.flush()


async def _repoint_and_delete_duplicate_document(
    db: AsyncSession,
    *,
    user_id: UUID,
    duplicate_doc: DocumentModel,
    canonical_doc: DocumentModel,
) -> None:
    """Repoint all foreign keys from duplicate_doc to canonical_doc, then delete duplicate_doc."""
    # 1. Repoint SessionDocumentModel links without violating composite PK (session_id, document_id)
    dup_session_docs = list(
        (
            await db.execute(
                select(SessionDocumentModel).where(
                    SessionDocumentModel.document_id == duplicate_doc.id
                )
            )
        )
        .scalars()
        .all()
    )
    for sd in dup_session_docs:
        canonical_exists = (
            await db.execute(
                select(SessionDocumentModel).where(
                    SessionDocumentModel.session_id == sd.session_id,
                    SessionDocumentModel.document_id == canonical_doc.id,
                )
            )
        ).scalar_one_or_none()
        if canonical_exists is not None:
            await db.execute(
                delete(SessionDocumentModel).where(
                    SessionDocumentModel.session_id == sd.session_id,
                    SessionDocumentModel.document_id == duplicate_doc.id,
                )
            )
        else:
            await db.execute(
                update(SessionDocumentModel)
                .where(
                    SessionDocumentModel.session_id == sd.session_id,
                    SessionDocumentModel.document_id == duplicate_doc.id,
                )
                .values(document_id=canonical_doc.id)
            )

    # 2. Repoint ResearchSessionModel.active_document_id
    await db.execute(
        update(ResearchSessionModel)
        .where(
            ResearchSessionModel.user_id == user_id,
            ResearchSessionModel.active_document_id == duplicate_doc.id,
        )
        .values(active_document_id=canonical_doc.id)
    )

    # 3. Repoint ResearchNoteModel rows (preserve manual notes, clear deleted chunk FK)
    dup_notes = list(
        (
            await db.execute(
                select(ResearchNoteModel).where(
                    ResearchNoteModel.user_id == user_id,
                    ResearchNoteModel.document_id == duplicate_doc.id,
                )
            )
        )
        .scalars()
        .all()
    )
    for note in dup_notes:
        note.document_id = canonical_doc.id
        note.chunk_id = None
        if isinstance(note.frozen_snapshot, dict):
            updated_snapshot = dict(note.frozen_snapshot)
            updated_snapshot["document_id"] = str(canonical_doc.id)
            if canonical_doc.title:
                updated_snapshot.setdefault("document_title", canonical_doc.title)
            note.frozen_snapshot = updated_snapshot
        db.add(note)
    await db.flush()

    # 4. Repoint ReferenceItemModel resolved pointers and remove duplicate's own references
    await db.execute(
        update(ReferenceItemModel)
        .where(
            ReferenceItemModel.user_id == user_id,
            ReferenceItemModel.resolved_document_id == duplicate_doc.id,
        )
        .values(resolved_document_id=canonical_doc.id)
    )
    await db.execute(
        delete(ReferenceItemModel).where(ReferenceItemModel.document_id == duplicate_doc.id)
    )

    # 5. Reconcile GraphNodeModel / GraphEdgeModel references
    canonical_paper_node = (
        (
            await db.execute(
                select(GraphNodeModel).where(
                    GraphNodeModel.user_id == user_id,
                    GraphNodeModel.document_id == canonical_doc.id,
                    GraphNodeModel.node_type == "Paper",
                )
            )
        )
        .scalars()
        .first()
    )
    dup_nodes = list(
        (
            await db.execute(
                select(GraphNodeModel).where(
                    GraphNodeModel.user_id == user_id,
                    GraphNodeModel.document_id == duplicate_doc.id,
                )
            )
        )
        .scalars()
        .all()
    )
    dup_paper_node_ids: list[UUID] = []
    for node in dup_nodes:
        if node.node_type == "Paper" and canonical_paper_node is not None:
            dup_paper_node_ids.append(node.id)
        else:
            node.document_id = canonical_doc.id
            db.add(node)
    if dup_paper_node_ids:
        await db.execute(
            delete(GraphEdgeModel).where(
                or_(
                    GraphEdgeModel.source_node_id.in_(dup_paper_node_ids),
                    GraphEdgeModel.target_node_id.in_(dup_paper_node_ids),
                )
            )
        )
        await db.execute(delete(GraphNodeModel).where(GraphNodeModel.id.in_(dup_paper_node_ids)))

    await db.execute(
        update(GraphEdgeModel)
        .where(
            GraphEdgeModel.user_id == user_id,
            GraphEdgeModel.document_id == duplicate_doc.id,
        )
        .values(document_id=canonical_doc.id)
    )

    # 6. Delete duplicate's summaries, chunks, and document row
    await db.execute(
        delete(DocumentSummaryModel).where(DocumentSummaryModel.document_id == duplicate_doc.id)
    )
    await db.execute(
        delete(DocumentChunkModel).where(DocumentChunkModel.document_id == duplicate_doc.id)
    )
    await db.execute(delete(DocumentModel).where(DocumentModel.id == duplicate_doc.id))
    await db.flush()


async def _ingest_validated_pdf(
    db: AsyncSession,
    *,
    user_id: UUID,
    pdf_bytes: bytes,
    page_count: int,
    filename: str,
    fallback_title: str,
    blobs_dir: Path,
    folder_by_name: dict[str, UUID],
    extractor: PyMuPDFChunkExtractor,
    domain_hint: str | None = None,
    arxiv_id: str | None = None,
    prefer_fallback_if_generic: bool = False,
) -> DocumentModel:
    """Persist CAS blob, metadata, chunks, DocumentModel, and Paper graph node for a valid PDF."""
    chash, spath, fsize = _ensure_cas_blob(pdf_bytes, blobs_dir)

    blob = (
        await db.execute(
            select(DocumentStorageBlobModel).where(DocumentStorageBlobModel.content_hash == chash)
        )
    ).scalar_one_or_none()
    if blob is None:
        blob = DocumentStorageBlobModel(
            id=uuid4(),
            content_hash=chash,
            storage_path=spath,
            file_size_bytes=fsize,
            ref_count=1,
            status="ready",
        )
        db.add(blob)
        await db.flush()
    else:
        blob.ref_count += 1

    try:
        meta = await MetadataExtractionService.extract_sync_tiers([pdf_bytes], filename=filename)
    except Exception:
        meta = None

    extracted_title = meta.title.strip() if (meta and meta.title) else ""
    generic_titles = {
        "",
        _normalize_title(Path(filename).stem),
        _normalize_title(arxiv_id),
    }
    if prefer_fallback_if_generic and (
        _normalize_title(extracted_title) in generic_titles or len(extracted_title) < 8
    ):
        doc_title = fallback_title
    else:
        doc_title = extracted_title or fallback_title

    def _clean_text(val: str | None) -> str | None:
        return val.replace("\x00", "") if isinstance(val, str) else val

    doc_title = (_clean_text(doc_title) or fallback_title).strip()
    doc_authors = _clean_text(meta.authors) if (meta and meta.authors) else None
    doc_year = meta.publication_year if meta else None
    fallback_doi = f"10.48550/arXiv.{arxiv_id}" if arxiv_id else None
    doc_doi = _clean_text(meta.doi) if (meta and meta.doi) else fallback_doi
    clean_filename = (_clean_text(filename) or "paper.pdf")[:255]

    domain_name = classify_paper_domain(
        doc_title,
        current_folder_name=domain_hint,
        prefer_folder_hint=bool(domain_hint),
    )
    target_folder_id = folder_by_name.get(domain_name)

    doc_id = uuid4()
    extracted_chunks = extractor.extract_chunks(pdf_bytes, doc_id, 512, 50)
    parsed_metadata = (
        {"arxiv_id": arxiv_id, "curated_title": fallback_title, "source": "arxiv_landmark"}
        if arxiv_id
        else {"source": "local_data_papers"}
    )

    new_doc = DocumentModel(
        id=doc_id,
        user_id=user_id,
        blob_id=blob.id,
        folder_id=target_folder_id,
        filename=clean_filename,
        title=doc_title,
        authors=doc_authors,
        publication_year=doc_year,
        doi=doc_doi,
        content_hash=chash,
        file_size_bytes=fsize,
        page_count=page_count,
        chunk_count=len(extracted_chunks),
        parsed_metadata=parsed_metadata,
        status="completed",
        stage="completed",
        progress=100,
        is_persistent=True,
        access_status="open_access_pdf",
    )
    db.add(new_doc)
    await db.flush()

    for ec in extracted_chunks:
        db.add(
            DocumentChunkModel(
                id=ec.id,
                user_id=user_id,
                document_id=doc_id,
                chunk_index=ec.chunk_index,
                page_number=ec.page_number,
                content=(_clean_text(ec.content) or ""),
                bounding_boxes=_clean_text(ec.bounding_boxes_raw),
                token_count=ec.token_count,
            )
        )
    await db.flush()

    await _ensure_paper_graph_node(db, user_id=user_id, doc=new_doc, domain_name=domain_name)
    return new_doc


def _compute_folder_quotas(
    current_counts: dict[str, int],
    target_total: int,
) -> dict[str, int]:
    """Compute balanced target document counts across the 7 canonical domain folders."""
    canonical_names = [entry["name"] for entry in CANONICAL_DOMAIN_FOLDERS]
    num_folders = len(canonical_names)
    base_quota = target_total // num_folders
    remainder = target_total % num_folders

    # Give +1 remainder slots first to folders that already have higher existing counts
    # (without exceeding base_quota + 1), breaking ties by canonical order.
    ranked = sorted(
        canonical_names,
        key=lambda name: (
            -min(current_counts.get(name, 0), base_quota + 1),
            canonical_names.index(name),
        ),
    )
    quotas: dict[str, int] = {}
    for idx, name in enumerate(ranked):
        quotas[name] = base_quota + (1 if idx < remainder else 0)
    return quotas


async def recover_and_ingest_for_user(
    db: AsyncSession,
    user_id: UUID,
    *,
    blobs_dir: Path,
    execute: bool = False,
    download_arxiv: bool = True,
    fetcher: Callable[[str], Awaitable[bytes | None]] | None = None,
    target_total: int | None = 100,
) -> dict[str, int]:
    """Recover genuine library papers, purge auto-seeded notes, and ingest real arXiv landmarks.

    Steps:
    1. Ensure the 7 canonical Domain Folders exist for user_id.
    2. Delete legacy ResearchNoteModel rows tagged with "auto-seeded".
    3. Promote genuine non-persistent DocumentModel rows (chunk_count >= 50) to persistent with
       canonical Domain Folder assignment, and deduplicate redundant non-persistent duplicates
       sharing an already-persistent content_hash or normalized title (repointing FKs first).
    4. Ingest missing real multi-page PDFs from data/papers/*.pdf.
    5. When download_arxiv=True, fetch and ingest missing CURATED_ARXIV_LANDMARKS entries gated
       strictly through validate_scholarly_pdf_quality().
    6. Commit and invalidate the user's graph cache.
    """
    # 1. Ensure 7 canonical Domain Folders exist
    existing_folders = list(
        (await db.execute(select(FolderModel).where(FolderModel.user_id == user_id)))
        .scalars()
        .all()
    )
    existing_folder_names = {f.name for f in existing_folders}
    folders_created = sum(
        1 for entry in CANONICAL_DOMAIN_FOLDERS if entry["name"] not in existing_folder_names
    )

    if execute:
        folder_service = FolderService(db)
        canonical_folders = await folder_service._upsert_canonical_folders(
            user_id, existing_folders
        )
        folder_by_name: dict[str, UUID] = {name: f.id for name, f in canonical_folders.items()}
        valid_folder_ids: set[UUID] = {f.id for f in existing_folders} | set(
            folder_by_name.values()
        )
    else:
        folder_by_name = {f.name: f.id for f in existing_folders}
        valid_folder_ids = set(folder_by_name.values())

    # 2. Identify & purge legacy "auto-seeded" placeholder notes
    user_notes = list(
        (await db.execute(select(ResearchNoteModel).where(ResearchNoteModel.user_id == user_id)))
        .scalars()
        .all()
    )
    auto_seeded_notes = [
        note
        for note in user_notes
        if any(
            isinstance(tag, str) and tag.strip().lower() == "auto-seeded"
            for tag in (note.tags or [])
        )
    ]
    if execute and auto_seeded_notes:
        for note in auto_seeded_notes:
            await db.delete(note)
        await db.flush()

    # 3. Promote genuine non-persistent docs (>=50 chunks) & deduplicate redundant copies
    all_docs = list(
        (await db.execute(select(DocumentModel).where(DocumentModel.user_id == user_id)))
        .scalars()
        .all()
    )
    persistent_docs = [doc for doc in all_docs if doc.is_persistent]
    non_persistent_docs = [doc for doc in all_docs if not doc.is_persistent]

    persistent_by_hash: dict[str, DocumentModel] = {}
    persistent_by_title: dict[str, DocumentModel] = {}
    known_hashes: set[str] = set()
    known_titles: set[str] = set()
    persistent_arxiv_ids: set[str] = set()

    for doc in persistent_docs:
        if doc.content_hash:
            persistent_by_hash.setdefault(doc.content_hash, doc)
            known_hashes.add(doc.content_hash)
        norm_title = _normalize_title(doc.title or Path(doc.filename).stem)
        if norm_title:
            persistent_by_title.setdefault(norm_title, doc)
            known_titles.add(norm_title)
        doc_arxiv = _extract_doc_arxiv_id(doc)
        if doc_arxiv:
            persistent_arxiv_ids.add(doc_arxiv)

    # Process highest-chunk non-persistent copies first so the richest copy wins promotion
    non_persistent_docs.sort(
        key=lambda d: (
            -(d.chunk_count or 0),
            -(d.page_count or 0),
            d.created_at or datetime.min.replace(tzinfo=UTC),
            str(d.id),
        )
    )

    promoted_documents = 0
    deduplicated_documents = 0

    for doc in non_persistent_docs:
        norm_title = _normalize_title(doc.title or Path(doc.filename).stem)
        canonical_doc = (
            persistent_by_hash.get(doc.content_hash) if doc.content_hash else None
        ) or (persistent_by_title.get(norm_title) if norm_title else None)

        if canonical_doc is not None:
            if execute:
                await _repoint_and_delete_duplicate_document(
                    db,
                    user_id=user_id,
                    duplicate_doc=doc,
                    canonical_doc=canonical_doc,
                )
            deduplicated_documents += 1
            continue

        if (doc.chunk_count or 0) >= PROMOTION_MIN_CHUNK_COUNT:
            domain_name = classify_paper_domain(doc.title or doc.filename)
            if execute:
                doc.is_persistent = True
                if doc.folder_id is None or doc.folder_id not in valid_folder_ids:
                    doc.folder_id = folder_by_name.get(domain_name)
                db.add(doc)
                await db.flush()
                await _ensure_paper_graph_node(
                    db, user_id=user_id, doc=doc, domain_name=domain_name
                )
            if doc.content_hash:
                persistent_by_hash[doc.content_hash] = doc
                known_hashes.add(doc.content_hash)
            if norm_title:
                persistent_by_title[norm_title] = doc
                known_titles.add(norm_title)
            doc_arxiv = _extract_doc_arxiv_id(doc)
            if doc_arxiv:
                persistent_arxiv_ids.add(doc_arxiv)
            promoted_documents += 1

    extractor = PyMuPDFChunkExtractor()
    ingested_data_papers = 0
    ingested_arxiv = 0
    failed_arxiv = 0
    skipped_existing = 0

    if execute:
        blobs_dir.mkdir(parents=True, exist_ok=True)

    # 4. Ingest missing real multi-page PDFs from data/papers/*.pdf
    if DATA_PAPERS_DIR.exists():
        for pdf_path in sorted(DATA_PAPERS_DIR.glob("*.pdf")):
            try:
                pdf_bytes = pdf_path.read_bytes()
                page_count, _ = validate_scholarly_pdf_quality(pdf_bytes)
            except Exception as exc:
                logger.warning(
                    "local_paper.quality_rejected",
                    filename=pdf_path.name,
                    error=str(exc),
                )
                continue

            chash = hashlib.sha256(pdf_bytes).hexdigest()
            stem_title = pdf_path.stem.strip()
            norm_stem = _normalize_title(stem_title)
            if chash in known_hashes or (norm_stem and norm_stem in known_titles):
                skipped_existing += 1
                continue

            if execute:
                new_doc = await _ingest_validated_pdf(
                    db,
                    user_id=user_id,
                    pdf_bytes=pdf_bytes,
                    page_count=page_count,
                    filename=pdf_path.name,
                    fallback_title=stem_title,
                    blobs_dir=blobs_dir,
                    folder_by_name=folder_by_name,
                    extractor=extractor,
                )
                persistent_by_hash[chash] = new_doc
                norm_doc_title = _normalize_title(new_doc.title)
                if norm_doc_title:
                    persistent_by_title[norm_doc_title] = new_doc
                    known_titles.add(norm_doc_title)
                if norm_stem:
                    persistent_by_title.setdefault(norm_stem, new_doc)
            known_hashes.add(chash)
            if norm_stem:
                known_titles.add(norm_stem)
            ingested_data_papers += 1

    # 5. Fetch & ingest curated real arXiv landmarks balanced across all 7 folders
    if download_arxiv:
        active_fetcher = fetcher or _default_arxiv_fetcher
        folder_name_by_id: dict[UUID, str] = {fid: fname for fname, fid in folder_by_name.items()}
        current_counts: dict[str, int] = {entry["name"]: 0 for entry in CANONICAL_DOMAIN_FOLDERS}
        if execute:
            current_persistent = list(
                (
                    await db.execute(
                        select(DocumentModel).where(
                            DocumentModel.user_id == user_id,
                            DocumentModel.is_persistent.is_(True),
                        )
                    )
                )
                .scalars()
                .all()
            )
        else:
            current_persistent = list(persistent_docs)

        for doc in current_persistent:
            fname = folder_name_by_id.get(doc.folder_id) if doc.folder_id else None
            if fname in current_counts:
                current_counts[fname] += 1
        current_total_persistent = len(current_persistent)
        if not execute:
            current_total_persistent += promoted_documents + ingested_data_papers

        quotas_by_folder = (
            _compute_folder_quotas(current_counts, target_total)
            if target_total is not None and target_total > 0
            else None
        )

        # Interleave entries round-robin by folder so all 7 domains fill evenly
        entries_by_domain: dict[str, list[dict[str, str]]] = {
            entry["name"]: [] for entry in CANONICAL_DOMAIN_FOLDERS
        }
        for entry in CURATED_ARXIV_LANDMARKS:
            entries_by_domain.setdefault(entry.get("domain_hint", "LLMs"), []).append(entry)

        ordered_entries: list[dict[str, str]] = []
        max_len = max((len(v) for v in entries_by_domain.values()), default=0)
        for idx in range(max_len):
            for domain_entry in CANONICAL_DOMAIN_FOLDERS:
                bucket = entries_by_domain.get(domain_entry["name"], [])
                if idx < len(bucket):
                    ordered_entries.append(bucket[idx])

        for entry in ordered_entries:
            arxiv_id = entry["arxiv_id"].strip()
            curated_title = entry["title"].strip()
            domain_hint = entry.get("domain_hint", "LLMs")
            norm_curated_title = _normalize_title(curated_title)

            if arxiv_id in persistent_arxiv_ids or (
                norm_curated_title and norm_curated_title in known_titles
            ):
                skipped_existing += 1
                continue

            if quotas_by_folder is not None and target_total is not None:
                if current_total_persistent >= target_total:
                    break
                if current_counts.get(domain_hint, 0) >= quotas_by_folder.get(domain_hint, 0):
                    continue

            if not execute:
                ingested_arxiv += 1
                current_counts[domain_hint] = current_counts.get(domain_hint, 0) + 1
                current_total_persistent += 1
                continue

            try:
                pdf_bytes = await active_fetcher(arxiv_id)
            except Exception as exc:
                logger.warning("arxiv.fetcher_exception", arxiv_id=arxiv_id, error=str(exc))
                failed_arxiv += 1
                continue

            if active_fetcher is _default_arxiv_fetcher:
                await asyncio.sleep(0.35)

            if not pdf_bytes:
                logger.warning("arxiv.fetch_empty", arxiv_id=arxiv_id)
                failed_arxiv += 1
                continue

            try:
                page_count, _ = validate_scholarly_pdf_quality(pdf_bytes)
            except Exception as exc:
                logger.warning(
                    "arxiv.quality_rejected",
                    arxiv_id=arxiv_id,
                    title=curated_title,
                    error=str(exc),
                )
                failed_arxiv += 1
                continue

            chash = hashlib.sha256(pdf_bytes).hexdigest()
            if chash in known_hashes:
                skipped_existing += 1
                continue

            new_doc = await _ingest_validated_pdf(
                db,
                user_id=user_id,
                pdf_bytes=pdf_bytes,
                page_count=page_count,
                filename=f"{arxiv_id}.pdf",
                fallback_title=curated_title,
                blobs_dir=blobs_dir,
                folder_by_name=folder_by_name,
                extractor=extractor,
                domain_hint=domain_hint,
                arxiv_id=arxiv_id,
                prefer_fallback_if_generic=True,
            )
            persistent_by_hash[chash] = new_doc
            known_hashes.add(chash)
            persistent_arxiv_ids.add(arxiv_id)
            if norm_curated_title:
                persistent_by_title[norm_curated_title] = new_doc
                known_titles.add(norm_curated_title)
            norm_doc_title = _normalize_title(new_doc.title)
            if norm_doc_title:
                persistent_by_title[norm_doc_title] = new_doc
                known_titles.add(norm_doc_title)
            ingested_arxiv += 1
            current_counts[domain_hint] = current_counts.get(domain_hint, 0) + 1
            current_total_persistent += 1

    # 6. Commit & invalidate graph cache
    if execute:
        await db.commit()
        await get_graph_cache_service().invalidate_user_graph(user_id)

    return {
        "folders_ensured": len(CANONICAL_DOMAIN_FOLDERS),
        "folders_created": folders_created,
        "purged_auto_seeded_notes": len(auto_seeded_notes),
        "promoted_documents": promoted_documents,
        "deduplicated_documents": deduplicated_documents,
        "ingested_data_papers": ingested_data_papers,
        "ingested_arxiv": ingested_arxiv,
        "failed_arxiv": failed_arxiv,
        "skipped_existing": skipped_existing,
    }


async def main() -> None:
    """CLI entrypoint for real landmark arXiv ingestion and account recovery."""
    parser = argparse.ArgumentParser(
        description=(
            "Recover genuine library PDFs, purge auto-seeded notes, and ingest curated "
            "real multi-page arXiv landmark papers."
        )
    )
    parser.add_argument(
        "--email",
        default=DEFAULT_USER_EMAIL,
        help=f"Target user email (default: {DEFAULT_USER_EMAIL}).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview recovery and ingestion counts without mutating the database or disk.",
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Execute database recovery, local PDF ingestion, and arXiv downloads.",
    )
    parser.add_argument(
        "--skip-arxiv-download",
        action="store_true",
        help="Run local recovery and data/papers ingestion without downloading from arXiv.",
    )
    parser.add_argument(
        "--target-total",
        type=int,
        default=100,
        help=(
            "Target total persistent papers balanced across 7 canonical folders "
            "(50..120, default: 100)."
        ),
    )
    args = parser.parse_args()
    if args.target_total < 50 or args.target_total > 120:
        raise SystemExit("--target-total must be between 50 and 120.")
    should_execute = not bool(args.dry_run)
    blobs_dir = Path(settings.STORAGE_DIR)

    async with AsyncSessionLocal() as session:
        user = (
            await session.execute(select(UserModel).where(UserModel.email == args.email))
        ).scalar_one_or_none()
        if user is None:
            raise SystemExit(f"User with email {args.email!r} not found.")

        summary = await recover_and_ingest_for_user(
            session,
            user.id,
            blobs_dir=blobs_dir,
            execute=should_execute,
            download_arxiv=not args.skip_arxiv_download,
            target_total=args.target_total,
        )
        print(
            {
                "mode": "execute" if should_execute else "dry_run",
                "user_email": user.email,
                "user_id": str(user.id),
                **summary,
            }
        )


if __name__ == "__main__":
    asyncio.run(main())
