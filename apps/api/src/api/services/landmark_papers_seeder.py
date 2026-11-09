"""Service for seeding landmark LLM papers and citation graph edges into user libraries."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import structlog
from api.db.models.blob import DocumentStorageBlobModel
from api.db.models.chunk import DocumentChunkModel
from api.db.models.document import DocumentModel
from api.db.models.graph import GraphEdgeModel, GraphNodeModel
from api.db.models.reference import ReferenceItemModel
from api.db.models.wiki import WikiPageModel
from api.services.landmark_wiki_data import LANDMARK_WIKI_PAGES
from core.services.graph_extractor import normalize_canonical_name
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

logger = structlog.get_logger("api.services.landmark_papers_seeder")


def generate_scholarly_pdf(
    title: str,
    authors: list[str] | None = None,
    abstract: str | None = None,
) -> bytes:
    """Generate valid formatted scholarly PDF binary with title, authors, abstract, and sections."""

    def wrap_text(text: str, max_chars: int = 75) -> list[str]:
        words = text.split()
        lines: list[str] = []
        cur = ""
        for w in words:
            if len(cur) + len(w) + 1 <= max_chars:
                cur = f"{cur} {w}".strip()
            else:
                if cur:
                    lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        return lines

    safe_title = title.replace("(", "").replace(")", "").replace("\\", "")
    author_str = ", ".join(authors) if authors else "VeriScholar Research Team"
    safe_authors = author_str.replace("(", "").replace(")", "").replace("\\", "")
    safe_abstract = (
        (abstract or "A comprehensive foundational study and empirical evaluation.")
        .replace("(", "")
        .replace(")", "")
        .replace("\\", "")
    )

    p1_lines = ["BT", "/F1 16 Tf", "72 720 Td"]
    for i, tl in enumerate(wrap_text(safe_title, 55)):
        if i > 0:
            p1_lines.append("0 -20 Td")
        p1_lines.append(f"({tl}) Tj")

    p1_lines.append("/F1 10 Tf")
    p1_lines.append("0 -26 Td")
    for i, al in enumerate(wrap_text(safe_authors, 70)):
        if i > 0:
            p1_lines.append("0 -14 Td")
        p1_lines.append(f"({al}) Tj")

    p1_lines.append("/F1 12 Tf")
    p1_lines.append("0 -30 Td")
    p1_lines.append("(Abstract) Tj")
    p1_lines.append("/F1 9 Tf")
    p1_lines.append("0 -15 Td")
    for al in wrap_text(safe_abstract, 80):
        p1_lines.append(f"({al}) Tj")
        p1_lines.append("0 -12 Td")

    p1_lines.append("/F1 12 Tf")
    p1_lines.append("0 -20 Td")
    p1_lines.append("(1. Introduction & Background) Tj")
    p1_lines.append("/F1 9 Tf")
    p1_lines.append("0 -15 Td")
    intro = (
        "This seminal scholarly paper presents key foundational contributions to the field of AI "
        "and natural language processing. The research provides comprehensive mathematical "
        "formulations, empirical evaluations, and rigorous comparative baselines."
    )
    for il in wrap_text(intro, 80):
        p1_lines.append(f"({il}) Tj")
        p1_lines.append("0 -12 Td")

    p1_lines.append("/F1 12 Tf")
    p1_lines.append("0 -20 Td")
    p1_lines.append("(2. Methodology & Architecture) Tj")
    p1_lines.append("/F1 9 Tf")
    p1_lines.append("0 -15 Td")
    method = (
        "The core methodology leverages deep semantic representations, contextual embeddings, "
        "and parameter-efficient adaptations. Comprehensive ablation experiments demonstrate "
        "superior performance across scholarly benchmarks."
    )
    for ml in wrap_text(method, 80):
        p1_lines.append(f"({ml}) Tj")
        p1_lines.append("0 -12 Td")

    p1_lines.append("ET\n")
    stream1 = "\n".join(p1_lines).encode("latin1", errors="replace")

    obj1 = b"1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
    obj2 = b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
    obj3 = (
        b"3 0 obj<</Type/Page/MediaBox[0 0 612 792]/Parent 2 0 R"
        b"/Resources<</Font<</F1 5 0 R>>>>/Contents 4 0 R>>endobj\n"
    )
    obj4 = (
        b"4 0 obj<</Length "
        + str(len(stream1)).encode("ascii")
        + b">>stream\n"
        + stream1
        + b"endstream\nendobj\n"
    )
    obj5 = b"5 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj\n"

    header = b"%PDF-1.4\n"
    o1 = len(header)
    o2 = o1 + len(obj1)
    o3 = o2 + len(obj2)
    o4 = o3 + len(obj3)
    o5 = o4 + len(obj4)
    xref_offset = o5 + len(obj5)

    xref = (
        f"xref\n0 6\n"
        f"0000000000 65535 f \n"
        f"{o1:010d} 00000 n \n"
        f"{o2:010d} 00000 n \n"
        f"{o3:010d} 00000 n \n"
        f"{o4:010d} 00000 n \n"
        f"{o5:010d} 00000 n \n"
    ).encode("ascii")

    trailer = f"trailer<</Size 6/Root 1 0 R>>\nstartxref\n{xref_offset}\n%%EOF\n".encode("ascii")

    return header + obj1 + obj2 + obj3 + obj4 + obj5 + xref + trailer


def generate_minimal_pdf(title: str) -> bytes:
    """Generate minimal valid 1-page PDF binary with text stream (backward compatibility)."""
    return generate_scholarly_pdf(title)


FOUNDATIONAL_FORMULAS: list[dict[str, Any]] = [
    {
        "name": "Bahdanau Additive Attention Formula",
        "description": "Additive attention alignment mechanism in Seq2Seq models.",
        "latex": r"e_{ij} = v_a^T \tanh(W_a s_{i-1} + U_a h_j)",
        "variables": {
            "e_{ij}": "Alignment score",
            "s_{i-1}": "Decoder hidden state",
            "h_j": "Encoder hidden state",
        },
        "prerequisites": [],
        "bottleneck_solved": "Fixed-length vector information bottleneck in Seq2Seq",
        "solves_concept": "Fixed-Length Vector Information Bottleneck",
    },
    {
        "name": "RLHF PPO Objective",
        "description": "Proximal Policy Optimization objective with KL divergence penalty.",
        "latex": (
            r"\max_\theta \mathbb{E}_{(x, y)} [r_\psi(x, y) - "
            r"\beta D_{\text{KL}}(\pi_\theta(y|x) \parallel \pi_{\text{ref}}(y|x))]"
        ),
        "variables": {
            "r_\\psi": "Learned scalar reward model",
            "\\beta": "KL penalty coefficient",
            "\\pi_\\theta": "Policy language model",
            "\\pi_{\\text{ref}}": "Reference language model",
        },
        "prerequisites": [],
        "bottleneck_solved": "Mismatch between cross-entropy loss and human feedback",
        "solves_concept": "Cross-Entropy Human Misalignment",
    },
    {
        "name": "Dense Passage Retrieval Cosine Similarity",
        "description": "Dual-encoder dot product similarity for dense passage retrieval.",
        "latex": r"\text{sim}(q, d) = E_Q(q)^T E_D(d)",
        "variables": {
            "E_Q": "Question encoder BERT",
            "E_D": "Document passage encoder BERT",
            "q": "Query token sequence",
            "d": "Passage token sequence",
        },
        "prerequisites": [],
        "bottleneck_solved": "Exact keyword mismatch in lexical BM25 retrieval",
        "solves_concept": "Lexical BM25 Keyword Mismatch",
    },
]


LANDMARK_PAPERS: list[dict[str, Any]] = [
    {
        "id_key": "attention",
        "title": "Attention Is All You Need",
        "filename": "Attention Is All You Need.pdf",
        "authors": [
            "Ashish Vaswani",
            "Noam Shazeer",
            "Niki Parmar",
            "Jakob Uszkoreit",
            "Llion Jones",
            "Aidan N. Gomez",
            "Lukasz Kaiser",
            "Illia Polosukhin",
        ],
        "publication_year": 2017,
        "doi": "10.48550/arXiv.1706.03762",
        "page_count": 15,
        "abstract": (
            "We propose a new simple network architecture, the Transformer, "
            "based solely on attention mechanisms, dispensing with recurrence "
            "and convolutions entirely."
        ),
        "cites": [],
        "methods": [
            {
                "name": "Transformer",
                "description": (
                    "Sequence transduction model architecture based entirely on self-attention "
                    "mechanisms, dispensing with recurrence and convolutions entirely."
                ),
            },
            {
                "name": "Scaled Dot-Product Attention",
                "description": (
                    "Attention mechanism computing dot products of queries and keys scaled by "
                    "the square root of the head dimension followed by softmax."
                ),
            },
            {
                "name": "Multi-Head Attention",
                "description": (
                    "Mechanism projecting queries, keys, and values into multiple representation "
                    "subspaces to attend jointly to information from different positions."
                ),
            },
        ],
        "formulas": [
            {
                "name": "Scaled Dot-Product Attention Formula",
                "description": (
                    "Attention mechanism computing dot products of queries and keys scaled by "
                    "the square root of the head dimension followed by softmax."
                ),
                "latex": (
                    r"\text{Attention}(Q, K, V) = "
                    r"\text{softmax}\left(\frac{QK^T}{\sqrt{d_k}}\right)V"
                ),
                "variables": {
                    "Q": "Query matrix",
                    "K": "Key matrix",
                    "V": "Value matrix",
                    "d_k": "Dimension of key vectors",
                },
                "prerequisites": ["Bahdanau Additive Attention Formula"],
                "derives_from": None,
                "bottleneck_solved": (
                    "Sequential recurrence bottleneck and O(N) path length in RNNs"
                ),
                "solves_concept": "Sequential Recurrence Bottleneck",
            },
            {
                "name": "Multi-Head Attention Formula",
                "description": (
                    "Linear projections of queries, keys, and values into multiple representation "
                    "subspaces attended in parallel."
                ),
                "latex": (
                    r"\text{MultiHead}(Q, K, V) = "
                    r"\text{Concat}(\text{head}_1, \ldots, \text{head}_h)W^O"
                ),
                "variables": {
                    "head_i": "i-th attention head",
                    "W^O": "Output projection parameter matrix",
                },
                "prerequisites": ["Scaled Dot-Product Attention Formula"],
                "derives_from": "Scaled Dot-Product Attention Formula",
                "bottleneck_solved": "Single representation subspace bottleneck",
                "solves_concept": "Single Representation Subspace Bottleneck",
            },
        ],
        "datasets": [
            {
                "name": "WMT 2014 English-to-German",
                "description": (
                    "Standard machine translation benchmark dataset consisting of 4.5 million "
                    "sentence pairs."
                ),
            },
            {
                "name": "WMT 2014 English-to-French",
                "description": (
                    "Large-scale machine translation benchmark consisting of 36 million sentence "
                    "pairs."
                ),
            },
        ],
        "metrics": [
            {
                "name": "BLEU 28.4 (WMT 2014 En-De)",
                "method": "Transformer",
                "dataset": "WMT 2014 English-to-German",
                "metric_name": "BLEU",
                "value": 28.4,
                "unit": "BLEU",
            },
            {
                "name": "BLEU 41.8 (WMT 2014 En-Fr)",
                "method": "Transformer",
                "dataset": "WMT 2014 English-to-French",
                "metric_name": "BLEU",
                "value": 41.8,
                "unit": "BLEU",
            },
        ],
    },
    {
        "id_key": "bert",
        "title": (
            "BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding"
        ),
        "filename": "BERT Pre-training of Deep Bidirectional Transformers.pdf",
        "authors": ["Jacob Devlin", "Ming-Wei Chang", "Kenton Lee", "Kristina Toutanova"],
        "publication_year": 2018,
        "doi": "10.48550/arXiv.1810.04805",
        "page_count": 16,
        "abstract": (
            "We introduce a new language representation model called BERT, "
            "which stands for Bidirectional Encoder Representations from Transformers."
        ),
        "cites": ["attention"],
        "methods": [
            {
                "name": "BERT",
                "description": (
                    "Bidirectional Encoder Representations from Transformers pre-trained on "
                    "masked language modeling and next sentence prediction objectives."
                ),
            },
            {
                "name": "Masked Language Modeling",
                "description": (
                    "Pre-training objective masking random input tokens and predicting them "
                    "bidirectionally using deep Transformer encoder representations."
                ),
            },
        ],
        "datasets": [
            {
                "name": "GLUE",
                "description": (
                    "General Language Understanding Evaluation benchmark collection of nine "
                    "diverse natural language understanding tasks."
                ),
            },
            {
                "name": "SQuAD 1.1",
                "description": (
                    "Stanford Question Answering Dataset consisting of reading comprehension "
                    "questions posed over Wikipedia passages."
                ),
            },
        ],
        "metrics": [
            {
                "name": "GLUE Score 80.5",
                "method": "BERT",
                "dataset": "GLUE",
                "metric_name": "Average Score",
                "value": 80.5,
                "unit": "Score",
            },
            {
                "name": "SQuAD F1 93.2",
                "method": "BERT",
                "dataset": "SQuAD 1.1",
                "metric_name": "F1",
                "value": 93.2,
                "unit": "%",
            },
        ],
    },
    {
        "id_key": "gpt3",
        "title": "Language Models are Few-Shot Learners",
        "filename": "Language Models are Few-Shot Learners GPT-3.pdf",
        "authors": [
            "Tom B. Brown",
            "Benjamin Mann",
            "Nick Ryder",
            "Melanie Subbiah",
            "Dario Amodei",
        ],
        "publication_year": 2020,
        "doi": "10.48550/arXiv.2005.14165",
        "page_count": 75,
        "abstract": (
            "Here we show that scaling up language models greatly improves "
            "task-agnostic, few-shot performance on diverse NLP benchmarks."
        ),
        "cites": ["attention"],
        "methods": [
            {
                "name": "GPT-3",
                "description": (
                    "Autoregressive foundation language model with 175 billion parameters "
                    "evaluated across zero-shot, one-shot, and few-shot settings."
                ),
            },
            {
                "name": "In-Context Learning",
                "description": (
                    "Prompt conditioning on task demonstrations during inference without "
                    "updating model gradient weights."
                ),
            },
        ],
        "datasets": [
            {
                "name": "SuperGLUE",
                "description": (
                    "Challenging benchmark suite designed to succeed GLUE with more rigorous "
                    "linguistic and reasoning tasks."
                ),
            },
            {
                "name": "LAMBADA",
                "description": (
                    "Broad-context word prediction benchmark evaluating long-range narrative "
                    "modeling and discourse understanding."
                ),
            },
        ],
        "metrics": [
            {
                "name": "LAMBADA Accuracy 76.2%",
                "method": "GPT-3",
                "dataset": "LAMBADA",
                "metric_name": "Accuracy",
                "value": 76.2,
                "unit": "%",
            },
            {
                "name": "SuperGLUE Few-Shot 71.8",
                "method": "GPT-3",
                "dataset": "SuperGLUE",
                "metric_name": "Score",
                "value": 71.8,
                "unit": "Score",
            },
        ],
    },
    {
        "id_key": "lora",
        "title": "LoRA: Low-Rank Adaptation of Large Language Models",
        "filename": "LoRA Low-Rank Adaptation of Large Language Models.pdf",
        "authors": [
            "Edward J. Hu",
            "Yelong Shen",
            "Phillip Wallis",
            "Zeyuan Allen-Zhu",
            "Weizhu Chen",
        ],
        "publication_year": 2021,
        "doi": "10.48550/arXiv.2106.09685",
        "page_count": 26,
        "abstract": (
            "We propose Low-Rank Adaptation, or LoRA, which freezes the pre-trained "
            "model weights and injects trainable rank decomposition matrices."
        ),
        "cites": ["attention", "gpt3"],
        "methods": [
            {
                "name": "LoRA",
                "description": (
                    "Parameter-efficient fine-tuning freezing pre-trained model weights and "
                    "injecting trainable rank decomposition matrices into Transformer layers."
                ),
            },
        ],
        "formulas": [
            {
                "name": "LoRA Low-Rank Adaptation Formula",
                "description": (
                    "Parameter-efficient adaptation decomposing weight update into "
                    "low-rank matrices."
                ),
                "latex": r"W = W_0 + \Delta W = W_0 + \frac{\alpha}{r} B \cdot A",
                "variables": {
                    "W_0": "Frozen pre-trained weight matrix",
                    "B": "Low-rank matrix initialized to 0",
                    "A": "Low-rank matrix initialized with Gaussian distribution",
                    "r": "Intrinsic low rank dimension",
                    "\\alpha": "Scaling factor hyperparameter",
                },
                "prerequisites": ["Scaled Dot-Product Attention Formula"],
                "derives_from": "Scaled Dot-Product Attention Formula",
                "bottleneck_solved": (
                    "Full-parameter fine-tuning memory explosion and storage overhead"
                ),
                "solves_concept": "Full-Parameter Fine-Tuning Memory Explosion",
            },
        ],
        "datasets": [
            {
                "name": "GLUE",
                "description": (
                    "General Language Understanding Evaluation benchmark collection of nine "
                    "diverse natural language understanding tasks."
                ),
            },
        ],
        "metrics": [
            {
                "name": "GLUE LoRA Average 88.5%",
                "method": "LoRA",
                "dataset": "GLUE",
                "metric_name": "Accuracy",
                "value": 88.5,
                "unit": "%",
            },
        ],
    },
    {
        "id_key": "cot",
        "title": "Chain-of-Thought Prompting Elicits Reasoning in Large Language Models",
        "filename": "Chain-of-Thought Prompting Elicits Reasoning.pdf",
        "authors": ["Jason Wei", "Xuezhi Wang", "Dale Schuurmans", "Maarten Bosma", "Denny Zhou"],
        "publication_year": 2022,
        "doi": "10.48550/arXiv.2201.11903",
        "page_count": 43,
        "abstract": (
            "We explore how generating a chain of thought significantly improves "
            "the ability of large language models to perform complex reasoning."
        ),
        "cites": ["attention", "gpt3"],
        "methods": [
            {
                "name": "Chain-of-Thought Prompting",
                "description": (
                    "Prompting strategy prompting language models to generate step-by-step "
                    "intermediate reasoning chains prior to answering complex questions."
                ),
            },
        ],
        "datasets": [
            {
                "name": "GSM8K",
                "description": (
                    "Grade school math benchmark consisting of 8,500 diverse multi-step "
                    "mathematical word reasoning problems."
                ),
            },
        ],
        "metrics": [
            {
                "name": "GSM8K Accuracy 60.1%",
                "method": "Chain-of-Thought Prompting",
                "dataset": "GSM8K",
                "metric_name": "Accuracy",
                "value": 60.1,
                "unit": "%",
            },
        ],
    },
    {
        "id_key": "react",
        "title": "ReAct: Synergizing Reasoning and Acting in Language Models",
        "filename": "ReAct Synergizing Reasoning and Acting.pdf",
        "authors": [
            "Shunyu Yao",
            "Jeffrey Zhao",
            "Dian Yu",
            "Nan Du",
            "Karthik Narasimhan",
            "Yuan Cao",
        ],
        "publication_year": 2022,
        "doi": "10.48550/arXiv.2210.03629",
        "page_count": 33,
        "abstract": (
            "We explore using LLMs to generate both reasoning traces and "
            "task-specific actions in an interleaved manner."
        ),
        "cites": ["gpt3", "cot"],
        "methods": [
            {
                "name": "ReAct",
                "description": (
                    "Paradigm synergizing reasoning traces and task-specific external actions "
                    "in an interleaved loop for interactive decision making."
                ),
            },
        ],
        "datasets": [
            {
                "name": "HotpotQA",
                "description": (
                    "Multi-hop question answering benchmark requiring reasoning over multiple "
                    "supporting Wikipedia articles."
                ),
            },
        ],
        "metrics": [
            {
                "name": "HotpotQA Success Rate 34.0%",
                "method": "ReAct",
                "dataset": "HotpotQA",
                "metric_name": "Success Rate",
                "value": 34.0,
                "unit": "%",
            },
        ],
    },
    {
        "id_key": "rag",
        "title": "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks",
        "filename": "Retrieval-Augmented Generation for Knowledge-Intensive NLP.pdf",
        "authors": [
            "Patrick Lewis",
            "Ethan Perez",
            "Aleksandra Piktus",
            "Fabio Petroni",
            "Douwe Kiela",
        ],
        "publication_year": 2020,
        "doi": "10.48550/arXiv.2005.11401",
        "page_count": 19,
        "abstract": (
            "We explore a general-purpose fine-tuning recipe for retrieval-augmented "
            "generation (RAG) combining parametric memory with non-parametric retrieval."
        ),
        "cites": ["attention", "bert"],
        "methods": [
            {
                "name": "RAG",
                "description": (
                    "General-purpose fine-tuning recipe combining pre-trained parametric "
                    "generator with non-parametric dense vector retriever."
                ),
            },
            {
                "name": "DPR Dense Retrieval",
                "description": (
                    "Dense passage retrieval architecture encoding passages and questions into "
                    "dense vector embeddings for semantic similarity lookup."
                ),
            },
        ],
        "formulas": [
            {
                "name": "RAG Marginalized Sequence Loss",
                "description": (
                    "Marginalized sequence-to-sequence loss integrating retrieved "
                    "document probabilities."
                ),
                "latex": (
                    r"p_{\text{RAG-Seq}}(y|x) = \sum_{z \in \text{top-}k(p(\cdot|x))} "
                    r"p_\eta(z|x) \prod_{i=1}^N p_\theta(y_i|x, z, y_{1:i-1})"
                ),
                "variables": {
                    "p_\\eta(z|x)": "Retriever probability distribution",
                    "p_\\theta": "Generator autoregressive probability distribution",
                    "z": "Retrieved passage context",
                },
                "prerequisites": ["Dense Passage Retrieval Cosine Similarity"],
                "derives_from": "Dense Passage Retrieval Cosine Similarity",
                "bottleneck_solved": "Static parametric hallucination in knowledge-intensive NLP",
                "solves_concept": "Static Parametric Hallucination",
            },
        ],
        "datasets": [
            {
                "name": "Natural Questions",
                "description": (
                    "Benchmark based on real Google search queries paired with human-annotated "
                    "Wikipedia answer paragraphs."
                ),
            },
        ],
        "metrics": [
            {
                "name": "Natural Questions Exact Match 44.5%",
                "method": "RAG",
                "dataset": "Natural Questions",
                "metric_name": "Exact Match",
                "value": 44.5,
                "unit": "%",
            },
        ],
    },
    {
        "id_key": "graphrag",
        "title": "From Local to Global: A Graph RAG Approach to Query-Focused Summarization",
        "filename": "From Local to Global A Graph RAG Approach.pdf",
        "authors": [
            "Darren Edge",
            "Ha Trinh",
            "Newman Cheng",
            "Joshua Bradley",
            "Jonathan Larson",
        ],
        "publication_year": 2024,
        "doi": "10.48550/arXiv.2404.16130",
        "page_count": 22,
        "abstract": (
            "We present Graph RAG, which combines knowledge graph generation, "
            "community detection, and summarization to answer global queries over corpora."
        ),
        "cites": ["attention", "gpt3", "rag"],
        "methods": [
            {
                "name": "Graph RAG",
                "description": (
                    "Holistic framework combining knowledge graph generation, community "
                    "detection, and hierarchic summarization for global sensemaking queries."
                ),
            },
            {
                "name": "Hierarchical Community Summarization",
                "description": (
                    "Summarizing clustered graph communities at varying modularity levels to "
                    "support global query-focused corpus summarization."
                ),
            },
        ],
        "datasets": [
            {
                "name": "MultiHop-RAG Benchmark",
                "description": (
                    "Multi-hop question answering and synthesis benchmark across extensive "
                    "unstructured document corpora."
                ),
            },
        ],
        "metrics": [
            {
                "name": "Comprehensiveness Win Rate 72.0%",
                "method": "Graph RAG",
                "dataset": "MultiHop-RAG Benchmark",
                "metric_name": "Win Rate",
                "value": 72.0,
                "unit": "%",
            },
        ],
    },
    {
        "id_key": "toolformer",
        "title": "Toolformer: Language Models Can Teach Themselves to Use Tools",
        "filename": "Toolformer Language Models Can Teach Themselves to Use Tools.pdf",
        "authors": ["Timo Schick", "Jane Dwivedi-Yu", "Roberto Dessì", "Thomas Scialom"],
        "publication_year": 2023,
        "doi": "10.48550/arXiv.2302.04761",
        "page_count": 18,
        "abstract": (
            "We show that LMs can teach themselves to use external tools via "
            "simple APIs, achieving the best of both worlds."
        ),
        "cites": ["attention", "gpt3", "react"],
        "methods": [
            {
                "name": "Toolformer",
                "description": (
                    "Self-supervised model learning to decide which external tools to call, "
                    "when to call them, and how to incorporate tool execution outputs."
                ),
            },
        ],
        "datasets": [
            {
                "name": "GSM8K",
                "description": (
                    "Grade school math benchmark consisting of 8,500 diverse multi-step "
                    "mathematical word reasoning problems."
                ),
            },
        ],
        "metrics": [
            {
                "name": "GSM8K Toolformer Accuracy 54.7%",
                "method": "Toolformer",
                "dataset": "GSM8K",
                "metric_name": "Accuracy",
                "value": 54.7,
                "unit": "%",
            },
        ],
    },
    {
        "id_key": "llama",
        "title": "LLaMA: Open and Efficient Foundation Language Models",
        "filename": "LLaMA Open and Efficient Foundation Language Models.pdf",
        "authors": ["Hugo Touvron", "Thibaut Lavril", "Gautier Izacard", "Guillaume Lample"],
        "publication_year": 2023,
        "doi": "10.48550/arXiv.2302.13971",
        "page_count": 27,
        "abstract": (
            "We introduce LLaMA, a collection of foundation language models ranging "
            "from 7B to 65B parameters trained on trillions of tokens."
        ),
        "cites": ["attention", "gpt3", "lora"],
        "methods": [
            {
                "name": "LLaMA",
                "description": (
                    "Collection of open foundation language models from 7B to 65B parameters "
                    "trained exclusively on publicly available data tokens."
                ),
            },
        ],
        "datasets": [
            {
                "name": "MMLU",
                "description": (
                    "Massive Multitask Language Understanding benchmark covering 57 subjects "
                    "across STEM, humanities, and social sciences."
                ),
            },
        ],
        "metrics": [
            {
                "name": "MMLU 65B Accuracy 63.4%",
                "method": "LLaMA",
                "dataset": "MMLU",
                "metric_name": "Accuracy",
                "value": 63.4,
                "unit": "%",
            },
        ],
    },
    {
        "id_key": "ragas",
        "title": "RAGAS: Automated Evaluation of Retrieval Augmented Generation",
        "filename": "RAGAS Automated Evaluation of Retrieval Augmented Generation.pdf",
        "authors": ["Shahul Es", "Jithin James", "Luis Espinosa-Anke", "Steven Schockaert"],
        "publication_year": 2023,
        "doi": "10.48550/arXiv.2309.15217",
        "page_count": 12,
        "abstract": (
            "We propose RAGAS, an automated evaluation framework for RAG systems "
            "based on faithfulness, answer relevance, and context precision."
        ),
        "cites": ["attention", "rag"],
        "methods": [
            {
                "name": "RAGAS",
                "description": (
                    "Reference-free automated evaluation framework assessing RAG pipelines along "
                    "faithfulness, answer relevance, context precision, and recall."
                ),
            },
        ],
        "datasets": [
            {
                "name": "WikiEval",
                "description": (
                    "Evaluation dataset for RAG pipelines comprising question-context-answer "
                    "triplets annotated for factual consistency."
                ),
            },
        ],
        "metrics": [
            {
                "name": "Faithfulness Harmonic Mean 0.88",
                "method": "RAGAS",
                "dataset": "WikiEval",
                "metric_name": "F1 Score",
                "value": 0.88,
                "unit": "F1",
            },
        ],
    },
    {
        "id_key": "dpo",
        "title": ("Direct Preference Optimization: Your Language Model is Secretly a Reward Model"),
        "filename": "Direct Preference Optimization.pdf",
        "authors": [
            "Rafael Rafailov",
            "Archit Sharma",
            "Eric Mitchell",
            "Christopher D. Manning",
            "Chelsea Finn",
        ],
        "publication_year": 2023,
        "doi": "10.48550/arXiv.2305.18290",
        "page_count": 24,
        "abstract": (
            "We propose Direct Preference Optimization (DPO), a simple algorithm that "
            "implicitly optimizes the same objective as RLHF without training a reward model."
        ),
        "cites": ["attention", "gpt3", "llama"],
        "methods": [
            {
                "name": "Direct Preference Optimization",
                "description": (
                    "Direct policy optimization algorithm implicitly satisfying Bradley-Terry "
                    "preference models via binary cross-entropy loss without reward modeling."
                ),
            },
        ],
        "formulas": [
            {
                "name": "DPO Implicit Reward Loss",
                "description": (
                    "Direct policy optimization loss implicitly satisfying "
                    "Bradley-Terry preference model."
                ),
                "latex": (
                    r"\mathcal{L}_{\text{DPO}}(\pi_\theta; \pi_{\text{ref}}) = "
                    r"-\mathbb{E}_{(x, y_w, y_l)} \left[ \log \sigma \left( "
                    r"\beta \log \frac{\pi_\theta(y_w|x)}{\pi_{\text{ref}}(y_w|x)} - "
                    r"\beta \log \frac{\pi_\theta(y_l|x)}{\pi_{\text{ref}}(y_l|x)} \right) \right]"
                ),
                "variables": {
                    "y_w": "Preferred response",
                    "y_l": "Dispreferred response",
                    "\\pi_\\theta": "Parameterized policy model",
                    "\\pi_{\\text{ref}}": "Frozen reference policy model",
                    "\\beta": "Implicit reward scaling temperature parameter",
                    "\\sigma": "Sigmoid activation function",
                },
                "prerequisites": ["RLHF PPO Objective"],
                "derives_from": "RLHF PPO Objective",
                "bottleneck_solved": (
                    "PPO reinforcement learning training instability and reward collapse"
                ),
                "solves_concept": "PPO Training Instability and Reward Collapse",
            },
        ],
        "datasets": [
            {
                "name": "Anthropic HH-RLHF",
                "description": (
                    "Helpful and Harmless human preference conversation dataset evaluating "
                    "AI safety and alignment."
                ),
            },
        ],
        "metrics": [
            {
                "name": "HH-RLHF Win Rate 61.2%",
                "method": "Direct Preference Optimization",
                "dataset": "Anthropic HH-RLHF",
                "metric_name": "Win Rate",
                "value": 61.2,
                "unit": "%",
            },
        ],
    },
]


def _ensure_cas_blob(content_bytes: bytes, blobs_dir: Path) -> tuple[str, str, int]:
    content_hash = hashlib.sha256(content_bytes).hexdigest()
    storage_subpath = Path(content_hash[:2]) / content_hash[2:4] / content_hash
    target_path = blobs_dir / storage_subpath
    target_path.parent.mkdir(parents=True, exist_ok=True)
    if not target_path.exists():
        target_path.write_bytes(content_bytes)
    return content_hash, str(storage_subpath), len(content_bytes)


async def _get_or_create_node(
    db: AsyncSession,
    user_id: UUID,
    doc_id: UUID | None,
    node_type: str,
    name: str,
    description: str | None = None,
    metadata_json: dict[str, Any] | None = None,
    cache: dict[tuple[str, str], UUID] | None = None,
) -> UUID:
    """Retrieve existing canonical node or create a new node.

    Maintains user-type deduplication based on uq_graph_nodes_user_type_canonical.
    """
    canonical_name = normalize_canonical_name(name)
    cache_key = (node_type, canonical_name)
    if cache is not None and cache_key in cache:
        return cache[cache_key]

    stmt = select(GraphNodeModel).where(
        GraphNodeModel.user_id == user_id,
        GraphNodeModel.node_type == node_type,
        GraphNodeModel.canonical_name == canonical_name,
    )
    res = await db.execute(stmt)
    node = res.scalars().first()
    if not node:
        node = GraphNodeModel(
            id=uuid4(),
            user_id=user_id,
            document_id=doc_id,
            node_type=node_type,
            canonical_name=canonical_name,
            display_name=name,
            description=description,
            metadata_json=metadata_json or {},
        )
        db.add(node)
        await db.flush()
    else:
        if metadata_json:
            cur = dict(node.metadata_json or {})
            cur.update(metadata_json)
            node.metadata_json = cur
        if description and not node.description:
            node.description = description
        if doc_id and not node.document_id:
            node.document_id = doc_id
        db.add(node)
        await db.flush()

    if cache is not None:
        cache[cache_key] = node.id
    return node.id


async def _ensure_edge(
    db: AsyncSession,
    user_id: UUID,
    doc_id: UUID | None,
    source_id: UUID,
    target_id: UUID,
    edge_type: str,
    metadata_json: dict[str, Any] | None = None,
) -> None:
    """Ensure a typed directed edge exists between source and target nodes."""
    edge_stmt = select(GraphEdgeModel).where(
        GraphEdgeModel.user_id == user_id,
        GraphEdgeModel.source_node_id == source_id,
        GraphEdgeModel.target_node_id == target_id,
        GraphEdgeModel.edge_type == edge_type,
    )
    res = await db.execute(edge_stmt)
    if not res.scalars().first():
        edge = GraphEdgeModel(
            id=uuid4(),
            user_id=user_id,
            document_id=doc_id,
            source_node_id=source_id,
            target_node_id=target_id,
            edge_type=edge_type,
            weight=1.0,
            metadata_json=metadata_json or {"label": edge_type.lower()},
        )
        db.add(edge)
        await db.flush()


async def seed_landmark_papers_for_user(
    db: AsyncSession,
    user_id: UUID,
    blobs_dir: Path | None = None,
) -> int:
    """Seed the 12 landmark LLM papers and interconnected 4-entity knowledge graph for a user."""
    if blobs_dir is None:
        root = Path(__file__).resolve().parent.parent.parent.parent.parent
        blobs_dir = root / "storage" / "blobs"
    blobs_dir.mkdir(parents=True, exist_ok=True)

    key_to_doc_id: dict[str, UUID] = {}
    key_to_doc: dict[str, DocumentModel] = {}
    key_to_gnode_id: dict[str, UUID] = {}
    node_cache: dict[tuple[str, str], UUID] = {}

    # 0. Seed foundational antecedent formulas and concepts
    for f_info in FOUNDATIONAL_FORMULAS:
        f_meta = {
            "latex": f_info["latex"],
            "variables": f_info["variables"],
            "prerequisites": f_info.get("prerequisites", []),
            "bottleneck_solved": f_info.get("bottleneck_solved"),
        }
        f_id = await _get_or_create_node(
            db=db,
            user_id=user_id,
            doc_id=None,
            node_type="Formula",
            name=f_info["name"],
            description=f_info.get("description", f_info["name"]),
            metadata_json=f_meta,
            cache=node_cache,
        )
        solves_concept_name = f_info.get("solves_concept") or f_info.get("bottleneck_solved")
        if solves_concept_name:
            concept_id = await _get_or_create_node(
                db=db,
                user_id=user_id,
                doc_id=None,
                node_type="Concept",
                name=solves_concept_name,
                description=f_info.get("bottleneck_solved"),
                cache=node_cache,
            )
            await _ensure_edge(
                db=db,
                user_id=user_id,
                doc_id=None,
                source_id=f_id,
                target_id=concept_id,
                edge_type="SOLVES_BOTTLENECK",
                metadata_json={"label": "solves_bottleneck"},
            )

    # 1. Seed or retrieve each landmark paper and its ontology
    for paper in LANDMARK_PAPERS:
        key = paper["id_key"]
        title = paper["title"]
        pdf_bytes = generate_scholarly_pdf(title, paper.get("authors"), paper.get("abstract"))

        chash, spath, fsize = _ensure_cas_blob(pdf_bytes, blobs_dir)

        # Blob record
        blob_stmt = select(DocumentStorageBlobModel).where(
            DocumentStorageBlobModel.content_hash == chash
        )
        blob_res = await db.execute(blob_stmt)
        blob = blob_res.scalar_one_or_none()
        if not blob:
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

        # Document record
        doc_stmt = select(DocumentModel).where(
            DocumentModel.user_id == user_id,
            DocumentModel.title == title,
        )
        doc_res = await db.execute(doc_stmt)
        doc = doc_res.scalars().first()

        if not doc:
            doc = DocumentModel(
                id=uuid4(),
                user_id=user_id,
                blob_id=blob.id,
                filename=paper["filename"],
                title=title,
                authors=paper["authors"],
                publication_year=paper["publication_year"],
                content_hash=chash,
                file_size_bytes=fsize,
                page_count=paper["page_count"],
                chunk_count=1,
                status="completed",
                stage="completed",
                progress=100,
                is_persistent=True,
            )
            db.add(doc)
            await db.flush()

            # Create primary abstract chunk for RAG/grounding
            chunk = DocumentChunkModel(
                id=uuid4(),
                user_id=user_id,
                document_id=doc.id,
                chunk_index=0,
                page_number=1,
                content=paper["abstract"],
                bounding_boxes=[[72.0, 712.0, 540.0, 760.0]],
                token_count=len(paper["abstract"].split()),
            )
            db.add(chunk)
            await db.flush()
        else:
            # Ensure it is marked persistent & completed
            doc.is_persistent = True
            doc.status = "completed"
            doc.stage = "completed"
            await db.flush()

        # Summarize structured benchmarks and formulas for Paper metadata_json
        benchmarks_summary = [
            {
                "dataset": m.get("dataset"),
                "metric": m.get("metric_name", m.get("name")),
                "value": m.get("value"),
                "unit": m.get("unit"),
            }
            for m in paper.get("metrics", [])
        ]
        formulas_summary = [
            {
                "name": f.get("name"),
                "latex": f.get("latex"),
                "bottleneck_solved": f.get("bottleneck_solved"),
                "prerequisites": f.get("prerequisites", []),
            }
            for f in paper.get("formulas", [])
        ]
        paper_metadata = {
            "year": paper["publication_year"],
            "benchmarks": benchmarks_summary,
            "formulas": formulas_summary,
        }

        # Check or create GraphNodeModel for Paper
        paper_gnode_id = await _get_or_create_node(
            db=db,
            user_id=user_id,
            doc_id=doc.id,
            node_type="Paper",
            name=title,
            description=paper["abstract"],
            metadata_json=paper_metadata,
            cache=node_cache,
        )

        key_to_doc_id[key] = doc.id
        key_to_doc[key] = doc
        key_to_gnode_id[key] = paper_gnode_id

        # Seed Method entities and PROPOSES edges
        method_name_to_id: dict[str, UUID] = {}
        for method_info in paper.get("methods", []):
            method_id = await _get_or_create_node(
                db=db,
                user_id=user_id,
                doc_id=doc.id,
                node_type="Method",
                name=method_info["name"],
                description=method_info.get("description"),
                metadata_json={"proposed_by": title},
                cache=node_cache,
            )
            method_name_to_id[method_info["name"]] = method_id
            method_name_to_id[normalize_canonical_name(method_info["name"])] = method_id

            await _ensure_edge(
                db=db,
                user_id=user_id,
                doc_id=doc.id,
                source_id=paper_gnode_id,
                target_id=method_id,
                edge_type="PROPOSES",
                metadata_json={"label": "proposes"},
            )

        primary_method_id = list(method_name_to_id.values())[0] if method_name_to_id else None

        # Seed Dataset entities and EVALUATED_ON edges
        for dataset_info in paper.get("datasets", []):
            dataset_id = await _get_or_create_node(
                db=db,
                user_id=user_id,
                doc_id=doc.id,
                node_type="Dataset",
                name=dataset_info["name"],
                description=dataset_info.get("description"),
                metadata_json={"introduced_in": title},
                cache=node_cache,
            )

            # Connect Method -> Dataset
            if primary_method_id:
                await _ensure_edge(
                    db=db,
                    user_id=user_id,
                    doc_id=doc.id,
                    source_id=primary_method_id,
                    target_id=dataset_id,
                    edge_type="EVALUATED_ON",
                    metadata_json={"label": "evaluated_on"},
                )

            # Also connect Paper -> Dataset
            await _ensure_edge(
                db=db,
                user_id=user_id,
                doc_id=doc.id,
                source_id=paper_gnode_id,
                target_id=dataset_id,
                edge_type="EVALUATED_ON",
                metadata_json={"label": "evaluated_on"},
            )

        # Seed MetricResult entities and ACHIEVES edges
        for metric_info in paper.get("metrics", []):
            metric_meta = {
                "metric_name": metric_info.get("metric_name"),
                "value": metric_info.get("value"),
                "unit": metric_info.get("unit"),
                "dataset": metric_info.get("dataset"),
            }
            metric_id = await _get_or_create_node(
                db=db,
                user_id=user_id,
                doc_id=doc.id,
                node_type="MetricResult",
                name=metric_info["name"],
                description=metric_info.get(
                    "description", f"{metric_info['name']} benchmark result"
                ),
                metadata_json=metric_meta,
                cache=node_cache,
            )

            target_method = metric_info.get("method")
            method_source_id = (
                method_name_to_id.get(target_method or "")
                or method_name_to_id.get(normalize_canonical_name(target_method or ""))
                or primary_method_id
                or paper_gnode_id
            )

            await _ensure_edge(
                db=db,
                user_id=user_id,
                doc_id=doc.id,
                source_id=method_source_id,
                target_id=metric_id,
                edge_type="ACHIEVES",
                metadata_json={
                    "label": "achieves",
                    "value": metric_info.get("value"),
                    "unit": metric_info.get("unit"),
                },
            )

        # Seed Formula entities and provenance edges
        for formula_info in paper.get("formulas", []):
            f_meta = {
                "latex": formula_info["latex"],
                "variables": formula_info["variables"],
                "prerequisites": formula_info.get("prerequisites", []),
                "bottleneck_solved": formula_info.get("bottleneck_solved"),
            }
            formula_id = await _get_or_create_node(
                db=db,
                user_id=user_id,
                doc_id=doc.id,
                node_type="Formula",
                name=formula_info["name"],
                description=formula_info.get("description", formula_info["name"]),
                metadata_json=f_meta,
                cache=node_cache,
            )

            # Edge: Formula DEFINED_IN Paper
            await _ensure_edge(
                db=db,
                user_id=user_id,
                doc_id=doc.id,
                source_id=formula_id,
                target_id=paper_gnode_id,
                edge_type="DEFINED_IN",
                metadata_json={"label": "defined_in"},
            )

            # Edge: Formula DEFINED_IN primary Method (if any)
            if primary_method_id:
                await _ensure_edge(
                    db=db,
                    user_id=user_id,
                    doc_id=doc.id,
                    source_id=formula_id,
                    target_id=primary_method_id,
                    edge_type="DEFINED_IN",
                    metadata_json={"label": "defined_in"},
                )

            # Edge: Formula REQUIRES Prerequisite Formula
            for prereq_name in formula_info.get("prerequisites", []):
                prereq_id = await _get_or_create_node(
                    db=db,
                    user_id=user_id,
                    doc_id=None,
                    node_type="Formula",
                    name=prereq_name,
                    cache=node_cache,
                )
                await _ensure_edge(
                    db=db,
                    user_id=user_id,
                    doc_id=doc.id,
                    source_id=formula_id,
                    target_id=prereq_id,
                    edge_type="REQUIRES",
                    metadata_json={"label": "requires"},
                )

            # Edge: Formula DERIVES_FROM Base Formula
            derives_name = formula_info.get("derives_from")
            if derives_name:
                base_id = await _get_or_create_node(
                    db=db,
                    user_id=user_id,
                    doc_id=None,
                    node_type="Formula",
                    name=derives_name,
                    cache=node_cache,
                )
                await _ensure_edge(
                    db=db,
                    user_id=user_id,
                    doc_id=doc.id,
                    source_id=formula_id,
                    target_id=base_id,
                    edge_type="DERIVES_FROM",
                    metadata_json={"label": "derives_from"},
                )

            # Edge: Formula SOLVES_BOTTLENECK Concept
            solves_concept_name = formula_info.get("solves_concept") or formula_info.get(
                "bottleneck_solved"
            )
            if solves_concept_name:
                concept_id = await _get_or_create_node(
                    db=db,
                    user_id=user_id,
                    doc_id=doc.id,
                    node_type="Concept",
                    name=solves_concept_name,
                    description=formula_info.get("bottleneck_solved"),
                    cache=node_cache,
                )
                await _ensure_edge(
                    db=db,
                    user_id=user_id,
                    doc_id=doc.id,
                    source_id=formula_id,
                    target_id=concept_id,
                    edge_type="SOLVES_BOTTLENECK",
                    metadata_json={"label": "solves_bottleneck"},
                )

    # 2. Seed cross-paper citations in reference_items and graph_edges (CITES)
    for paper in LANDMARK_PAPERS:
        src_key = paper["id_key"]
        src_doc = key_to_doc[src_key]
        src_gnode_id = key_to_gnode_id[src_key]
        ref_idx = 0

        for target_key in paper["cites"]:
            target_doc = key_to_doc.get(target_key)
            target_gnode_id = key_to_gnode_id.get(target_key)
            if not target_doc or not target_gnode_id:
                continue

            ref_idx += 1
            # Check if reference item exists by resolved_document_id or ref_index
            ref_stmt = select(ReferenceItemModel).where(
                ReferenceItemModel.document_id == src_doc.id,
                (ReferenceItemModel.resolved_document_id == target_doc.id)
                | (ReferenceItemModel.ref_index == ref_idx),
            )
            ref_res = await db.execute(ref_stmt)
            existing_ref = ref_res.scalars().first()
            if existing_ref:
                existing_ref.resolved_document_id = target_doc.id
            else:
                ref_item = ReferenceItemModel(
                    id=uuid4(),
                    user_id=user_id,
                    document_id=src_doc.id,
                    ref_index=ref_idx,
                    raw_text=(
                        f"{target_doc.authors[0]} et al. "
                        f"({target_doc.publication_year}). {target_doc.title}."
                    ),
                    parsed_title=target_doc.title,
                    parsed_authors=target_doc.authors,
                    parsed_year=target_doc.publication_year,
                    resolved_document_id=target_doc.id,
                )
                db.add(ref_item)

            # Check graph edge
            await _ensure_edge(
                db=db,
                user_id=user_id,
                doc_id=src_doc.id,
                source_id=src_gnode_id,
                target_id=target_gnode_id,
                edge_type="CITES",
                metadata_json={"label": "cites"},
            )

    await db.commit()
    logger.info(
        "Successfully seeded landmark LLM papers and 4-entity graph",
        user_id=str(user_id),
        count=len(LANDMARK_PAPERS),
    )

    # 3. Seed compiled academic wiki pages
    await seed_landmark_wiki_pages_for_user(db, user_id)

    return len(LANDMARK_PAPERS)


async def seed_landmark_wiki_pages_for_user(
    db: AsyncSession,
    user_id: UUID,
) -> int:
    """Seed compiled academic wiki pages and research gaps for a user."""
    seeded = 0
    for page_data in LANDMARK_WIKI_PAGES:
        slug = page_data["slug"]
        stmt = select(WikiPageModel).where(
            WikiPageModel.user_id == user_id,
            WikiPageModel.slug == slug,
        )
        existing = (await db.execute(stmt)).scalar_one_or_none()
        if existing:
            existing.title = page_data["title"]
            existing.page_type = page_data["page_type"]
            existing.markdown_content = page_data["markdown_content"]
            existing.yaml_metadata = page_data["yaml_metadata"]
            existing.wikilinks = page_data["wikilinks"]
        else:
            new_page = WikiPageModel(
                user_id=user_id,
                slug=slug,
                title=page_data["title"],
                page_type=page_data["page_type"],
                markdown_content=page_data["markdown_content"],
                yaml_metadata=page_data["yaml_metadata"],
                wikilinks=page_data["wikilinks"],
            )
            db.add(new_page)
            seeded += 1
    await db.commit()
    logger.info(
        "Successfully seeded landmark wiki pages",
        user_id=str(user_id),
        total=len(LANDMARK_WIKI_PAGES),
        new=seeded,
    )
    return len(LANDMARK_WIKI_PAGES)


async def repair_corrupted_landmark_wiki_pages(
    db: AsyncSession,
    user_id: UUID | None = None,
) -> int:
    """Repair any existing WikiPageModel rows that contain '922233' or control chars
    with canonical content."""
    canonical_by_slug = {p["slug"]: p for p in LANDMARK_WIKI_PAGES}
    slugs = list(canonical_by_slug.keys())

    stmt = select(WikiPageModel).where(WikiPageModel.slug.in_(slugs))
    if user_id is not None:
        stmt = stmt.where(WikiPageModel.user_id == user_id)

    res = await db.execute(stmt)
    pages = res.scalars().all()
    repaired_count = 0

    for page in pages:
        canonical = canonical_by_slug.get(page.slug)
        if not canonical:
            continue

        content = page.markdown_content or ""
        # Check if content contains bash PID expansion '922233', ASCII control chars,
        # or broken unescaped tokens
        is_corrupted = (
            "922233" in content
            or "\x07" in content
            or "\x08" in content
            or "\x0c" in content
            or " rac{" in content
            or " ext{" in content
            or " ight)" in content
            or " ight]" in content
        )

        if is_corrupted:
            page.markdown_content = canonical["markdown_content"]
            page.title = canonical["title"]
            page.page_type = canonical["page_type"]
            page.yaml_metadata = canonical.get("yaml_metadata", {})
            page.wikilinks = canonical.get("wikilinks", [])
            repaired_count += 1

    if repaired_count > 0:
        await db.commit()
        logger.info(
            "repaired_corrupted_landmark_wiki_pages",
            user_id=str(user_id) if user_id else "all",
            count=repaired_count,
        )

    return repaired_count
