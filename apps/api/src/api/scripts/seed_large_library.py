# ruff: noqa: E501
"""Deterministic Large-Scale Academic Paper Seeder (100 Papers across 5 Research Folders).

Seeds 100 authentic, highly-cited landmark papers into user's library with:
- 5 Multi-disciplinary Research Folders (20 papers each)
- Physical CAS PDF blobs in storage/blobs/
- Document chunks for semantic search & RAG
- KnowledgeGraphNodeModel (GraphNodeModel) with group='paper' and degree
- KnowledgeGraphEdgeModel (GraphEdgeModel) with edge_type='CITES'
- ReferenceItemModel cross-paper citation links

Usage:
    uv run python -m api.scripts.seed_large_library
    uv run python -m api.scripts.seed_large_library --email dev@verischolar.edu.vn
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.db.models.blob import DocumentStorageBlobModel
from api.db.models.chunk import DocumentChunkModel
from api.db.models.document import DocumentModel
from api.db.models.folder import FolderModel
from api.db.models.graph import GraphEdgeModel, GraphNodeModel
from api.db.models.reference import ReferenceItemModel
from api.db.models.user import UserModel
from api.db.session import AsyncSessionLocal
from api.services.landmark_papers_seeder import generate_scholarly_pdf

logger = structlog.get_logger("api.scripts.seed_large_library")

# Domain Model Aliases for Knowledge Graph
KnowledgeGraphNodeModel = GraphNodeModel
KnowledgeGraphEdgeModel = GraphEdgeModel

TARGET_USER_EMAIL = "dev@verischolar.edu.vn"
TARGET_USER_ID = UUID("86e50ea5-fb9b-4aff-a1ae-319857e6c8a4")

RESEARCH_FOLDERS: list[dict[str, Any]] = [
    {
        "name": "Artificial Intelligence & Foundation Models",
        "color": "#6366f1",
        "description": "Foundational neural architectures, large language models, alignment, efficiency, and generative AI.",
    },
    {
        "name": "Software Engineering & Programming Languages",
        "color": "#10b981",
        "description": "Code generation models, automated program repair, type inference, program analysis, and formal verification.",
    },
    {
        "name": "Computer Vision & Multimodal Perception",
        "color": "#f59e0b",
        "description": "Deep visual recognition, vision transformers, multimodal perception, neural radiance fields, and diffusion synthesis.",
    },
    {
        "name": "Distributed Systems & Cloud Computing",
        "color": "#3b82f6",
        "description": "Distributed consensus, planet-scale databases, cluster scheduling, and high-performance ML serving runtimes.",
    },
    {
        "name": "Information Retrieval & Graph Intelligence",
        "color": "#8b5cf6",
        "description": "Dense passage retrieval, graph neural networks, knowledge graphs, and graph-augmented generation.",
    },
]

# 100 Landmark Academic Papers (20 per folder)
PAPERS_DATA: list[dict[str, Any]] = [
    # =========================================================================
    # Folder 1: Artificial Intelligence & Foundation Models (20 papers)
    # =========================================================================
    {
        "id_key": "ai_attention",
        "folder_name": "Artificial Intelligence & Foundation Models",
        "title": "Attention Is All You Need",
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
        "venue": "NeurIPS 2017",
        "doi": "10.48550/arXiv.1706.03762",
        "page_count": 15,
        "abstract": (
            "We propose a new simple network architecture, the Transformer, based solely on attention mechanisms, "
            "dispensing with recurrence and convolutions entirely. Experiments on two machine translation tasks "
            "show these models to be superior in quality while being more parallelizable and requiring significantly less time to train."
        ),
        "cites": [],
    },
    {
        "id_key": "ai_gpt3",
        "folder_name": "Artificial Intelligence & Foundation Models",
        "title": "Language Models are Few-Shot Learners",
        "authors": [
            "Tom B. Brown",
            "Benjamin Mann",
            "Nick Ryder",
            "Melanie Subbiah",
            "Jared Kaplan",
            "Prafulla Dhariwal",
            "Arvind Neelakantan",
            "Dario Amodei",
        ],
        "publication_year": 2020,
        "venue": "NeurIPS 2020",
        "doi": "10.48550/arXiv.2005.14165",
        "page_count": 75,
        "abstract": (
            "We demonstrate that scaling up language models greatly improves task-agnostic, few-shot performance, "
            "sometimes even reaching competitiveness with prior state-of-the-art fine-tuning approaches. We train GPT-3, "
            "an autoregressive language model with 175 billion parameters, across dozens of NLP benchmarks without gradient updates."
        ),
        "cites": ["ai_attention"],
    },
    {
        "id_key": "ai_bert",
        "folder_name": "Artificial Intelligence & Foundation Models",
        "title": "BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding",
        "authors": ["Jacob Devlin", "Ming-Wei Chang", "Kenton Lee", "Kristina Toutanova"],
        "publication_year": 2019,
        "venue": "NAACL 2019",
        "doi": "10.48550/arXiv.1810.04805",
        "page_count": 16,
        "abstract": (
            "We introduce a new language representation model called BERT, which stands for Bidirectional Encoder "
            "Representations from Transformers. BERT is designed to pre-train deep bidirectional representations from "
            "unlabeled text by jointly conditioning on both left and right context in all layers."
        ),
        "cites": ["ai_attention"],
    },
    {
        "id_key": "ai_llama",
        "folder_name": "Artificial Intelligence & Foundation Models",
        "title": "LLaMA: Open and Efficient Foundation Language Models",
        "authors": [
            "Hugo Touvron",
            "Thibaut Lavril",
            "Gautier Izacard",
            "Xavier Martinet",
            "Marie-Anne Lachaux",
            "Timothée Lacroix",
            "Guillaume Lample",
        ],
        "publication_year": 2023,
        "venue": "arXiv 2023",
        "doi": "10.48550/arXiv.2302.13971",
        "page_count": 26,
        "abstract": (
            "We introduce LLaMA, a collection of foundation language models ranging from 7B to 65B parameters. "
            "We train our models on trillions of tokens, showing that it is possible to train state-of-the-art models "
            "using publicly available datasets exclusively, without resorting to proprietary datasets."
        ),
        "cites": ["ai_attention", "ai_gpt3", "ai_flashattn"],
    },
    {
        "id_key": "ai_llama2",
        "folder_name": "Artificial Intelligence & Foundation Models",
        "title": "Llama 2: Open Foundation and Fine-Tuned Chat Models",
        "authors": [
            "Hugo Touvron",
            "Louis Martin",
            "Kevin Stone",
            "Peter Albert",
            "Amjad Almahairi",
            "Yasmine Babaei",
            "Nikolay Bashlykov",
        ],
        "publication_year": 2023,
        "venue": "arXiv 2023",
        "doi": "10.48550/arXiv.2307.09288",
        "page_count": 77,
        "abstract": (
            "We develop and release Llama 2, a collection of pretrained and fine-tuned large language models (LLMs) "
            "ranging from 7B to 70B parameters. Our fine-tuned LLMs, called Llama 2-Chat, are optimized for dialogue "
            "use cases and outperform open-source chat models on most benchmarks."
        ),
        "cites": ["ai_llama", "ai_instructgpt", "ai_flashattn"],
    },
    {
        "id_key": "ai_instructgpt",
        "folder_name": "Artificial Intelligence & Foundation Models",
        "title": "Training language models to follow instructions with human feedback",
        "authors": [
            "Long Ouyang",
            "Jeffrey Wu",
            "Xu Jiang",
            "Diogo Almeida",
            "Carroll Wainwright",
            "Pamela Mishkin",
            "Alex Ray",
        ],
        "publication_year": 2022,
        "venue": "NeurIPS 2022",
        "doi": "10.48550/arXiv.2203.02155",
        "page_count": 68,
        "abstract": (
            "Making language models bigger does not inherently make them better at following a user's intent. "
            "We show an avenue for aligning language models with user intent on a wide range of tasks by "
            "fine-tuning with human feedback using reinforcement learning (RLHF)."
        ),
        "cites": ["ai_gpt3", "ai_attention"],
    },
    {
        "id_key": "ai_dpo",
        "folder_name": "Artificial Intelligence & Foundation Models",
        "title": "Direct Preference Optimization: Your Language Model is Secretly a Reward Model",
        "authors": [
            "Rafael Rafailov",
            "Archit Sharma",
            "Eric Mitchell",
            "Stefano Ermon",
            "Christopher D. Manning",
            "Chelsea Finn",
        ],
        "publication_year": 2023,
        "venue": "NeurIPS 2023",
        "doi": "10.48550/arXiv.2305.18290",
        "page_count": 24,
        "abstract": (
            "While reinforcement learning from human feedback (RLHF) is powerful, it is complex and unstable. "
            "We propose Direct Preference Optimization (DPO), which implicitly optimizes the same objective as RLHF "
            "with a simple binary cross-entropy loss over preferred and dispreferred response pairs directly."
        ),
        "cites": ["ai_instructgpt", "ai_llama"],
    },
    {
        "id_key": "ai_lora",
        "folder_name": "Artificial Intelligence & Foundation Models",
        "title": "LoRA: Low-Rank Adaptation of Large Language Models",
        "authors": [
            "Edward J. Hu",
            "Yelong Shen",
            "Phillip Wallis",
            "Zeyuan Allen-Zhu",
            "Yuanzhi Li",
            "Shean Wang",
            "Weizhu Chen",
        ],
        "publication_year": 2022,
        "venue": "ICLR 2022",
        "doi": "10.48550/arXiv.2106.09685",
        "page_count": 26,
        "abstract": (
            "We propose Low-Rank Adaptation (LoRA), which freezes pre-trained model weights and injects trainable "
            "rank decomposition matrices into each layer of the Transformer architecture, greatly reducing the "
            "number of trainable parameters for downstream tasks without introducing inference latency."
        ),
        "cites": ["ai_gpt3", "ai_bert", "ai_attention"],
    },
    {
        "id_key": "ai_qlora",
        "folder_name": "Artificial Intelligence & Foundation Models",
        "title": "QLoRA: Efficient Finetuning of Quantized LLMs",
        "authors": ["Tim Dettmers", "Artidoro Pagnoni", "Ari Holtzman", "Luke Zettlemoyer"],
        "publication_year": 2023,
        "venue": "NeurIPS 2023",
        "doi": "10.48550/arXiv.2305.14314",
        "page_count": 26,
        "abstract": (
            "We present QLoRA, an efficient finetuning approach that reduces memory usage enough to finetune a "
            "65B parameter model on a single 48GB GPU while preserving full 16-bit finetuning task performance. "
            "QLoRA backpropagates gradients through a frozen 4-bit quantized base model into Low Rank Adapters."
        ),
        "cites": ["ai_lora", "ai_llama"],
    },
    {
        "id_key": "ai_mamba",
        "folder_name": "Artificial Intelligence & Foundation Models",
        "title": "Mamba: Linear-Time Sequence Modeling with Selective State Spaces",
        "authors": ["Albert Gu", "Tri Dao"],
        "publication_year": 2023,
        "venue": "arXiv 2023",
        "doi": "10.48550/arXiv.2312.00752",
        "page_count": 33,
        "abstract": (
            "Foundational subquadratic-time architectures such as linear attention and state space models (SSMs) "
            "address the quadratic scaling of Transformers but struggle with content-based reasoning. We introduce "
            "Mamba, incorporating data-dependent selective SSM parameters computed via a hardware-aware parallel scan."
        ),
        "cites": ["ai_attention", "ai_flashattn"],
    },
    {
        "id_key": "ai_flashattn",
        "folder_name": "Artificial Intelligence & Foundation Models",
        "title": "FlashAttention: Fast and Memory-Efficient Exact Attention with IO-Awareness",
        "authors": ["Tri Dao", "Daniel Y. Fu", "Stefano Ermon", "Atri Rudra", "Christopher Ré"],
        "publication_year": 2022,
        "venue": "NeurIPS 2022",
        "doi": "10.48550/arXiv.2205.14135",
        "page_count": 32,
        "abstract": (
            "Transformers are slow and memory-intensive on long sequences, as time and memory complexity of self-attention "
            "are quadratic in sequence length. We propose FlashAttention, an IO-aware exact attention algorithm that uses "
            "tiling to reduce memory reads/writes between GPU high bandwidth memory (HBM) and SRAM."
        ),
        "cites": ["ai_attention"],
    },
    {
        "id_key": "ai_flashattn2",
        "folder_name": "Artificial Intelligence & Foundation Models",
        "title": "FlashAttention-2: Faster Attention with Better Parallelism and Work Partitioning",
        "authors": ["Tri Dao"],
        "publication_year": 2024,
        "venue": "ICLR 2024",
        "doi": "10.48550/arXiv.2307.08691",
        "page_count": 14,
        "abstract": (
            "FlashAttention has become the standard for fast exact attention. We present FlashAttention-2, optimizing "
            "work partitioning between thread blocks and warps on GPUs to achieve 2x speedup over FlashAttention, "
            "reaching up to 73% of theoretical peak FLOPs on A100 GPUs."
        ),
        "cites": ["ai_flashattn", "ai_attention"],
    },
    {
        "id_key": "ai_moe",
        "folder_name": "Artificial Intelligence & Foundation Models",
        "title": "Outrageously Large Neural Networks: The Sparsely-Gated Mixture-of-Experts Layer",
        "authors": [
            "Noam Shazeer",
            "Azalia Mirhoseini",
            "Krzysztof Maziarz",
            "Andy Davis",
            "Quoc Le",
            "Geoffrey Hinton",
            "Jeff Dean",
        ],
        "publication_year": 2017,
        "venue": "ICLR 2017",
        "doi": "10.48550/arXiv.1701.06538",
        "page_count": 19,
        "abstract": (
            "We introduce a Sparsely-Gated Mixture-of-Experts (MoE) layer, consisting of up to thousands of feed-forward "
            "sub-networks, where a trainable gating network selects a sparse combination of experts to process each input, "
            "achieving greater than 1000x capacity increases with minor computational overhead."
        ),
        "cites": ["ai_attention"],
    },
    {
        "id_key": "ai_mixtral",
        "folder_name": "Artificial Intelligence & Foundation Models",
        "title": "Mixtral of Experts",
        "authors": [
            "Albert Q. Jiang",
            "Alexandre Sablayrolles",
            "Antoine Roux",
            "Arthur Mensch",
            "Blanche Savary",
            "Chris Bamford",
            "Devendra Singh Chaplot",
        ],
        "publication_year": 2024,
        "venue": "arXiv 2024",
        "doi": "10.48550/arXiv.2401.04088",
        "page_count": 22,
        "abstract": (
            "We introduce Mixtral 8x7B, a Sparse Mixture of Experts (SMoE) language model with open weights. "
            "Mixtral outperforms Llama 2 70B on most benchmarks while achieving 6x faster inference than a 70B dense model "
            "by routing each token to 2 out of 8 feedforward experts at each layer."
        ),
        "cites": ["ai_moe", "ai_llama", "ai_flashattn"],
    },
    {
        "id_key": "ai_deepseek_v2",
        "folder_name": "Artificial Intelligence & Foundation Models",
        "title": "DeepSeek-V2: A Strong, Economical, and Efficient Mixture-of-Experts Language Model",
        "authors": [
            "DeepSeek-AI",
            "Aojun Xiao",
            "Bei Feng",
            "Bing Xue",
            "Chao Qu",
            "Chengda Lu",
            "Chenggang Zhao",
        ],
        "publication_year": 2024,
        "venue": "arXiv 2024",
        "doi": "10.48550/arXiv.2405.04434",
        "page_count": 42,
        "abstract": (
            "We present DeepSeek-V2, an open-source Mixture-of-Experts language model featuring Multi-head Latent "
            "Attention (MLA) and DeepSeekMoE architecture. MLA compresses Key-Value cache into low-dimensional latent "
            "vectors, significantly boosting inference throughput and training efficiency."
        ),
        "cites": ["ai_moe", "ai_mixtral", "ai_llama2"],
    },
    {
        "id_key": "ai_constitutional",
        "folder_name": "Artificial Intelligence & Foundation Models",
        "title": "Constitutional AI: Harmlessness from AI Feedback",
        "authors": [
            "Yuntao Bai",
            "Saurav Kadavath",
            "Amanda Askell",
            "John Aslanides",
            "Anna Chen",
            "Nicholas Joseph",
            "Dario Amodei",
        ],
        "publication_year": 2022,
        "venue": "arXiv 2022",
        "doi": "10.48550/arXiv.2212.08073",
        "page_count": 53,
        "abstract": (
            "We experiment with methods for training a harmless AI assistant through self-improvement, without human labels "
            "for identifying harms. The only human oversight is provided through a list of principles or constitutional rules, "
            "generating fine-tuning data via AI feedback (RLAIF)."
        ),
        "cites": ["ai_instructgpt", "ai_gpt3"],
    },
    {
        "id_key": "ai_cot",
        "folder_name": "Artificial Intelligence & Foundation Models",
        "title": "Chain-of-Thought Prompting Elicits Reasoning in Large Language Models",
        "authors": [
            "Jason Wei",
            "Xuezhi Wang",
            "Dale Schuurmans",
            "Maarten Bosma",
            "Brian Ichter",
            "Fei Xia",
            "Quoc Le",
            "Denny Zhou",
        ],
        "publication_year": 2022,
        "venue": "NeurIPS 2022",
        "doi": "10.48550/arXiv.2201.11903",
        "page_count": 42,
        "abstract": (
            "We explore how generating a chain of thought—a series of intermediate reasoning steps—significantly improves "
            "the ability of large language models to perform complex reasoning. Chain-of-thought prompting enables "
            "sufficiently large language models to solve multi-step math and symbolic problems."
        ),
        "cites": ["ai_gpt3", "ai_attention"],
    },
    {
        "id_key": "ai_react",
        "folder_name": "Artificial Intelligence & Foundation Models",
        "title": "ReAct: Synergizing Reasoning and Acting in Language Models",
        "authors": [
            "Shunyu Yao",
            "Jeffrey Zhao",
            "Dian Yu",
            "Nan Du",
            "Izhak Shafran",
            "Karthik Narasimhan",
            "Yuan Cao",
        ],
        "publication_year": 2023,
        "venue": "ICLR 2023",
        "doi": "10.48550/arXiv.2210.03629",
        "page_count": 33,
        "abstract": (
            "While large language models (LLMs) demonstrate impressive reasoning and tool use capabilities, these abilities "
            "have largely been studied in isolation. We introduce ReAct, interleaving reasoning traces and task-specific "
            "actions to yield higher interpretability, factual grounding, and decision-making accuracy."
        ),
        "cites": ["ai_cot", "ai_gpt3"],
    },
    {
        "id_key": "ai_ddpm",
        "folder_name": "Artificial Intelligence & Foundation Models",
        "title": "Denoising Diffusion Probabilistic Models",
        "authors": ["Jonathan Ho", "Ajay Jain", "Pieter Abbeel"],
        "publication_year": 2020,
        "venue": "NeurIPS 2020",
        "doi": "10.48550/arXiv.2006.11239",
        "page_count": 25,
        "abstract": (
            "We present high quality image synthesis results using diffusion probabilistic models, a class of latent "
            "variable models inspired by non-equilibrium thermodynamics. Our models are trained using a weighted "
            "variational bound designed according to a novel connection between diffusion models and denoising score matching."
        ),
        "cites": [],
    },
    {
        "id_key": "ai_clip",
        "folder_name": "Artificial Intelligence & Foundation Models",
        "title": "Learning Transferable Visual Models From Natural Language Supervision",
        "authors": [
            "Alec Radford",
            "Jong Wook Kim",
            "Chris Hallacy",
            "Aditya Ramesh",
            "Gabriel Goh",
            "Sandhini Agarwal",
            "Ilya Sutskever",
        ],
        "publication_year": 2021,
        "venue": "ICML 2021",
        "doi": "10.48550/arXiv.2103.00020",
        "page_count": 48,
        "abstract": (
            "State-of-the-art computer vision systems are trained to predict a fixed set of predetermined categories. "
            "We demonstrate that the simple pre-training task of predicting which caption goes with which image "
            "(contrastive language-image pre-training, CLIP) yields highly flexible representations transferrable across tasks."
        ),
        "cites": ["ai_attention", "cv_resnet"],
    },
    # =========================================================================
    # Folder 2: Software Engineering & Programming Languages (20 papers)
    # =========================================================================
    {
        "id_key": "se_codex",
        "folder_name": "Software Engineering & Programming Languages",
        "title": "Evaluating Large Language Models Trained on Code",
        "authors": [
            "Mark Chen",
            "Jerry Tworek",
            "Heewoo Jun",
            "Qiming Yuan",
            "Henrique Ponde de Oliveira Pinto",
            "Jared Kaplan",
            "Greg Brockman",
        ],
        "publication_year": 2021,
        "venue": "arXiv 2021",
        "doi": "10.48550/arXiv.2107.03374",
        "page_count": 35,
        "abstract": (
            "We introduce Codex, a GPT language model fine-tuned on publicly available code from GitHub, and study its "
            "Python code-writing capabilities. A production version of Codex powers GitHub Copilot. We also release "
            "HumanEval, a benchmark dataset for assessing code synthesis from docstrings."
        ),
        "cites": ["ai_gpt3", "ai_attention"],
    },
    {
        "id_key": "se_codebert",
        "folder_name": "Software Engineering & Programming Languages",
        "title": "CodeBERT: A Pre-Trained Model for Programming and Natural Languages",
        "authors": [
            "Zhangyin Feng",
            "Daya Guo",
            "Duyu Tang",
            "Nan Duan",
            "Xiaocheng Feng",
            "Ming Gong",
            "Ming Zhou",
        ],
        "publication_year": 2020,
        "venue": "EMNLP 2020",
        "doi": "10.48550/arXiv.2002.08155",
        "page_count": 10,
        "abstract": (
            "We present CodeBERT, a bimodal pre-trained model for natural language (NL) and programming language (PL) "
            "such as Python, Java, JavaScript, and PHP. CodeBERT is trained with a hybrid objective function including "
            "masked language modeling and replaced token detection."
        ),
        "cites": ["ai_bert", "ai_attention"],
    },
    {
        "id_key": "se_graphcodebert",
        "folder_name": "Software Engineering & Programming Languages",
        "title": "GraphCodeBERT: Pre-training Code Representations with Data Flow",
        "authors": [
            "Daya Guo",
            "Shuo Ren",
            "Shuai Lu",
            "Zhangyin Feng",
            "Duyu Tang",
            "Shujie Liu",
            "Nan Duan",
        ],
        "publication_year": 2021,
        "venue": "ICLR 2021",
        "doi": "10.48550/arXiv.2009.08366",
        "page_count": 18,
        "abstract": (
            "Instead of taking syntactic-level structure such as Abstract Syntax Tree (AST), we propose GraphCodeBERT "
            "which leverages data flow in pre-training. Data flow is a semantic graph capturing the relation of value "
            "dependency among variables, substantially improving code clone detection and code translation."
        ),
        "cites": ["se_codebert", "ir_gcn"],
    },
    {
        "id_key": "se_starcoder",
        "folder_name": "Software Engineering & Programming Languages",
        "title": "StarCoder: may the source be with you!",
        "authors": [
            "Raymond Li",
            "Loubna Ben Allal",
            "Yangtian Zi",
            "Niklas Muennighoff",
            "Denis Kocetkov",
            "Chenghao Mou",
            "Jia Li",
        ],
        "publication_year": 2023,
        "venue": "TMLR 2023",
        "doi": "10.48550/arXiv.2305.06161",
        "page_count": 88,
        "abstract": (
            "The BigCode community introduces StarCoder, a 15.5B parameter language model trained on permissively licensed "
            "data from GitHub across 80+ programming languages. StarCoder features 8K context length, multi-query attention, "
            "and Fill-in-the-Middle capabilities."
        ),
        "cites": ["se_codex", "ai_llama"],
    },
    {
        "id_key": "se_codellama",
        "folder_name": "Software Engineering & Programming Languages",
        "title": "CodeLlama: Open Foundation Models for Code",
        "authors": [
            "Baptiste Rozière",
            "Jonas Gehring",
            "Fabian Gloeckle",
            "Sten Sootla",
            "Itai Gat",
            "Tal Remez",
            "Jérémy Rapin",
        ],
        "publication_year": 2023,
        "venue": "arXiv 2023",
        "doi": "10.48550/arXiv.2308.12950",
        "page_count": 49,
        "abstract": (
            "We release Code Llama, a family of large language models for code based on Llama 2 providing state-of-the-art "
            "performance among open models, infilling capabilities, support for large input contexts up to 100k tokens, "
            "and zero-shot instruction following for programming tasks."
        ),
        "cites": ["ai_llama2", "se_codex", "ai_flashattn"],
    },
    {
        "id_key": "se_apr_survey",
        "folder_name": "Software Engineering & Programming Languages",
        "title": "Automated Program Repair: A Survey",
        "authors": ["Claire Le Goues", "Michael Pradel", "Abhik Roychoudhury"],
        "publication_year": 2019,
        "venue": "IEEE TSE 2019",
        "doi": "10.1109/TSE.2019.2918951",
        "page_count": 28,
        "abstract": (
            "Automated program repair (APR) has grown into a major subfield of software engineering. This comprehensive "
            "survey systematically reviews generate-and-validate, semantics-driven, and learning-based repair techniques, "
            "analyzing benchmark fidelity and overfitting challenges."
        ),
        "cites": ["se_deep_bug_fix"],
    },
    {
        "id_key": "se_deep_bug_fix",
        "folder_name": "Software Engineering & Programming Languages",
        "title": "Deep Learning for Automated Bug Fixing: How Far Are We?",
        "authors": [
            "Michele Tufano",
            "Cody Watson",
            "Gabriele Bavota",
            "Massimiliano Di Penta",
            "Martin White",
            "Denys Poshyvanyk",
        ],
        "publication_year": 2019,
        "venue": "ICSE 2019",
        "doi": "10.1109/ICSE.2019.00027",
        "page_count": 12,
        "abstract": (
            "We investigate the potential of Neural Machine Translation (NMT) techniques to automatically learn bug-fixing "
            "patches from millions of code diffs in open-source projects, analyzing the syntactic validity and semantic "
            "accuracy of synthesized patches."
        ),
        "cites": ["ai_attention", "se_codex"],
    },
    {
        "id_key": "se_typewriter",
        "folder_name": "Software Engineering & Programming Languages",
        "title": "TypeWriter: Neural Type Prediction with Search-based Validation",
        "authors": ["Michael Pradel", "Georgios Gousios", "Jason Liu", "Satish Chandra"],
        "publication_year": 2020,
        "venue": "ACM FSE 2020",
        "doi": "10.1145/3368089.3409715",
        "page_count": 12,
        "abstract": (
            "Gradually typed languages like Python and TypeScript require manual type annotations. We present TypeWriter, "
            "combining deep learning type predictions with a search-based type checker to guarantee that accepted annotations "
            "are statically type-safe."
        ),
        "cites": ["ai_bert", "se_codebert"],
    },
    {
        "id_key": "se_autotuning",
        "folder_name": "Software Engineering & Programming Languages",
        "title": "A Survey on Compiler Autotuning using Machine Learning",
        "authors": [
            "Amir H. Ashouri",
            "William T. Killian",
            "John Cavazos",
            "Gianluca Palermo",
            "Cristina Silvano",
        ],
        "publication_year": 2018,
        "venue": "ACM CSUR 2018",
        "doi": "10.1145/3197978",
        "page_count": 42,
        "abstract": (
            "Modern optimizing compilers offer vast heuristic search spaces of transformation flags and pass orders. "
            "This survey explores machine learning-guided compiler optimization and autotuning methods across diverse architectures."
        ),
        "cites": ["se_symbolic_exec"],
    },
    {
        "id_key": "se_afl",
        "folder_name": "Software Engineering & Programming Languages",
        "title": "Historical and Technical Overview of American Fuzzy Lop",
        "authors": ["Michal Zalewski"],
        "publication_year": 2016,
        "venue": "Google Technical Report 2016",
        "doi": "10.5555/afl.whitepaper",
        "page_count": 22,
        "abstract": (
            "American Fuzzy Lop (AFL) is a coverage-guided genetic fuzzer that instruments target binaries at compile time "
            "to monitor branch transitions via a compact 64KB shared memory bitmap, dramatically improving bug finding efficiency."
        ),
        "cites": [],
    },
    {
        "id_key": "se_fuzzing_survey",
        "folder_name": "Software Engineering & Programming Languages",
        "title": "Fuzzing: Art, Science, and Engineering",
        "authors": [
            "Valentin J. M. Manès",
            "HyungSeok Han",
            "Choongwoo Han",
            "Sang Kil Cha",
            "Manuel Egele",
            "Edward J. Schwartz",
            "Maverick Woo",
        ],
        "publication_year": 2019,
        "venue": "IEEE TSE 2019",
        "doi": "10.1109/TSE.2019.2946563",
        "page_count": 36,
        "abstract": (
            "Fuzz testing has become a staple of automated software vulnerability discovery. We propose a unified conceptual "
            "framework classifying fuzzers into black-box, grey-box, and white-box taxonomies with empirical performance metrics."
        ),
        "cites": ["se_afl", "se_afl_markov"],
    },
    {
        "id_key": "se_afl_markov",
        "folder_name": "Software Engineering & Programming Languages",
        "title": "Coverage-based Greybox Fuzzing as Markov Chains",
        "authors": ["Marcel Böhme", "Van-Thuan Pham", "Abhik Roychoudhury"],
        "publication_year": 2016,
        "venue": "ACM CCS 2016",
        "doi": "10.1145/2976749.2978428",
        "page_count": 12,
        "abstract": (
            "We model coverage-based greybox fuzzing (CGF) as a Markov chain where states represent visited program execution paths. "
            "We introduce AFLFast, assigning power schedules to focus mutations on low-frequency paths, discovering bugs an order of magnitude faster."
        ),
        "cites": ["se_afl"],
    },
    {
        "id_key": "se_rustbelt",
        "folder_name": "Software Engineering & Programming Languages",
        "title": "RustBelt: Securing the Foundations of the Rust Programming Language",
        "authors": ["Ralf Jung", "Jacques-Henri Jourdan", "Robbert Krebbers", "Derek Dreyer"],
        "publication_year": 2018,
        "venue": "ACM POPL 2018",
        "doi": "10.1145/3158154",
        "page_count": 34,
        "abstract": (
            "Rust is the first systems language that promises both type safety and low-level control. We provide the first "
            "rigorous formal foundation for Rust's safety claims: RustBelt, a semantic soundness proof in Coq formalizing Rust's "
            "ownership, borrowing, and concurrency invariants in Iris."
        ),
        "cites": ["se_compcert"],
    },
    {
        "id_key": "se_compcert",
        "folder_name": "Software Engineering & Programming Languages",
        "title": "Formal Verification of a Realistic Compiler",
        "authors": ["Xavier Leroy"],
        "publication_year": 2009,
        "venue": "CACM 2009",
        "doi": "10.1145/1538788.1538814",
        "page_count": 10,
        "abstract": (
            "This paper gives an overview of the CompCert verified compiler, which compiles a substantial subset of C into "
            "PowerPC and ARM assembly. The compiler is proved correct in the Coq proof assistant, ensuring generated machine code "
            "preserves source program semantics."
        ),
        "cites": [],
    },
    {
        "id_key": "se_symbolic_exec",
        "folder_name": "Software Engineering & Programming Languages",
        "title": "Symbolic Execution for Software Testing in Practice",
        "authors": ["Cristian Cadar", "Koushik Sen"],
        "publication_year": 2013,
        "venue": "CACM 2013",
        "doi": "10.1145/2408776.2408795",
        "page_count": 9,
        "abstract": (
            "Symbolic execution executes programs with symbolic inputs and translates path conditions into constraint solver queries (SMT). "
            "We describe key advances in constraint solving and path explosion mitigation that brought symbolic execution to industrial production."
        ),
        "cites": ["se_klee"],
    },
    {
        "id_key": "se_klee",
        "folder_name": "Software Engineering & Programming Languages",
        "title": "KLEE: Unassisted and Automatic Generation of High-Coverage Tests for Complex Systems Programs",
        "authors": ["Cristian Cadar", "Daniel Dunbar", "Dawson Engler"],
        "publication_year": 2008,
        "venue": "OSDI 2008",
        "doi": "10.5555/1855741.1855756",
        "page_count": 16,
        "abstract": (
            "We present KLEE, a symbolic execution tool capable of automatically generating high-coverage tests for real systems code. "
            "Applied to all 89 GNU Coreutils utilities, KLEE achieved over 90% average line coverage and identified dozens of previously unknown bugs."
        ),
        "cites": ["se_symbolic_exec"],
    },
    {
        "id_key": "se_syntax_completion",
        "folder_name": "Software Engineering & Programming Languages",
        "title": "A Syntax-Directed Approach to Neural Code Completion",
        "authors": [
            "Alexey Svyatkovskiy",
            "Shao Kun Deng",
            "Shengyu Fu",
            "Neel Sundaresan",
        ],
        "publication_year": 2021,
        "venue": "ICSE 2021",
        "doi": "10.1145/3468264.3468535",
        "page_count": 12,
        "abstract": (
            "We present a syntax-directed neural code completion model that restricts language model candidate tokens based on "
            "grammar production rules and compiler symbol tables, substantially reducing syntactic errors in multi-line code generation."
        ),
        "cites": ["se_treesitter", "ai_gpt3"],
    },
    {
        "id_key": "se_treesitter",
        "folder_name": "Software Engineering & Programming Languages",
        "title": "Tree-sitter: An Incremental Parsing System for Programming Tools",
        "authors": ["Max Brunsfeld", "Patrick Thomson", "Nathan Sobo"],
        "publication_year": 2018,
        "venue": "GitHub Engineering 2018",
        "doi": "10.5555/treesitter.2018",
        "page_count": 18,
        "abstract": (
            "Tree-sitter is a concrete syntax tree parser generator for programming languages that parses code incrementally "
            "as the programmer edits, providing sub-millisecond syntax tree updates with robust error recovery for modern code editors."
        ),
        "cites": [],
    },
    {
        "id_key": "se_self_refine",
        "folder_name": "Software Engineering & Programming Languages",
        "title": "Self-Refine: Iterative Refinement with Self-Feedback",
        "authors": [
            "Aman Madaan",
            "Niket Tandon",
            "Prakhar Gupta",
            "Skyler Hallinan",
            "Luyu Gao",
            "Uri Alon",
            "Yiming Yang",
        ],
        "publication_year": 2023,
        "venue": "NeurIPS 2023",
        "doi": "10.48550/arXiv.2303.17651",
        "page_count": 28,
        "abstract": (
            "Like humans, large language models rarely produce optimal code or text on their first attempt. We propose Self-Refine, "
            "an approach where an LLM iteratively produces feedback on its own output and refines it, improving code generation and mathematical reasoning."
        ),
        "cites": ["ai_react", "ai_cot", "se_codex"],
    },
    {
        "id_key": "se_swe_bench",
        "folder_name": "Software Engineering & Programming Languages",
        "title": "SWE-bench: Can Language Models Resolve Real-World GitHub Issues?",
        "authors": [
            "Carlos E. Jimenez",
            "John Yang",
            "Alexander Wettig",
            "Shunyu Yao",
            "Kexin Pei",
            "Ofir Press",
            "Karthik Narasimhan",
        ],
        "publication_year": 2024,
        "venue": "ICLR 2024",
        "doi": "10.48550/arXiv.2310.06770",
        "page_count": 28,
        "abstract": (
            "We introduce SWE-bench, an evaluation framework consisting of 2,294 real-world software engineering problems "
            "collected from 12 popular Python repositories on GitHub. Given a codebase and an issue, an LLM must edit files and pass unit tests."
        ),
        "cites": ["se_codex", "se_codellama"],
    },
    # =========================================================================
    # Folder 3: Computer Vision & Multimodal Perception (20 papers)
    # =========================================================================
    {
        "id_key": "cv_resnet",
        "folder_name": "Computer Vision & Multimodal Perception",
        "title": "Deep Residual Learning for Image Recognition",
        "authors": ["Kaiming He", "Xiangyu Zhang", "Shaoqing Ren", "Jian Sun"],
        "publication_year": 2016,
        "venue": "CVPR 2016",
        "doi": "10.1109/CVPR.2016.90",
        "page_count": 12,
        "abstract": (
            "Deeper neural networks are more difficult to train. We present a residual learning framework to ease the training "
            "of networks that are substantially deeper than those used previously. We explicitly reformulate the layers as "
            "learning residual functions with reference to the layer inputs."
        ),
        "cites": [],
    },
    {
        "id_key": "cv_vit",
        "folder_name": "Computer Vision & Multimodal Perception",
        "title": "An Image is Worth 16x16 Words: Transformers for Image Recognition at Scale",
        "authors": [
            "Alexey Dosovitskiy",
            "Lucas Beyer",
            "Alexander Kolesnikov",
            "Dirk Weissenborn",
            "Xiaohua Zhai",
            "Thomas Unterthiner",
            "Sylvain Gelly",
        ],
        "publication_year": 2021,
        "venue": "ICLR 2021",
        "doi": "10.48550/arXiv.2010.11929",
        "page_count": 22,
        "abstract": (
            "While the Transformer architecture has become the de-facto standard for NLP tasks, its applications to computer vision "
            "remain limited. We show that a pure Transformer applied directly to sequences of image patches performs exceptionally "
            "well on image classification tasks."
        ),
        "cites": ["ai_attention", "cv_resnet"],
    },
    {
        "id_key": "cv_sam",
        "folder_name": "Computer Vision & Multimodal Perception",
        "title": "Segment Anything",
        "authors": [
            "Alexander Kirillov",
            "Eric Mintun",
            "Nikhila Ravi",
            "Hanzi Mao",
            "Chloe Rolland",
            "Laura Gustafson",
            "Wan-Yen Lo",
        ],
        "publication_year": 2023,
        "venue": "ICCV 2023",
        "doi": "10.48550/arXiv.2304.02643",
        "page_count": 32,
        "abstract": (
            "We introduce the Segment Anything (SA) project: a new task, model, and dataset for image segmentation. "
            "Using our promptable Segment Anything Model (SAM), we created SA-1B, containing 11 million licensed images and over 1 billion masks."
        ),
        "cites": ["cv_vit", "cv_mask_rcnn"],
    },
    {
        "id_key": "cv_nerf",
        "folder_name": "Computer Vision & Multimodal Perception",
        "title": "NeRF: Representing Scenes as Neural Radiance Fields for View Synthesis",
        "authors": [
            "Ben Mildenhall",
            "Pratul P. Srinivasan",
            "Matthew Tancik",
            "Jonathan T. Barron",
            "Ravi Ramamoorthi",
            "Ren Ng",
        ],
        "publication_year": 2020,
        "venue": "ECCV 2020",
        "doi": "10.1007/978-3-030-58452-8_24",
        "page_count": 16,
        "abstract": (
            "We present a method that achieves state-of-the-art results for synthesizing novel views of complex scenes by "
            "optimizing an underlying continuous volumetric scene function using a sparse set of input views, parameterizing scenes with MLPs."
        ),
        "cites": ["cv_resnet"],
    },
    {
        "id_key": "cv_stable_diffusion",
        "folder_name": "Computer Vision & Multimodal Perception",
        "title": "High-Resolution Image Synthesis with Latent Diffusion Models",
        "authors": [
            "Robin Rombach",
            "Andreas Blattmann",
            "Dominik Lorenz",
            "Patrick Esser",
            "Björn Ommer",
        ],
        "publication_year": 2022,
        "venue": "CVPR 2022",
        "doi": "10.1109/CVPR.2022.01042",
        "page_count": 23,
        "abstract": (
            "By decomposing the image formation process into a sequential application of denoising autoencoders, diffusion models "
            "achieve state-of-the-art synthesis results. We apply them in the latent space of powerful pretrained autoencoders, "
            "enabling high-fidelity synthesis on limited compute."
        ),
        "cites": ["ai_ddpm", "ai_clip", "ai_attention"],
    },
    {
        "id_key": "cv_mask_rcnn",
        "folder_name": "Computer Vision & Multimodal Perception",
        "title": "Mask R-CNN",
        "authors": ["Kaiming He", "Georgia Gkioxari", "Piotr Dollár", "Ross Girshick"],
        "publication_year": 2017,
        "venue": "ICCV 2017",
        "doi": "10.1109/ICCV.2017.322",
        "page_count": 12,
        "abstract": (
            "We present a conceptually simple, flexible, and general framework for object instance segmentation. "
            "Our approach, Mask R-CNN, efficiently detects objects in an image while simultaneously generating a high-quality "
            "segmentation mask for each instance."
        ),
        "cites": ["cv_resnet", "cv_fpn"],
    },
    {
        "id_key": "cv_yolov10",
        "folder_name": "Computer Vision & Multimodal Perception",
        "title": "YOLOv10: Real-Time End-to-End Object Detection",
        "authors": [
            "Ao Wang",
            "Hui Chen",
            "Lihao Liu",
            "Kai Chen",
            "Zijia Lin",
            "Jungong Han",
            "Guiguang Ding",
        ],
        "publication_year": 2024,
        "venue": "arXiv 2024",
        "doi": "10.48550/arXiv.2405.14458",
        "page_count": 18,
        "abstract": (
            "Over the past years, YOLOs have emerged as the predominant paradigm in real-time object detection due to their balance "
            "between computational cost and performance. We propose YOLOv10, introducing dual label assignment for NMS-free training."
        ),
        "cites": ["cv_yolo", "cv_mask_rcnn"],
    },
    {
        "id_key": "cv_yolo",
        "folder_name": "Computer Vision & Multimodal Perception",
        "title": "You Only Look Once: Unified, Real-Time Object Detection",
        "authors": ["Joseph Redmon", "Santosh Divvala", "Ross Girshick", "Ali Farhadi"],
        "publication_year": 2016,
        "venue": "CVPR 2016",
        "doi": "10.1109/CVPR.2016.91",
        "page_count": 10,
        "abstract": (
            "We present YOLO, a new approach to object detection. Prior work on object detection repurposes classifiers to perform detection. "
            "Instead, we frame object detection as a regression problem to spatially separated bounding boxes and associated class probabilities."
        ),
        "cites": ["cv_resnet"],
    },
    {
        "id_key": "cv_swin",
        "folder_name": "Computer Vision & Multimodal Perception",
        "title": "Swin Transformer: Hierarchical Vision Transformer using Shifted Windows",
        "authors": [
            "Ze Liu",
            "Yutong Lin",
            "Yue Cao",
            "Han Hu",
            "Yixuan Wei",
            "Zheng Zhang",
            "Baining Guo",
        ],
        "publication_year": 2021,
        "venue": "ICCV 2021",
        "doi": "10.1109/ICCV48922.2021.00986",
        "page_count": 14,
        "abstract": (
            "We present a new vision Transformer, called Swin Transformer, that capably serves as a general-purpose backbone for computer vision. "
            "Swin Transformer constructs hierarchical feature maps and has linear computational complexity to image size due to shifted windows."
        ),
        "cites": ["cv_vit", "ai_attention"],
    },
    {
        "id_key": "cv_3dgs",
        "folder_name": "Computer Vision & Multimodal Perception",
        "title": "3D Gaussian Splatting for Real-Time Radiance Field Rendering",
        "authors": [
            "Bernhard Kerbl",
            "Georgios Kopanas",
            "Thomas Leimkühler",
            "George Drettakis",
        ],
        "publication_year": 2023,
        "venue": "ACM SIGGRAPH 2023",
        "doi": "10.1145/3592433",
        "page_count": 14,
        "abstract": (
            "Radiance Field methods have revolutionized novel-view synthesis of scenes. We introduce 3D Gaussian Splatting, "
            "which starts from sparse points and represents scenes with 3D Gaussians that preserve continuous volumetric radiance fields while rendering at 1080p in real time."
        ),
        "cites": ["cv_nerf"],
    },
    {
        "id_key": "cv_flamingo",
        "folder_name": "Computer Vision & Multimodal Perception",
        "title": "Flamingo: a Visual Language Model for Few-Shot Learning",
        "authors": [
            "Jean-Baptiste Alayrac",
            "Jeff Donahue",
            "Pauline Luc",
            "Antoine Miech",
            "Iain Barr",
            "Arthur Mensch",
            "Malcolm Reynolds",
        ],
        "publication_year": 2022,
        "venue": "NeurIPS 2022",
        "doi": "10.48550/arXiv.2204.14198",
        "page_count": 42,
        "abstract": (
            "Building vision models that can be rapidly adapted to new tasks with only a handful of examples has been a longstanding goal. "
            "We introduce Flamingo, a Visual Language Model that bridges pretrained vision-only and language-only models via gated cross-attention layers."
        ),
        "cites": ["ai_clip", "cv_resnet", "ai_gpt3"],
    },
    {
        "id_key": "cv_blip2",
        "folder_name": "Computer Vision & Multimodal Perception",
        "title": "BLIP-2: Bootstrapping Language-Image Pre-training with Frozen Image Encoders and Large Language Models",
        "authors": ["Junnan Li", "Dongxu Li", "Silvio Savarese", "Steven Hoi"],
        "publication_year": 2023,
        "venue": "ICML 2023",
        "doi": "10.48550/arXiv.2301.12597",
        "page_count": 17,
        "abstract": (
            "The cost of vision-and-language pre-training has become increasingly prohibitive. We propose BLIP-2, a generic and efficient "
            "pre-training strategy that bootstraps vision-language pre-training from off-the-shelf frozen image encoders and frozen LLMs via a Q-Former."
        ),
        "cites": ["ai_clip", "cv_vit", "ai_llama"],
    },
    {
        "id_key": "cv_llava",
        "folder_name": "Computer Vision & Multimodal Perception",
        "title": "Visual Instruction Tuning",
        "authors": ["Haotian Liu", "Chunyuan Li", "Qingyang Wu", "Yong Jae Lee"],
        "publication_year": 2023,
        "venue": "NeurIPS 2023",
        "doi": "10.48550/arXiv.2304.08485",
        "page_count": 24,
        "abstract": (
            "Instruction tuning large language models using machine-generated data has achieved significant success. In this paper, "
            "we present the first attempt to use language-only GPT-4 to generate multimodal language-image instruction-following data, introducing LLaVA."
        ),
        "cites": ["ai_clip", "ai_llama", "cv_vit"],
    },
    {
        "id_key": "cv_dino",
        "folder_name": "Computer Vision & Multimodal Perception",
        "title": "Emerging Properties in Self-Supervised Vision Transformers",
        "authors": [
            "Mathilde Caron",
            "Hugo Touvron",
            "Ishan Misra",
            "Hervé Jégou",
            "Julien Mairal",
            "Armand Joulin",
        ],
        "publication_year": 2021,
        "venue": "ICCV 2021",
        "doi": "10.1109/ICCV48922.2021.00951",
        "page_count": 11,
        "abstract": (
            "We question if self-supervised learning provides new properties to Vision Transformers (ViT). We show that self-supervised "
            "ViT features explicitly contain scene layout and semantic segmentation masks of objects without any supervision or fine-tuning."
        ),
        "cites": ["cv_vit", "ai_attention"],
    },
    {
        "id_key": "cv_mae",
        "folder_name": "Computer Vision & Multimodal Perception",
        "title": "Masked Autoencoders Are Scalable Vision Learners",
        "authors": [
            "Kaiming He",
            "Xinlei Chen",
            "Saining Xie",
            "Yanghao Li",
            "Piotr Dollár",
            "Ross Girshick",
        ],
        "publication_year": 2022,
        "venue": "CVPR 2022",
        "doi": "10.1109/CVPR.2022.01553",
        "page_count": 16,
        "abstract": (
            "This paper shows that masked autoencoders (MAE) are scalable self-supervised learners for computer vision. "
            "During pre-training, an asymmetric autoencoder masks a high proportion of patches (75%) and learns to reconstruct the missing pixels."
        ),
        "cites": ["cv_vit", "ai_bert"],
    },
    {
        "id_key": "cv_fpn",
        "folder_name": "Computer Vision & Multimodal Perception",
        "title": "Feature Pyramid Networks for Object Detection",
        "authors": [
            "Tsung-Yi Lin",
            "Piotr Dollár",
            "Ross Girshick",
            "Kaiming He",
            "Bharath Hariharan",
            "Serge Belongie",
        ],
        "publication_year": 2017,
        "venue": "CVPR 2017",
        "doi": "10.1109/CVPR.2017.106",
        "page_count": 10,
        "abstract": (
            "Feature pyramids are a basic component in recognition systems for detecting objects at different scales. "
            "We develop a top-down architecture with lateral connections for building high-level semantic feature maps at all scales (FPN)."
        ),
        "cites": ["cv_resnet"],
    },
    {
        "id_key": "cv_detr",
        "folder_name": "Computer Vision & Multimodal Perception",
        "title": "End-to-End Object Detection with Transformers",
        "authors": [
            "Nicolas Carion",
            "Francisco Massa",
            "Gabriel Synnaeve",
            "Nicolas Usunier",
            "Alexander Kirillov",
            "Sergey Zagoruyko",
        ],
        "publication_year": 2020,
        "venue": "ECCV 2020",
        "doi": "10.1007/978-3-030-58452-8_13",
        "page_count": 17,
        "abstract": (
            "We present a new method that views object detection as a direct set prediction problem. Our approach streamlines "
            "the detection pipeline, effectively removing the need for many hand-designed components like non-maximum suppression (DETR)."
        ),
        "cites": ["ai_attention", "cv_resnet"],
    },
    {
        "id_key": "cv_pointnet",
        "folder_name": "Computer Vision & Multimodal Perception",
        "title": "PointNet: Deep Learning on Point Sets for 3D Classification and Segmentation",
        "authors": ["Charles R. Qi", "Hao Su", "Kaichun Mo", "Leonidas J. Guibas"],
        "publication_year": 2017,
        "venue": "CVPR 2017",
        "doi": "10.1109/CVPR.2017.77",
        "page_count": 10,
        "abstract": (
            "Point cloud is an important type of geometric data structure. We design a novel neural network architecture PointNet "
            "that directly consumes point clouds without voxelization or projection, respecting permutation invariance of points in input."
        ),
        "cites": [],
    },
    {
        "id_key": "cv_controlnet",
        "folder_name": "Computer Vision & Multimodal Perception",
        "title": "Adding Conditional Control to Text-to-Image Diffusion Models",
        "authors": ["Lvmin Zhang", "Anyi Rao", "Maneesh Agrawala"],
        "publication_year": 2023,
        "venue": "ICCV 2023",
        "doi": "10.1109/ICCV51070.2023.00355",
        "page_count": 14,
        "abstract": (
            "We present ControlNet, an end-to-end neural network architecture that adds conditional controls to large, pretrained "
            "text-to-image diffusion models. ControlNet locks the production diffusion model and duplicates its encoding layers with zero convolutions."
        ),
        "cites": ["cv_stable_diffusion", "ai_clip"],
    },
    {
        "id_key": "cv_video_diffusion",
        "folder_name": "Computer Vision & Multimodal Perception",
        "title": "Video Diffusion Models",
        "authors": [
            "Jonathan Ho",
            "Tim Salimans",
            "Alexey A. Gritsenko",
            "William Chan",
            "Mohammad Norouzi",
            "David J. Fleet",
        ],
        "publication_year": 2022,
        "venue": "NeurIPS 2022",
        "doi": "10.48550/arXiv.2204.03458",
        "page_count": 19,
        "abstract": (
            "Generating temporally consistent, high-fidelity video is a major challenge in generative modeling. We propose a "
            "video diffusion model using a 3D U-Net architecture with factorized space-time attention, showing strong video generation performance."
        ),
        "cites": ["ai_ddpm", "cv_stable_diffusion"],
    },
    # =========================================================================
    # Folder 4: Distributed Systems & Cloud Computing (20 papers)
    # =========================================================================
    {
        "id_key": "dist_raft",
        "folder_name": "Distributed Systems & Cloud Computing",
        "title": "In Search of an Understandable Consensus Algorithm",
        "authors": ["Diego Ongaro", "John Ousterhout"],
        "publication_year": 2014,
        "venue": "USENIX ATC 2014",
        "doi": "10.5555/2643634.2643666",
        "page_count": 18,
        "abstract": (
            "Raft is a consensus algorithm for managing a replicated log. It produces a result equivalent to Paxos and is as efficient, "
            "but its structure is different: Raft decomposes consensus into leader election, log replication, and safety, making it easier to understand."
        ),
        "cites": ["dist_paxos"],
    },
    {
        "id_key": "dist_paxos",
        "folder_name": "Distributed Systems & Cloud Computing",
        "title": "Paxos Made Simple",
        "authors": ["Leslie Lamport"],
        "publication_year": 2001,
        "venue": "ACM SIGACT News 2001",
        "doi": "10.1145/568425.568433",
        "page_count": 14,
        "abstract": (
            "The Paxos algorithm for implementing a fault-tolerant distributed system has been regarded as difficult to understand. "
            "This paper shows that Paxos is essentially simple and self-evident when derived logically from the requirements of consensus."
        ),
        "cites": [],
    },
    {
        "id_key": "dist_spanner",
        "folder_name": "Distributed Systems & Cloud Computing",
        "title": "Spanner: Google's Globally-Distributed Database",
        "authors": [
            "James C. Corbett",
            "Jeffrey Dean",
            "Michael Epstein",
            "Andrew Fikes",
            "Christopher Frost",
            "Sanjay Ghemawat",
        ],
        "publication_year": 2012,
        "venue": "OSDI 2012",
        "doi": "10.1145/2518037.2491245",
        "page_count": 14,
        "abstract": (
            "Spanner is Google's scalable, multi-version, globally-distributed, and synchronously-replicated database. "
            "It is the first system to distribute data globally and support externally-consistent distributed transactions using TrueTime GPS/atomic clock hardware."
        ),
        "cites": ["dist_paxos", "dist_bigtable"],
    },
    {
        "id_key": "dist_mapreduce",
        "folder_name": "Distributed Systems & Cloud Computing",
        "title": "MapReduce: Simplified Data Processing on Large Clusters",
        "authors": ["Jeffrey Dean", "Sanjay Ghemawat"],
        "publication_year": 2004,
        "venue": "OSDI 2004",
        "doi": "10.1145/1327452.1327492",
        "page_count": 13,
        "abstract": (
            "MapReduce is a programming model and an associated implementation for processing and generating large datasets. "
            "Users specify a map function that processes a key/value pair to generate intermediate pairs, and a reduce function that merges intermediate values."
        ),
        "cites": ["dist_gfs"],
    },
    {
        "id_key": "dist_gfs",
        "folder_name": "Distributed Systems & Cloud Computing",
        "title": "The Google File System",
        "authors": ["Sanjay Ghemawat", "Howard Gobioff", "Shun-Tak Leung"],
        "publication_year": 2003,
        "venue": "SOSP 2003",
        "doi": "10.1145/945445.945450",
        "page_count": 15,
        "abstract": (
            "We present the Google File System (GFS), a scalable distributed file system for large distributed data-intensive applications. "
            "It provides fault tolerance while running on inexpensive commodity hardware, delivering high aggregate performance to clients."
        ),
        "cites": [],
    },
    {
        "id_key": "dist_borg",
        "folder_name": "Distributed Systems & Cloud Computing",
        "title": "Large-scale Cluster Management at Google with Borg",
        "authors": [
            "Abhishek Verma",
            "Luis Pedrosa",
            "Madhukar Korupolu",
            "David Oppenheimer",
            "Eric Tune",
            "John Wilkes",
        ],
        "publication_year": 2015,
        "venue": "EuroSys 2015",
        "doi": "10.1145/2741948.2741964",
        "page_count": 18,
        "abstract": (
            "Google's Borg system is a cluster manager that runs hundreds of thousands of jobs, from many thousands of applications, "
            "across clusters each with up to tens of thousands of machines. Borg achieves high utilization through admission control and overcommitment."
        ),
        "cites": ["dist_gfs", "dist_mapreduce"],
    },
    {
        "id_key": "dist_k8s",
        "folder_name": "Distributed Systems & Cloud Computing",
        "title": "Borg, Omega, and Kubernetes",
        "authors": [
            "Brendan Burns",
            "Brian Grant",
            "David Oppenheimer",
            "Eric Brewer",
            "John Wilkes",
        ],
        "publication_year": 2016,
        "venue": "ACM Queue 2016",
        "doi": "10.1145/2898442.2898444",
        "page_count": 16,
        "abstract": (
            "Lessons learned from building three container management systems over a decade at Google, leading from Borg to Omega, "
            "and culminating in the open-source Kubernetes container orchestration engine for cloud-native infrastructure."
        ),
        "cites": ["dist_borg"],
    },
    {
        "id_key": "dist_ray",
        "folder_name": "Distributed Systems & Cloud Computing",
        "title": "Ray: A Distributed Framework for Emerging AI Applications",
        "authors": [
            "Philipp Moritz",
            "Robert Nishihara",
            "Stephanie Wang",
            "Alexey Tumanov",
            "Richard Liaw",
            "Eric Liang",
            "Ion Stoica",
        ],
        "publication_year": 2018,
        "venue": "OSDI 2018",
        "doi": "10.5555/3291168.3291211",
        "page_count": 16,
        "abstract": (
            "The next generation of AI applications requires dynamic execution, heterogeneous task graphs, and millisecond latency. "
            "We introduce Ray, a distributed execution framework that implements a unified actor and task-parallel programming abstraction."
        ),
        "cites": ["dist_spark", "dist_mapreduce"],
    },
    {
        "id_key": "dist_vllm",
        "folder_name": "Distributed Systems & Cloud Computing",
        "title": "Efficient Memory Management for Large Language Model Serving with PagedAttention",
        "authors": [
            "Woosuk Kwon",
            "Zhuohan Li",
            "Siyuan Zhuang",
            "Ying Sheng",
            "Lianmin Zheng",
            "Cody Hao Yu",
            "Ion Stoica",
        ],
        "publication_year": 2023,
        "venue": "SOSP 2023",
        "doi": "10.1145/3600006.3613165",
        "page_count": 18,
        "abstract": (
            "High-throughput serving of LLMs requires batching many requests simultaneously. However, existing systems suffer from memory "
            "fragmentation in KV cache. We present PagedAttention, inspired by virtual memory paging, eliminating memory waste and boosting throughput up to 4x."
        ),
        "cites": ["ai_attention", "ai_flashattn", "dist_ray"],
    },
    {
        "id_key": "dist_megatron",
        "folder_name": "Distributed Systems & Cloud Computing",
        "title": "Megatron-LM: Training Multi-Billion Parameter Language Models Using Model Parallelism",
        "authors": [
            "Mohammad Shoeybi",
            "Mostofa Patwary",
            "Raul Puri",
            "Patrick LeGresley",
            "Jared Casper",
            "Bryan Catanzaro",
        ],
        "publication_year": 2019,
        "venue": "arXiv 2019",
        "doi": "10.48550/arXiv.1909.08053",
        "page_count": 16,
        "abstract": (
            "Large language models have shown superior performance across tasks, but training them requires more memory than a single GPU holds. "
            "We present an intra-layer tensor model-parallel approach enabling efficient multi-GPU training of Transformer models."
        ),
        "cites": ["ai_attention", "dist_tensorflow"],
    },
    {
        "id_key": "dist_zero",
        "folder_name": "Distributed Systems & Cloud Computing",
        "title": "ZeRO: Memory Optimizations Toward Training Trillion Parameter Models",
        "authors": [
            "Samyam Rajbhandari",
            "Jeff Rasley",
            "Olatunji Ruwase",
            "Yuxiong He",
        ],
        "publication_year": 2020,
        "venue": "IEEE SC 2020",
        "doi": "10.1109/SC41405.2020.00024",
        "page_count": 16,
        "abstract": (
            "We introduce ZeRO (Zero Redundancy Optimizer) to overcome memory limitations of model parallelism. "
            "ZeRO partitions optimizer states, gradients, and model parameters across data-parallel processes without increasing communication."
        ),
        "cites": ["dist_megatron", "dist_tensorflow"],
    },
    {
        "id_key": "dist_dynamo",
        "folder_name": "Distributed Systems & Cloud Computing",
        "title": "Dynamo: Amazon's Highly Available Key-value Store",
        "authors": [
            "Giuseppe DeCandia",
            "Deniz Hastorun",
            "Madan Jampani",
            "Avinash Lakshman",
            "Swami Sivasubramanian",
            "Werner Vogels",
        ],
        "publication_year": 2007,
        "venue": "SOSP 2007",
        "doi": "10.1145/1294261.1294281",
        "page_count": 16,
        "abstract": (
            "Reliability at massive scale is one of the biggest challenges at Amazon. We present Dynamo, a highly available key-value "
            "storage system that sacrifices consistency under certain failure scenarios for availability, using consistent hashing and vector clocks."
        ),
        "cites": ["dist_paxos", "dist_bigtable"],
    },
    {
        "id_key": "dist_kafka",
        "folder_name": "Distributed Systems & Cloud Computing",
        "title": "Kafka: a Distributed Messaging System for Log Processing",
        "authors": ["Jay Kreps", "Neha Narkhede", "Jun Rao"],
        "publication_year": 2011,
        "venue": "NetDB 2011",
        "doi": "10.5555/kafka.2011",
        "page_count": 7,
        "abstract": (
            "We introduce Kafka, a distributed messaging system developed at LinkedIn for collecting and delivering high volumes of log data "
            "with low latency. Kafka combines the benefits of traditional messaging systems with distributed log replication."
        ),
        "cites": ["dist_zookeeper", "dist_gfs"],
    },
    {
        "id_key": "dist_spark",
        "folder_name": "Distributed Systems & Cloud Computing",
        "title": "Resilient Distributed Datasets: A Fault-Tolerant Abstraction for In-Memory Cluster Computing",
        "authors": [
            "Matei Zaharia",
            "Mosharaf Chowdhury",
            "Tathagata Das",
            "Ankur Dave",
            "Michael J. Franklin",
            "Scott Shenker",
            "Ion Stoica",
        ],
        "publication_year": 2012,
        "venue": "NSDI 2012",
        "doi": "10.5555/2228298.2228301",
        "page_count": 14,
        "abstract": (
            "We present Resilient Distributed Datasets (RDDs), a distributed memory abstraction that lets programmers perform "
            "in-memory computations on large clusters in a fault-tolerant manner, outperforming Hadoop by up to 20x for iterative algorithms."
        ),
        "cites": ["dist_mapreduce", "dist_gfs"],
    },
    {
        "id_key": "dist_bigtable",
        "folder_name": "Distributed Systems & Cloud Computing",
        "title": "Bigtable: A Distributed Storage System for Structured Data",
        "authors": [
            "Fay Chang",
            "Jeffrey Dean",
            "Sanjay Ghemawat",
            "Wilson C. Hsieh",
            "Deborah A. Wallach",
            "Mike Burrows",
        ],
        "publication_year": 2006,
        "venue": "OSDI 2006",
        "doi": "10.1145/1365815.1365816",
        "page_count": 14,
        "abstract": (
            "Bigtable is a distributed storage system for managing structured data designed to scale to petabytes of data across thousands "
            "of commodity servers. Bigtable treats data as an uninterpreted byte array indexed by row, column key, and timestamp."
        ),
        "cites": ["dist_gfs"],
    },
    {
        "id_key": "dist_zookeeper",
        "folder_name": "Distributed Systems & Cloud Computing",
        "title": "ZooKeeper: Wait-free Coordination for Internet-scale Systems",
        "authors": [
            "Patrick Hunt",
            "Mahadev Konar",
            "Flavio P. Junqueira",
            "Benjamin Reed",
        ],
        "publication_year": 2010,
        "venue": "USENIX ATC 2010",
        "doi": "10.5555/1855840.1855851",
        "page_count": 14,
        "abstract": (
            "We describe ZooKeeper, a service for coordinating processes of distributed applications. ZooKeeper provides a simple set "
            "of primitives to implement consensus, group management, leader election, and presence protocols using wait-free shared state."
        ),
        "cites": ["dist_paxos"],
    },
    {
        "id_key": "dist_serverless",
        "folder_name": "Distributed Systems & Cloud Computing",
        "title": "Serverless Computing: One Step Forward, Two Steps Back",
        "authors": [
            "Joseph M. Hellerstein",
            "Jose Faleiro",
            "Joseph E. Gonzalez",
            "Johann Schleier-Smith",
            "Vikram Sreekanti",
            "Chenggang Wu",
        ],
        "publication_year": 2019,
        "venue": "CIDR 2019",
        "doi": "10.48550/arXiv.1812.03651",
        "page_count": 10,
        "abstract": (
            "Serverless computing provides auto-scaling and pay-as-you-go execution. However, current Function-as-a-Service (FaaS) offerings "
            "suffer from short lifetimes, poor network addressability, and limited local storage, making distributed computing challenging."
        ),
        "cites": ["dist_k8s", "dist_ray"],
    },
    {
        "id_key": "dist_cassandra",
        "folder_name": "Distributed Systems & Cloud Computing",
        "title": "Ownership at Scale: The Architecture of Cassandra",
        "authors": ["Avinash Lakshman", "Prashant Malik"],
        "publication_year": 2010,
        "venue": "ACM SIGOPS 2010",
        "doi": "10.1145/1773912.1773922",
        "page_count": 6,
        "abstract": (
            "Cassandra is a distributed storage system for managing structured data spread across many commodity servers while providing "
            "highly available service with no single point of failure. It combines Dynamo's distributed hash ring with Bigtable's column family data model."
        ),
        "cites": ["dist_dynamo", "dist_bigtable"],
    },
    {
        "id_key": "dist_alpa",
        "folder_name": "Distributed Systems & Cloud Computing",
        "title": "Alpa: Automating Inter- and Intra-Operator Parallelism for Distributed Deep Learning",
        "authors": [
            "Lianmin Zheng",
            "Hao Zhang",
            "Jiarashi Zhang",
            "Chien-Yu Lin",
            "Zhuohan Li",
            "Ion Stoica",
            "Joseph E. Gonzalez",
        ],
        "publication_year": 2022,
        "venue": "OSDI 2022",
        "doi": "10.5555/3571884.3571906",
        "page_count": 17,
        "abstract": (
            "Existing distributed deep learning systems require manual parallelization plans. We present Alpa, a compiler system that "
            "automates model-parallel execution by decomposing parallelization into intra-operator parallelism via ILP and inter-operator parallelism via DP."
        ),
        "cites": ["dist_megatron", "dist_zero"],
    },
    {
        "id_key": "dist_tensorflow",
        "folder_name": "Distributed Systems & Cloud Computing",
        "title": "TensorFlow: A System for Large-Scale Machine Learning",
        "authors": [
            "Martín Abadi",
            "Paul Barham",
            "Jianmin Chen",
            "Zhifeng Chen",
            "Andy Davis",
            "Jeffrey Dean",
            "Sanjay Ghemawat",
        ],
        "publication_year": 2016,
        "venue": "OSDI 2016",
        "doi": "10.5555/3026877.3026899",
        "page_count": 17,
        "abstract": (
            "TensorFlow is a machine learning system that operates at large scale and in heterogeneous environments. It represents computations "
            "as stateful dataflow graphs mapped across a cluster of machines and GPUs, handling coordination and communication automatically."
        ),
        "cites": ["dist_mapreduce"],
    },
    # =========================================================================
    # Folder 5: Information Retrieval & Graph Intelligence (20 papers)
    # =========================================================================
    {
        "id_key": "ir_dpr",
        "folder_name": "Information Retrieval & Graph Intelligence",
        "title": "Dense Passage Retrieval for Open-Domain Question Answering",
        "authors": [
            "Vladimir Karpukhin",
            "Barlas Oğuz",
            "Sewon Min",
            "Patrick Lewis",
            "Ledell Wu",
            "Danqi Chen",
            "Wen-tau Yih",
        ],
        "publication_year": 2020,
        "venue": "EMNLP 2020",
        "doi": "10.48550/arXiv.2004.04906",
        "page_count": 14,
        "abstract": (
            "Open-domain question answering relies on efficient passage retrieval to find relevant context. We show that retrieval "
            "can be practically implemented using dense representations, where embeddings are learned by a dual-encoder BERT architecture."
        ),
        "cites": ["ai_bert", "ir_bm25"],
    },
    {
        "id_key": "ir_colbert",
        "folder_name": "Information Retrieval & Graph Intelligence",
        "title": "ColBERT: Efficient and Effective Passage Search via Contextualized Late Interaction over BERT",
        "authors": ["Omar Khattab", "Matei Zaharia"],
        "publication_year": 2020,
        "venue": "SIGIR 2020",
        "doi": "10.1145/3397271.3401075",
        "page_count": 10,
        "abstract": (
            "We introduce ColBERT, a novel ranking model that adapts BERT for efficient retrieval. ColBERT introduces a late interaction "
            "architecture that independently encodes query and document using BERT and then employs a cheap yet expressive token interaction step."
        ),
        "cites": ["ai_bert", "ir_dpr"],
    },
    {
        "id_key": "ir_colbertv2",
        "folder_name": "Information Retrieval & Graph Intelligence",
        "title": "ColBERTv2: Effective and Efficient Retrieval via Lightweight Late Interaction",
        "authors": [
            "Keshav Santhanam",
            "Omar Khattab",
            "Christopher Ré",
            "Matei Zaharia",
        ],
        "publication_year": 2022,
        "venue": "NAACL 2022",
        "doi": "10.48550/arXiv.2112.01488",
        "page_count": 12,
        "abstract": (
            "We present ColBERTv2, a retriever that couples late interaction with residual vector quantization (PLAID), reducing the "
            "space footprint of late interaction by 6-10x while simultaneously improving retrieval quality across diverse retrieval tasks."
        ),
        "cites": ["ir_colbert", "ir_dpr"],
    },
    {
        "id_key": "ir_gcn",
        "folder_name": "Information Retrieval & Graph Intelligence",
        "title": "Semi-Supervised Classification with Graph Convolutional Networks",
        "authors": ["Thomas N. Kipf", "Max Welling"],
        "publication_year": 2017,
        "venue": "ICLR 2017",
        "doi": "10.48550/arXiv.1609.02907",
        "page_count": 14,
        "abstract": (
            "We present a scalable approach for semi-supervised learning on graph-structured data based on an efficient localized "
            "approximation of spectral graph convolutions. Our Graph Convolutional Network (GCN) model scales linearly in the number of graph edges."
        ),
        "cites": [],
    },
    {
        "id_key": "ir_gat",
        "folder_name": "Information Retrieval & Graph Intelligence",
        "title": "Graph Attention Networks",
        "authors": [
            "Petar Veličković",
            "Guillem Cucurull",
            "Arantxa Casanova",
            "Adriana Romero",
            "Pietro Liò",
            "Yoshua Bengio",
        ],
        "publication_year": 2018,
        "venue": "ICLR 2018",
        "doi": "10.48550/arXiv.1710.10903",
        "page_count": 12,
        "abstract": (
            "We present Graph Attention Networks (GATs), novel neural network architectures that operate on graph-structured data, "
            "leveraging masked self-attentional layers to address shortcomings of prior convolutions by assigning variable importance to neighbors."
        ),
        "cites": ["ir_gcn", "ai_attention"],
    },
    {
        "id_key": "ir_graphsage",
        "folder_name": "Information Retrieval & Graph Intelligence",
        "title": "Inductive Representation Learning on Large Graphs",
        "authors": ["William L. Hamilton", "Rex Ying", "Jure Leskovec"],
        "publication_year": 2017,
        "venue": "NeurIPS 2017",
        "doi": "10.48550/arXiv.1706.02216",
        "page_count": 11,
        "abstract": (
            "Low-dimensional node embeddings have proven extremely useful in machine learning tasks. We present GraphSAGE, an inductive "
            "framework that leverages node feature information to generate embeddings for previously unseen data by sampling and aggregating local neighborhoods."
        ),
        "cites": ["ir_gcn"],
    },
    {
        "id_key": "ir_gin",
        "folder_name": "Information Retrieval & Graph Intelligence",
        "title": "How Powerful are Graph Neural Networks?",
        "authors": [
            "Keyulu Xu",
            "Weihua Hu",
            "Jure Leskovec",
            "Stefanie Jegelka",
        ],
        "publication_year": 2019,
        "venue": "ICLR 2019",
        "doi": "10.48550/arXiv.1810.00826",
        "page_count": 17,
        "abstract": (
            "Graph Neural Networks (GNNs) have emerged as powerful tools for graph representation learning. We present a theoretical "
            "framework for analyzing GNN expressive power, proving popular GNNs are at most as powerful as the 1-Weisfeiler-Lehman graph isomorphism test."
        ),
        "cites": ["ir_gcn", "ir_graphsage"],
    },
    {
        "id_key": "ir_graphrag",
        "folder_name": "Information Retrieval & Graph Intelligence",
        "title": "From Local to Global: A Graph RAG Approach to Query-Focused Summarization",
        "authors": [
            "Darren Edge",
            "Ha Trinh",
            "Newman Cheng",
            "Joshua Bradley",
            "Alex Chao",
            "Jonathan Larson",
        ],
        "publication_year": 2024,
        "venue": "arXiv 2024",
        "doi": "10.48550/arXiv.2404.16130",
        "page_count": 24,
        "abstract": (
            "Retrieval-Augmented Generation (RAG) fails on global queries that require holistic dataset understanding. We propose "
            "GraphRAG: an LLM-derived knowledge graph coupled with hierarchical Louvain community clustering to generate pre-computed summaries for comprehensive queries."
        ),
        "cites": ["ir_rag", "ir_gcn", "ai_gpt3"],
    },
    {
        "id_key": "ir_rag",
        "folder_name": "Information Retrieval & Graph Intelligence",
        "title": "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks",
        "authors": [
            "Patrick Lewis",
            "Ethan Perez",
            "Aleksandra Piktus",
            "Fabio Petroni",
            "Vladimir Karpukhin",
            "Douwe Kiela",
        ],
        "publication_year": 2020,
        "venue": "NeurIPS 2020",
        "doi": "10.48550/arXiv.2005.11401",
        "page_count": 19,
        "abstract": (
            "Large pre-trained language models store factual knowledge in their parameters. We explore general-purpose fine-tuning recipes "
            "for Retrieval-Augmented Generation (RAG), combining pre-trained parametric memory (BART) with non-parametric memory (dense vector index via DPR)."
        ),
        "cites": ["ai_bert", "ir_dpr", "ai_attention"],
    },
    {
        "id_key": "ir_hyde",
        "folder_name": "Information Retrieval & Graph Intelligence",
        "title": "Precise Zero-Shot Dense Retrieval without Relevance Labels",
        "authors": ["Luyu Gao", "Xueguang Ma", "Jimmy Lin", "Jamie Callan"],
        "publication_year": 2023,
        "venue": "ACL 2023",
        "doi": "10.48550/arXiv.2212.10496",
        "page_count": 13,
        "abstract": (
            "Dense retrieval requires extensive relevance labels. We present Hypothetical Document Embeddings (HyDE), which uses an "
            "instruction-following language model to generate a hypothetical document for a query, then embeds it to retrieve real candidate documents."
        ),
        "cites": ["ir_dpr", "ai_gpt3"],
    },
    {
        "id_key": "ir_beir",
        "folder_name": "Information Retrieval & Graph Intelligence",
        "title": "BEIR: A Heterogeneous Benchmark for Zero-shot Evaluation of Information Retrieval Models",
        "authors": [
            "Nandan Thakur",
            "Nils Reimers",
            "Andreas Rücklé",
            "Abhishek Srivastava",
            "Iryna Gurevych",
        ],
        "publication_year": 2021,
        "venue": "NeurIPS 2021",
        "doi": "10.48550/arXiv.2104.08663",
        "page_count": 31,
        "abstract": (
            "Evaluating retrieval models on in-domain benchmarks does not reflect real-world generalization. We introduce BEIR, a "
            "heterogeneous benchmark containing 18 diverse datasets across 9 retrieval tasks, evaluating lexical, dense, and late-interaction models."
        ),
        "cites": ["ir_bm25", "ir_dpr", "ir_colbert"],
    },
    {
        "id_key": "ir_bm25",
        "folder_name": "Information Retrieval & Graph Intelligence",
        "title": "The Probabilistic Relevance Framework: BM25 and Beyond",
        "authors": ["Stephen Robertson", "Hugo Zaragoza"],
        "publication_year": 2009,
        "venue": "FnTIR 2009",
        "doi": "10.1561/1500000019",
        "page_count": 85,
        "abstract": (
            "This monograph provides a systematic treatment of the probabilistic relevance framework for information retrieval, "
            "detailing the theoretical derivation and practical formulation of the Okapi BM25 ranking algorithm and its term frequency extensions."
        ),
        "cites": [],
    },
    {
        "id_key": "ir_bge",
        "folder_name": "Information Retrieval & Graph Intelligence",
        "title": "C-Pack: Packaged Resources to Advance General Chinese Embedding",
        "authors": [
            "Shitao Xiao",
            "Zheng Liu",
            "Peitian Zhang",
            "Niklas Muennighoff",
        ],
        "publication_year": 2023,
        "venue": "arXiv 2023",
        "doi": "10.48550/arXiv.2309.07597",
        "page_count": 14,
        "abstract": (
            "We introduce the BGE (BAAI General Embedding) family of state-of-the-art text embedding models. We detail multi-stage "
            "contrastive pre-training, instruction fine-tuning, and hard-negative mining, achieving top positions on MTEB benchmarks."
        ),
        "cites": ["ir_dpr", "ir_text_embeddings"],
    },
    {
        "id_key": "ir_text_embeddings",
        "folder_name": "Information Retrieval & Graph Intelligence",
        "title": "Text and Code Embeddings by Contrastive Pre-Training",
        "authors": [
            "Arvind Neelakantan",
            "Tao Xu",
            "Raul Puri",
            "Alec Radford",
            "Jesse Michael Han",
            "Jerry Tworek",
        ],
        "publication_year": 2022,
        "venue": "arXiv 2022",
        "doi": "10.48550/arXiv.2201.10005",
        "page_count": 22,
        "abstract": (
            "We present a family of text and code embedding models trained via contrastive learning on large-scale paired datasets. "
            "Our models achieve new state-of-the-art results in linear probe classification, text search, code search, and semantic similarity."
        ),
        "cites": ["ai_gpt3", "ai_bert"],
    },
    {
        "id_key": "ir_transe",
        "folder_name": "Information Retrieval & Graph Intelligence",
        "title": "Translating Embeddings for Modeling Multi-relational Data",
        "authors": [
            "Antoine Bordes",
            "Nicolas Usunier",
            "Alberto Garcia-Duran",
            "Jason Weston",
            "Oksana Yakhnenko",
        ],
        "publication_year": 2013,
        "venue": "NeurIPS 2013",
        "doi": "10.5555/2999792.2999923",
        "page_count": 9,
        "abstract": (
            "We consider the problem of embedding entities and relationships of multi-relational knowledge bases into low-dimensional vector spaces. "
            "Our model, TransE, represents relationships as translations in the embedding space: if (h, l, t) holds, then h + l ≈ t."
        ),
        "cites": [],
    },
    {
        "id_key": "ir_complex",
        "folder_name": "Information Retrieval & Graph Intelligence",
        "title": "Complex Embeddings for Simple Link Prediction",
        "authors": [
            "Théo Trouillon",
            "Johannes Welbl",
            "Sebastian Riedel",
            "Éric Gaussier",
            "Guillaume Bouchard",
        ],
        "publication_year": 2016,
        "venue": "ICML 2016",
        "doi": "10.5555/3045390.3045609",
        "page_count": 10,
        "abstract": (
            "In knowledge graphs, relations may be symmetric or antisymmetric. We propose ComplEx, which embeds entities and relations into "
            "the complex domain using Hermitian dot products, enabling simple and scalable modeling of both symmetric and asymmetric relationships."
        ),
        "cites": ["ir_transe"],
    },
    {
        "id_key": "ir_rotate",
        "folder_name": "Information Retrieval & Graph Intelligence",
        "title": "RotatE: Knowledge Graph Embedding by Relational Rotation in Complex Space",
        "authors": ["Zhiqing Sun", "Zhi-Hong Deng", "Jian-Yun Nie", "Jian Tang"],
        "publication_year": 2019,
        "venue": "ICLR 2019",
        "doi": "10.48550/arXiv.1902.10197",
        "page_count": 19,
        "abstract": (
            "We present RotatE, a knowledge graph embedding approach which models relations as rotations from the head entity to the tail entity "
            "in complex vector space: t = h ◦ r. RotatE can model all key relational patterns: symmetry, antisymmetry, inversion, and composition."
        ),
        "cites": ["ir_transe", "ir_complex"],
    },
    {
        "id_key": "ir_self_rag",
        "folder_name": "Information Retrieval & Graph Intelligence",
        "title": "Self-RAG: Learning to Retrieve, Generate, and Critique through Self-Reflection",
        "authors": [
            "Akari Asai",
            "Zeqiu Wu",
            "Yizhong Wang",
            "Avirup Sil",
            "Hannaneh Hajishirzi",
        ],
        "publication_year": 2024,
        "venue": "ICLR 2024",
        "doi": "10.48550/arXiv.2310.11511",
        "page_count": 24,
        "abstract": (
            "Standard RAG often retrieves irrelevant passages or produces ungrounded generations. We introduce Self-RAG, a framework that "
            "trains a single language model to dynamically retrieve passages on-demand, generate text, and evaluate its output using special reflection tokens."
        ),
        "cites": ["ir_rag", "ir_dpr", "ir_crag"],
    },
    {
        "id_key": "ir_flare",
        "folder_name": "Information Retrieval & Graph Intelligence",
        "title": "Active Retrieval Augmented Generation",
        "authors": [
            "Zhengbao Jiang",
            "Frank F. Xu",
            "Luyu Gao",
            "Zhiqing Sun",
            "Qian Liu",
            "Graham Neubig",
        ],
        "publication_year": 2023,
        "venue": "EMNLP 2023",
        "doi": "10.48550/arXiv.2305.06983",
        "page_count": 14,
        "abstract": (
            "Existing RAG methods retrieve information only once at the beginning. We propose Forward-Looking Active Retrieval Augmented Generation "
            "(FLARE), which monitors generation confidence and triggers retrieval only when the model anticipates generating low-probability tokens."
        ),
        "cites": ["ir_rag", "ai_gpt3"],
    },
    {
        "id_key": "ir_crag",
        "folder_name": "Information Retrieval & Graph Intelligence",
        "title": "Corrective Retrieval Augmented Generation",
        "authors": [
            "Shi-Qi Yan",
            "Jia-Chen Gu",
            "Yun Zhu",
            "Zhen-Hua Ling",
        ],
        "publication_year": 2024,
        "venue": "arXiv 2024",
        "doi": "10.48550/arXiv.2401.15884",
        "page_count": 16,
        "abstract": (
            "Retrieval-Augmented Generation (RAG) is vulnerable to retrieval errors that mislead downstream generators. We propose "
            "Corrective Retrieval Augmented Generation (CRAG), designing a retrieval evaluator to assess document quality and dynamically trigger web search."
        ),
        "cites": ["ir_rag", "ir_self_rag", "ir_dpr"],
    },
]


def ensure_cas_blob(content_bytes: bytes, blobs_dir: Path) -> tuple[str, str, int]:
    """Saves physical binary bytes into storage/blobs/{hash[:2]}/{hash[2:4]}/{hash}."""
    content_hash = hashlib.sha256(content_bytes).hexdigest()
    storage_subpath = Path(content_hash[:2]) / content_hash[2:4] / content_hash
    target_path = blobs_dir / storage_subpath
    target_path.parent.mkdir(parents=True, exist_ok=True)
    if not target_path.exists():
        target_path.write_bytes(content_bytes)
    return content_hash, str(storage_subpath), len(content_bytes)


async def seed_large_library_for_user(
    db: AsyncSession,
    user_id: UUID,
    blobs_dir: Path | None = None,
) -> dict[str, Any]:
    """Idempotently seed 5 research folders, 100 papers, chunks, graph nodes, and citations."""
    if blobs_dir is None:
        repo_root = Path(__file__).resolve().parent.parent.parent.parent.parent
        blobs_dir = repo_root / "storage" / "blobs"
    blobs_dir.mkdir(parents=True, exist_ok=True)

    # 1. Seed or retrieve 5 research folders
    folder_map: dict[str, FolderModel] = {}
    for f_info in RESEARCH_FOLDERS:
        stmt = select(FolderModel).where(
            FolderModel.user_id == user_id,
            FolderModel.name == f_info["name"],
        )
        folder = (await db.execute(stmt)).scalars().first()
        if not folder:
            folder = FolderModel(
                id=uuid4(),
                user_id=user_id,
                name=f_info["name"],
                color=f_info["color"],
                description=f_info["description"],
            )
            db.add(folder)
            await db.flush()
        else:
            folder.color = f_info["color"]
            folder.description = f_info["description"]
            await db.flush()
        folder_map[f_info["name"]] = folder

    # 2. Seed 100 authentic papers
    key_to_doc: dict[str, DocumentModel] = {}
    key_to_node: dict[str, GraphNodeModel] = {}

    for paper in PAPERS_DATA:
        key = paper["id_key"]
        title = paper["title"]
        folder = folder_map[paper["folder_name"]]

        # Ensure physical CAS blob
        pdf_bytes = generate_scholarly_pdf(
            title=title,
            authors=paper["authors"],
            abstract=paper["abstract"],
        )
        chash, spath, fsize = ensure_cas_blob(pdf_bytes, blobs_dir)

        blob_stmt = select(DocumentStorageBlobModel).where(
            DocumentStorageBlobModel.content_hash == chash
        )
        blob = (await db.execute(blob_stmt)).scalars().first()
        if not blob:
            blob = DocumentStorageBlobModel(
                id=uuid4(),
                content_hash=chash,
                file_size_bytes=fsize,
                file_type="application/pdf",
                storage_path=spath,
            )
            db.add(blob)
            await db.flush()

        # Check existing document by user_id and title (prefer persistent)
        doc_stmt = (
            select(DocumentModel)
            .where(
                DocumentModel.user_id == user_id,
                DocumentModel.title == title,
            )
            .order_by(DocumentModel.is_persistent.desc(), DocumentModel.created_at.asc())
        )
        doc = (await db.execute(doc_stmt)).scalars().first()

        parsed_meta = {
            "title": title,
            "authors": paper["authors"],
            "publication_year": paper["publication_year"],
            "venue": paper["venue"],
            "doi": paper["doi"],
            "abstract": paper["abstract"],
            "folder_name": folder.name,
        }

        pages_meta = [
            {"page_number": p, "width": 612.0, "height": 792.0}
            for p in range(1, paper["page_count"] + 1)
        ]

        if not doc:
            doc = DocumentModel(
                id=uuid4(),
                user_id=user_id,
                blob_id=blob.id,
                folder_id=folder.id,
                filename=f"{title}.pdf",
                title=title,
                authors=paper["authors"],
                publication_year=paper["publication_year"],
                doi=paper["doi"],
                content_hash=chash,
                file_size_bytes=fsize,
                page_count=paper["page_count"],
                chunk_count=1,
                pages_metadata=pages_meta,
                parsed_metadata=parsed_meta,
                status="completed",
                stage="completed",
                progress=100,
                is_persistent=True,
                access_status="open_access_pdf",
            )
            db.add(doc)
            await db.flush()

            # Add primary abstract chunk
            chunk = DocumentChunkModel(
                id=uuid4(),
                user_id=user_id,
                document_id=doc.id,
                chunk_index=0,
                page_number=1,
                content=f"{title}\n\nAbstract: {paper['abstract']}",
                bounding_boxes=[[72.0, 712.0, 540.0, 760.0]],
                token_count=len(paper["abstract"].split()) + len(title.split()),
            )
            db.add(chunk)
            await db.flush()
        else:
            # Update existing document to associate with folder and ensure persistent/completed
            doc.folder_id = folder.id
            doc.blob_id = blob.id
            doc.is_persistent = True
            doc.status = "completed"
            doc.stage = "completed"
            doc.progress = 100
            doc.authors = paper["authors"]
            doc.publication_year = paper["publication_year"]
            doc.doi = paper["doi"]
            doc.page_count = paper["page_count"]
            doc.parsed_metadata = parsed_meta
            await db.flush()

        key_to_doc[key] = doc

        # 3. Check or create KnowledgeGraphNodeModel (GraphNodeModel) for Paper
        node_stmt = select(GraphNodeModel).where(
            GraphNodeModel.user_id == user_id,
            GraphNodeModel.node_type == "Paper",
            GraphNodeModel.canonical_name == title,
        )
        gnode = (await db.execute(node_stmt)).scalars().first()

        node_meta = {
            "group": "paper",
            "year": paper["publication_year"],
            "venue": paper["venue"],
            "doi": paper["doi"],
            "folder_id": str(folder.id),
            "folder_name": folder.name,
            "authors": paper["authors"],
            "degree": 0,
        }

        if not gnode:
            gnode = GraphNodeModel(
                id=uuid4(),
                user_id=user_id,
                document_id=doc.id,
                node_type="Paper",
                canonical_name=title,
                display_name=title,
                description=paper["abstract"],
                metadata_json=node_meta,
            )
            db.add(gnode)
            await db.flush()
        else:
            gnode.document_id = doc.id
            gnode.description = paper["abstract"]
            existing_meta = dict(gnode.metadata_json or {})
            existing_meta.update(node_meta)
            gnode.metadata_json = existing_meta
            await db.flush()

        key_to_node[key] = gnode

    # 4. Seed citation edges and reference items
    edge_count = 0
    ref_count = 0

    # In-memory degree counters
    node_degrees: dict[str, int] = {k: 0 for k in key_to_node}

    # Pre-fetch existing max ref_index per document to ensure unique constraint
    doc_ref_indices_res = await db.execute(
        select(ReferenceItemModel.document_id, func.max(ReferenceItemModel.ref_index))
        .where(ReferenceItemModel.user_id == user_id)
        .group_by(ReferenceItemModel.document_id)
    )
    doc_max_ref: dict[UUID, int] = {row[0]: (row[1] or 0) for row in doc_ref_indices_res.all()}

    for paper in PAPERS_DATA:
        src_key = paper["id_key"]
        src_doc = key_to_doc[src_key]
        src_node = key_to_node[src_key]

        for tgt_key in paper.get("cites", []):
            if tgt_key not in key_to_doc or tgt_key not in key_to_node:
                continue

            tgt_doc = key_to_doc[tgt_key]
            tgt_node = key_to_node[tgt_key]

            node_degrees[src_key] += 1
            node_degrees[tgt_key] += 1

            # Ensure GraphEdgeModel (CITES)
            edge_stmt = select(GraphEdgeModel).where(
                GraphEdgeModel.user_id == user_id,
                GraphEdgeModel.source_node_id == src_node.id,
                GraphEdgeModel.target_node_id == tgt_node.id,
                GraphEdgeModel.edge_type == "CITES",
            )
            existing_edge = (await db.execute(edge_stmt)).scalars().first()
            if not existing_edge:
                edge = GraphEdgeModel(
                    id=uuid4(),
                    user_id=user_id,
                    document_id=src_doc.id,
                    source_node_id=src_node.id,
                    target_node_id=tgt_node.id,
                    edge_type="CITES",
                    weight=1.0,
                    metadata_json={"label": "cites"},
                )
                db.add(edge)
                edge_count += 1

            # Ensure ReferenceItemModel
            ref_stmt = select(ReferenceItemModel).where(
                ReferenceItemModel.user_id == user_id,
                ReferenceItemModel.document_id == src_doc.id,
                ReferenceItemModel.resolved_document_id == tgt_doc.id,
            )
            existing_ref = (await db.execute(ref_stmt)).scalars().first()
            if not existing_ref:
                next_idx = doc_max_ref.get(src_doc.id, 0) + 1
                doc_max_ref[src_doc.id] = next_idx
                ref_item = ReferenceItemModel(
                    id=uuid4(),
                    user_id=user_id,
                    document_id=src_doc.id,
                    ref_index=next_idx,
                    raw_text=(
                        f"{tgt_doc.authors[0] if tgt_doc.authors else 'Unknown'} et al. "
                        f"({tgt_doc.publication_year}). {tgt_doc.title}."
                    ),
                    parsed_title=tgt_doc.title,
                    parsed_authors=tgt_doc.authors,
                    parsed_year=tgt_doc.publication_year,
                    resolved_document_id=tgt_doc.id,
                )
                db.add(ref_item)
                ref_count += 1
            else:
                existing_ref.parsed_title = tgt_doc.title
                existing_ref.parsed_authors = tgt_doc.authors
                existing_ref.parsed_year = tgt_doc.publication_year

    # 5. Persist calculated degree into each GraphNode's metadata_json
    for key, gnode in key_to_node.items():
        meta = dict(gnode.metadata_json or {})
        meta["degree"] = node_degrees.get(key, 0)
        gnode.metadata_json = meta

    await db.commit()

    logger.info(
        "Successfully seeded large library",
        user_id=str(user_id),
        folders=len(folder_map),
        papers=len(PAPERS_DATA),
        new_edges=edge_count,
        new_refs=ref_count,
    )

    return {
        "folders": len(folder_map),
        "papers": len(PAPERS_DATA),
        "edges_added": edge_count,
        "refs_added": ref_count,
    }


async def main() -> None:
    parser = argparse.ArgumentParser(
        description="Seed 100 academic papers across 5 research folders"
    )
    parser.add_argument(
        "--email",
        type=str,
        default=TARGET_USER_EMAIL,
        help="Target user email (default: dev@verischolar.edu.vn)",
    )
    args = parser.parse_args()

    async with AsyncSessionLocal() as session:
        user_stmt = select(UserModel).where(UserModel.email == args.email)
        res = await session.execute(user_stmt)
        user = res.scalar_one_or_none()

        if not user:
            print(f"Error: User with email '{args.email}' not found in database.")
            return

        print(f"Seeding 100 academic papers across 5 folders for user: {user.email} ({user.id})...")
        result = await seed_large_library_for_user(session, user.id)
        print(
            f"Done! Seeded {result['papers']} papers across {result['folders']} research folders."
        )
        print(
            f"Citation graph updated: {result['edges_added']} edges, {result['refs_added']} references."
        )


if __name__ == "__main__":
    asyncio.run(main())
