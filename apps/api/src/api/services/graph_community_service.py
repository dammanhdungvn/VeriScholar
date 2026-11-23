"""Deterministic Louvain Community Partitioning Service for Knowledge Graph."""

import math
import re
from typing import Any

import networkx as nx

_STOPWORDS: frozenset[str] = frozenset(
    {
        "a",
        "an",
        "the",
        "for",
        "of",
        "on",
        "in",
        "with",
        "via",
        "to",
        "and",
        "using",
        "from",
        "by",
        "cluster",
        "is",
        "are",
        "towards",
        "toward",
        "into",
        "over",
        "under",
        "based",
    }
)

_SUBTITLE_SPLIT_RE = re.compile(r":|\u2014|\u2013|\s+-\s+")

# Ordered by domain specificity; each entry is (label, compiled_patterns, match_weight).
_TOPIC_RULES: tuple[tuple[str, tuple[re.Pattern[str], ...], int], ...] = tuple(
    (
        label,
        tuple(re.compile(rf"\b{re.escape(kw)}\b") for kw in keywords),
        weight,
    )
    for label, keywords, weight in (
        (
            "Pre-Trained Code Models",
            (
                "codebert",
                "graphcodebert",
                "unixcoder",
                "codet5",
                "plbart",
                "pre-trained model for programming",
                "code representation",
                "code representations",
            ),
            3,
        ),
        (
            "Code Generation LLMs",
            (
                "codellama",
                "starcoder",
                "codex",
                "deepseek-coder",
                "wizardcoder",
                "qwen-coder",
                "code generation",
                "foundation models for code",
                "humaneval",
            ),
            3,
        ),
        (
            "Symbolic Execution & Testing",
            (
                "symbolic execution",
                "concolic",
                "klee",
                "constraint solving",
                "smt solver",
                "test generation",
                "software testing",
            ),
            3,
        ),
        (
            "Fuzzing & Vulnerability Discovery",
            (
                "fuzzing",
                "greybox fuzzing",
                "afl",
                "libfuzzer",
                "honggfuzz",
                "vulnerability discovery",
                "directed fuzzing",
            ),
            3,
        ),
        (
            "Formal Compiler Verification",
            (
                "compcert",
                "formal verification",
                "coq",
                "isabelle",
                "theorem proving",
                "verified compiler",
                "realistic compiler",
                "compcert verification",
            ),
            3,
        ),
        (
            "Automated Program Repair",
            (
                "swe-bench",
                "automated program repair",
                "program repair",
                "bug fixing",
                "patch generation",
                "github issues",
                "fault localization",
            ),
            3,
        ),
        (
            "Static Analysis & Parsing",
            (
                "static analysis",
                "abstract interpretation",
                "tree-sitter",
                "dataflow analysis",
                "taint analysis",
                "pointer analysis",
                "call graph",
            ),
            3,
        ),
        (
            "Consensus & Fault Tolerance",
            (
                "raft",
                "paxos",
                "zookeeper",
                "byzantine",
                "pbft",
                "consensus",
                "state machine replication",
                "fault tolerance",
            ),
            3,
        ),
        (
            "Distributed Storage Systems",
            (
                "gfs",
                "bigtable",
                "spanner",
                "dynamo",
                "chord",
                "ceph",
                "rocksdb",
                "lsm-tree",
                "distributed storage",
                "distributed file system",
            ),
            3,
        ),
        (
            "Batch & Stream Processing",
            (
                "mapreduce",
                "spark",
                "kafka",
                "flink",
                "storm",
                "stream processing",
                "batch processing",
                "resilient distributed datasets",
            ),
            3,
        ),
        (
            "Cluster Scheduling & Serverless",
            (
                "borg",
                "kubernetes",
                "omega",
                "mesos",
                "yarn",
                "serverless",
                "cluster management",
                "cluster scheduling",
            ),
            3,
        ),
        (
            "Dense Retrieval & Reranking",
            (
                "colbert",
                "dpr",
                "bm25",
                "dense passage",
                "reranking",
                "cross-encoder",
                "bi-encoder",
                "splade",
                "contriever",
                "dense retrieval",
            ),
            3,
        ),
        (
            "Self-Reflective RAG",
            (
                "rag",
                "graphrag",
                "self-rag",
                "retrieval-augmented",
                "hyde",
                "corrective rag",
                "crag",
                "adaptive rag",
            ),
            3,
        ),
        (
            "Knowledge Graph Embeddings",
            (
                "transe",
                "rotate",
                "complex",
                "distmult",
                "knowledge graph",
                "knowledge graphs",
                "link prediction",
                "entity alignment",
            ),
            3,
        ),
        (
            "Graph Neural Networks",
            (
                "gcn",
                "gat",
                "graphsage",
                "gin",
                "graph neural",
                "graph attention",
                "message passing",
                "node classification",
                "graph convolutional",
            ),
            3,
        ),
        (
            "Diffusion & Generative Vision",
            (
                "diffusion",
                "ddpm",
                "ddim",
                "controlnet",
                "latent diffusion",
                "stable diffusion",
                "denoising diffusion",
                "score matching",
                "flow matching",
            ),
            3,
        ),
        (
            "Vision Transformers & Detection",
            (
                "vision transformer",
                "vit",
                "swin",
                "detr",
                "yolo",
                "resnet",
                "masked autoencoder",
                "object detection",
            ),
            3,
        ),
        (
            "3D Vision & Neural Rendering",
            (
                "nerf",
                "3d gaussian",
                "gaussian splatting",
                "neural radiance",
                "neural rendering",
                "3d reconstruction",
            ),
            3,
        ),
        (
            "Multimodal Vision-Language",
            (
                "clip",
                "blip",
                "blip-2",
                "llava",
                "flamingo",
                "multimodal",
                "vision-language",
                "visual instruction",
            ),
            3,
        ),
        (
            "Efficient Attention & KV Cache",
            (
                "flashattention",
                "vllm",
                "pagedattention",
                "kv cache",
                "speculative decoding",
                "flash-decoding",
                "ring attention",
                "sparse attention",
            ),
            3,
        ),
        (
            "Distributed LLM Training",
            (
                "zero",
                "megatron",
                "deepspeed",
                "fsdp",
                "tensor parallelism",
                "pipeline parallelism",
                "3d parallelism",
            ),
            3,
        ),
        (
            "Parameter-Efficient Fine-Tuning",
            (
                "lora",
                "qlora",
                "peft",
                "quantization",
                "low-rank adaptation",
                "prefix-tuning",
                "gptq",
                "awq",
            ),
            3,
        ),
        (
            "Reasoning & Agent Workflows",
            (
                "chain-of-thought",
                "tree of thoughts",
                "react",
                "self-refine",
                "toolformer",
                "autonomous agent",
                "reflexion",
                "multi-agent",
            ),
            3,
        ),
        (
            "Alignment & Preference Optimization",
            (
                "rlhf",
                "dpo",
                "ppo",
                "instructgpt",
                "direct preference",
                "constitutional ai",
                "reward model",
                "preference optimization",
            ),
            3,
        ),
        (
            "Masked Language Models",
            (
                "bert",
                "roberta",
                "masked language",
                "electra",
                "deberta",
                "albert",
                "spanbert",
            ),
            2,
        ),
        (
            "Transformers & Self-Attention",
            (
                "attention",
                "transformer",
                "transformers",
                "scaled dot-product",
                "multi-head attention",
                "self-attention",
                "gpt-3",
                "gpt-4",
                "llama",
                "chinchilla",
                "scaling laws",
                "few-shot",
                "in-context learning",
            ),
            1,
        ),
    )
)


def _meaningful_tokens(text: str) -> list[str]:
    """Extract ordered meaningful non-stopword tokens from a title fragment."""
    tokens: list[str] = []
    for raw in text.split():
        cleaned = raw.strip(".,;:!?()[]{}\"'")
        if not cleaned:
            continue
        if cleaned.lower() in _STOPWORDS:
            continue
        tokens.append(cleaned)
    return tokens


def _fallback_concise_label(best_label: str, comm_id: int = 0) -> str:
    """Derive a concise 2-4 word label from a representative title without 'Cluster'."""
    cleaned_best = re.sub(r"\s+cluster$", "", best_label.strip(), flags=re.IGNORECASE).strip()
    if not cleaned_best:
        return f"Research Topic {comm_id + 1}"

    parts = _SUBTITLE_SPLIT_RE.split(cleaned_best, maxsplit=1)
    head = parts[0].strip()
    tail = parts[1].strip() if len(parts) > 1 else ""

    head_tokens = _meaningful_tokens(head)
    tail_tokens = _meaningful_tokens(tail) if tail else []

    if len(head_tokens) >= 2:
        selected = head_tokens[:4]
    else:
        selected = list(head_tokens)
        seen_lower = {t.lower() for t in selected}
        for tok in tail_tokens:
            if len(selected) >= 3:
                break
            if tok.lower() not in seen_lower:
                selected.append(tok)
                seen_lower.add(tok.lower())

    if not selected:
        raw_words = [w for w in cleaned_best.split() if w.lower() != "cluster"][:4]
        return " ".join(raw_words) if raw_words else f"Research Topic {comm_id + 1}"

    return " ".join(selected[:4])


def _rank_community_nodes(
    comm_nodes: list[str],
    node_types: dict[str, str],
    G: nx.Graph,
) -> list[str]:
    """Rank nodes in a community with Paper nodes first, then by weighted degree descending."""

    def _node_rank_key(nid: str) -> tuple[int, float, str]:
        is_paper = 1 if node_types.get(nid, "paper").lower() == "paper" else 0
        deg = float(G.degree(nid, weight="weight"))
        return (-is_paper, -deg, nid)

    return sorted(comm_nodes, key=_node_rank_key)


def _derive_topic_label(
    comm_nodes: list[str],
    node_labels: dict[str, str],
    node_types: dict[str, str],
    G: nx.Graph,
    comm_id: int,
) -> str:
    """Derive a concise 2-4 word scholarly topic label for a single graph community."""
    labels = _derive_contrastive_community_labels([comm_nodes], node_labels, node_types, G)
    return labels[0] if labels else f"Research Topic {comm_id + 1}"


def _derive_contrastive_community_labels(
    sorted_comms: list[list[str]],
    node_labels: dict[str, str],
    node_types: dict[str, str],
    G: nx.Graph,
) -> list[str]:
    """Derive distinct 2-4 word scholarly sub-topic labels via 3-stage contrastive c-TF-IDF."""
    num_comms = len(sorted_comms)
    if num_comms == 0:
        return []

    ranked_per_comm: list[list[str]] = []
    concept_methods_per_comm: list[list[tuple[str, str]]] = []
    papers_per_comm: list[list[tuple[str, str]]] = []
    corpus_per_comm: list[str] = []
    best_label_per_comm: list[str] = []

    for comm_nodes in sorted_comms:
        ranked = _rank_community_nodes(comm_nodes, node_types, G)
        ranked_per_comm.append(ranked)
        best_label_per_comm.append(node_labels.get(ranked[0], "").strip() if ranked else "")

        cm_nodes: list[tuple[str, str]] = []
        paper_nodes: list[tuple[str, str]] = []
        for nid in ranked:
            lbl = node_labels.get(nid, "").strip()
            if not lbl:
                continue
            ntype = node_types.get(nid, "paper").lower()
            if ntype in {"concept", "method"}:
                cm_nodes.append((nid, lbl))
            elif ntype == "paper":
                paper_nodes.append((nid, lbl))

        concept_methods_per_comm.append(cm_nodes)
        papers_per_comm.append(paper_nodes)

        evidence_labels = [lbl for _, lbl in cm_nodes] + [lbl for _, lbl in paper_nodes[:5]]
        if not evidence_labels:
            evidence_labels = [lbl for nid in ranked if (lbl := node_labels.get(nid, "").strip())]
        corpus_per_comm.append(" | ".join(evidence_labels).lower())

    # -------------------------------------------------------------------------
    # Stage 1: Rule Contrastive Matching
    # -------------------------------------------------------------------------
    rule_matches: dict[tuple[int, int], int] = {}
    rule_df: dict[int, int] = {}

    for r_idx, (_topic_label, patterns, _weight) in enumerate(_TOPIC_RULES):
        df_count = 0
        for c_idx, corpus_text in enumerate(corpus_per_comm):
            if not corpus_text:
                continue
            m_count = sum(1 for pat in patterns if pat.search(corpus_text))
            if m_count > 0:
                rule_matches[(c_idx, r_idx)] = m_count
                df_count += 1
        if df_count > 0:
            rule_df[r_idx] = df_count

    rule_candidates: list[tuple[float, int, int, int, int, int, str]] = []
    best_rule_for_comm: dict[int, tuple[float, int, int, str]] = {}

    for (c_idx, r_idx), m_count in rule_matches.items():
        topic_label, _patterns, weight = _TOPIC_RULES[r_idx]
        df_r = rule_df[r_idx]
        contrastive_score = float(m_count) * math.log(1.0 + (float(num_comms) / float(df_r)))
        weighted_score = contrastive_score * float(weight)
        rule_candidates.append(
            (weighted_score, m_count, weight, -c_idx, -r_idx, c_idx, topic_label)
        )
        prev_best = best_rule_for_comm.get(c_idx)
        cand_key = (weighted_score, m_count, -r_idx, topic_label)
        if prev_best is None or cand_key[:3] > prev_best[:3]:
            best_rule_for_comm[c_idx] = cand_key

    rule_candidates.sort(reverse=True)

    assigned_labels: dict[int, str] = {}
    claimed_labels: set[str] = set()
    rule_owner: dict[str, int] = {}

    for (
        _w_score,
        _m_count,
        _weight,
        _neg_c,
        _neg_r,
        c_idx,
        topic_label,
    ) in rule_candidates:
        if c_idx in assigned_labels:
            continue
        lower_lbl = topic_label.lower()
        if lower_lbl in claimed_labels:
            continue
        assigned_labels[c_idx] = topic_label
        claimed_labels.add(lower_lbl)
        rule_owner[topic_label] = c_idx

    # -------------------------------------------------------------------------
    # Stage 2: c-TF-IDF Graph Entity & Phrase Synthesis
    # -------------------------------------------------------------------------
    comm_candidates: list[dict[str, dict[str, Any]]] = []

    for c_idx in range(num_comms):
        cands: dict[str, dict[str, Any]] = {}
        order_counter = 0

        def _register_candidate(
            phrase: str,
            w_type: float,
            deg: float,
            target_dict: dict[str, dict[str, Any]] = cands,
        ) -> None:
            nonlocal order_counter
            cleaned = re.sub(r"\s+cluster$", "", phrase.strip(), flags=re.IGNORECASE).strip()
            if not cleaned:
                return
            words = cleaned.split()
            if not (2 <= len(words) <= 4):
                return
            key = cleaned.lower()
            if key not in target_dict:
                target_dict[key] = {
                    "display": cleaned,
                    "tf": 1,
                    "w_type": w_type,
                    "deg_sum": deg,
                    "deg_count": 1,
                    "order": order_counter,
                }
                order_counter += 1
            else:
                entry = target_dict[key]
                entry["tf"] += 1
                entry["w_type"] = max(float(entry["w_type"]), w_type)
                entry["deg_sum"] += deg
                entry["deg_count"] += 1

        # 2a. Method and Concept node labels (w_type = 3.0)
        cm_nodes = concept_methods_per_comm[c_idx]
        top_cm_heads: list[tuple[str, float]] = []
        seen_cm_heads: set[str] = set()

        for nid, lbl in cm_nodes:
            deg = float(G.degree(nid, weight="weight"))
            cleaned_lbl = re.sub(r"\s+cluster$", "", lbl.strip(), flags=re.IGNORECASE).strip()
            word_count = len(cleaned_lbl.split())
            if 2 <= word_count <= 4:
                _register_candidate(cleaned_lbl, 3.0, deg)
            elif word_count > 4:
                _register_candidate(_fallback_concise_label(cleaned_lbl, c_idx), 3.0, deg)

            head_tokens = _meaningful_tokens(cleaned_lbl)
            if head_tokens:
                head_term = " ".join(head_tokens[:2])
                head_key = head_term.lower()
                if head_key not in seen_cm_heads and len(top_cm_heads) < 5:
                    seen_cm_heads.add(head_key)
                    top_cm_heads.append((head_term, deg))

        # 2b. Combined pairs of top distinct Method/Concept head terms ("{EntityA} & {EntityB}")
        for i in range(len(top_cm_heads)):
            for j in range(i + 1, len(top_cm_heads)):
                ent_a, deg_a = top_cm_heads[i]
                ent_b, deg_b = top_cm_heads[j]
                pair_phrase = f"{ent_a} & {ent_b}"
                if 2 <= len(pair_phrase.split()) <= 4:
                    _register_candidate(pair_phrase, 3.0, 0.5 * (deg_a + deg_b))

        # 2c. Meaningful 2-4 word title head phrases from _fallback_concise_label(paper_title)
        source_papers = papers_per_comm[c_idx]
        if not source_papers:
            source_papers = [
                (nid, lbl)
                for nid in ranked_per_comm[c_idx]
                if (lbl := node_labels.get(nid, "").strip())
            ]
        for nid, paper_title in source_papers:
            deg = float(G.degree(nid, weight="weight"))
            concise_title = _fallback_concise_label(paper_title, c_idx)
            _register_candidate(concise_title, 1.5, deg)

        # Fallback if a community only had single-word labels
        if not cands and best_label_per_comm[c_idx]:
            concise_fallback = _fallback_concise_label(best_label_per_comm[c_idx], c_idx)
            key = concise_fallback.lower()
            cands[key] = {
                "display": concise_fallback,
                "tf": 1,
                "w_type": 1.5,
                "deg_sum": 0.0,
                "deg_count": 1,
                "order": 0,
            }

        comm_candidates.append(cands)

    phrase_df: dict[str, int] = {}
    for cands in comm_candidates:
        for key in cands:
            phrase_df[key] = phrase_df.get(key, 0) + 1

    stage2_ranked_per_comm: dict[int, list[tuple[float, int, str, str]]] = {}

    for c_idx in range(num_comms):
        cands = comm_candidates[c_idx]
        scored_list: list[tuple[float, int, str, str]] = []
        for key, info in cands.items():
            tf_val = float(info["tf"])
            df_val = float(phrase_df.get(key, 1))
            w_type = float(info["w_type"])
            avg_deg = float(info["deg_sum"]) / float(max(1, int(info["deg_count"])))
            score = tf_val * math.log(1.0 + (float(num_comms) / df_val)) * w_type * (1.0 + avg_deg)
            scored_list.append((score, -int(info["order"]), key, str(info["display"])))
        scored_list.sort(reverse=True)
        stage2_ranked_per_comm[c_idx] = scored_list

        if c_idx in assigned_labels:
            continue

        collided_owner: int | None = None
        if c_idx in best_rule_for_comm:
            best_rule_lbl = best_rule_for_comm[c_idx][3]
            collided_owner = rule_owner.get(best_rule_lbl)

        owner_keys = comm_candidates[collided_owner].keys() if collided_owner is not None else ()

        for _score, _neg_order, key, display in scored_list:
            if key in claimed_labels:
                continue
            if key in owner_keys:
                continue
            assigned_labels[c_idx] = display
            claimed_labels.add(key)
            break

    # -------------------------------------------------------------------------
    # Stage 3: Anti-Collision Cascade
    # -------------------------------------------------------------------------
    def _extract_cascade_phrases(c_idx: int) -> list[str]:
        phrases: list[str] = []
        seen: set[str] = set()
        for nid in ranked_per_comm[c_idx]:
            raw_lbl = node_labels.get(nid, "").strip()
            if not raw_lbl:
                continue
            cleaned = re.sub(r"\s+cluster$", "", raw_lbl, flags=re.IGNORECASE).strip()
            parts = _SUBTITLE_SPLIT_RE.split(cleaned, maxsplit=1)
            if len(parts) > 1:
                tail_tokens = _meaningful_tokens(parts[1])
                for length in (4, 3, 2):
                    if len(tail_tokens) >= length:
                        cand = " ".join(tail_tokens[:length])
                        if cand.lower() not in seen:
                            seen.add(cand.lower())
                            phrases.append(cand)
            tokens = _meaningful_tokens(cleaned)
            for window in (3, 2):
                for start in range(len(tokens) - window + 1):
                    cand = " ".join(tokens[start : start + window])
                    if cand.lower() not in seen:
                        seen.add(cand.lower())
                        phrases.append(cand)
        return phrases

    cascade_per_comm: dict[int, list[str]] = {}

    for c_idx in range(num_comms):
        if c_idx in assigned_labels:
            continue

        if c_idx not in cascade_per_comm:
            cascade_per_comm[c_idx] = _extract_cascade_phrases(c_idx)

        collided_owner = None
        if c_idx in best_rule_for_comm:
            best_rule_lbl = best_rule_for_comm[c_idx][3]
            collided_owner = rule_owner.get(best_rule_lbl)

        owner_cascade: set[str] = set()
        if collided_owner is not None:
            if collided_owner not in cascade_per_comm:
                cascade_per_comm[collided_owner] = _extract_cascade_phrases(collided_owner)
            owner_cascade = {p.lower() for p in cascade_per_comm[collided_owner]}
            owner_cascade.update(comm_candidates[collided_owner].keys())

        selected_cascade: str | None = None
        for cand_phrase in cascade_per_comm[c_idx]:
            words = cand_phrase.split()
            if not (2 <= len(words) <= 4):
                continue
            key = cand_phrase.lower()
            if key in claimed_labels or key in owner_cascade:
                continue
            selected_cascade = cand_phrase
            break

        if selected_cascade is not None:
            assigned_labels[c_idx] = selected_cascade
            claimed_labels.add(selected_cascade.lower())
            continue

        # Ultimate fallback for identical duplicate-topic communities: f"{base_label} ({count})"
        if c_idx in best_rule_for_comm:
            base_label = best_rule_for_comm[c_idx][3]
        elif stage2_ranked_per_comm.get(c_idx):
            base_label = stage2_ranked_per_comm[c_idx][0][3]
        else:
            base_label = _fallback_concise_label(best_label_per_comm[c_idx], c_idx)

        if base_label.lower() not in claimed_labels:
            assigned_labels[c_idx] = base_label
            claimed_labels.add(base_label.lower())
        else:
            count = 2
            while f"{base_label} ({count})".lower() in claimed_labels:
                count += 1
            suffixed = f"{base_label} ({count})"
            assigned_labels[c_idx] = suffixed
            claimed_labels.add(suffixed.lower())

    return [assigned_labels[c_idx] for c_idx in range(num_comms)]



class GraphCommunityService:
    """Service to partition knowledge graph nodes into deterministic communities.

    Uses NetworkX Louvain modularity algorithm with canonical sorting
    and fixed seeding to guarantee zero community ID drift across calls.
    """

    @staticmethod
    def partition_communities(
        nodes: list[dict[str, Any]],
        edges: list[dict[str, Any]],
        seed: int = 42,
    ) -> tuple[dict[str, int], list[dict[str, Any]]]:
        """Partition nodes into deterministic communities based on topology.

        Args:
            nodes: List of node dictionaries with at least 'id' and optionally 'label', 'type'.
            edges: List of edge dictionaries with 'source', 'target', and optionally 'weight'.
            seed: Random seed for Louvain modularity optimization (default: 42).

        Returns:
            Tuple containing:
                - node_to_community: Mapping from node_id to integer community_id (0..k).
                - communities_list: List of community descriptor dicts with
                  {'id': int, 'label': str, 'paper_count': int, 'node_ids': list[str]}.
        """
        if not nodes:
            return {}, []

        # 1. Canonical node processing
        node_labels: dict[str, str] = {}
        node_types: dict[str, str] = {}
        sorted_nodes = sorted(nodes, key=lambda n: str(n.get("id", "")))

        G = nx.Graph()
        for node in sorted_nodes:
            nid = str(node.get("id", "")).strip()
            if not nid:
                continue
            label = str(node.get("label") or node.get("title") or "").strip()
            ntype = str(node.get("type", "Paper")).strip()
            node_labels[nid] = label
            node_types[nid] = ntype
            G.add_node(nid)

        if G.number_of_nodes() == 0:
            return {}, []

        # 2. Canonical edge processing
        sorted_edges = sorted(
            edges,
            key=lambda e: (str(e.get("source", "")), str(e.get("target", ""))),
        )
        for edge in sorted_edges:
            src = str(edge.get("source", "")).strip()
            tgt = str(edge.get("target", "")).strip()
            if src in G and tgt in G and src != tgt:
                raw_weight = edge.get("weight", 1.0)
                try:
                    weight = float(raw_weight) if raw_weight is not None else 1.0
                    if weight <= 0:
                        weight = 1.0
                except (ValueError, TypeError):
                    weight = 1.0
                G.add_edge(src, tgt, weight=weight)

        # 3. Community detection via Louvain modularity
        try:
            raw_communities = nx.community.louvain_communities(
                G,
                weight="weight",
                resolution=1.0,
                seed=seed,
            )
        except Exception:
            raw_communities = list(nx.connected_components(G))

        # 4. Canonical deterministic sorting of communities
        # Sort node IDs within each community alphabetically
        sorted_comm_node_ids = [sorted(comm) for comm in raw_communities if comm]

        # Sort communities by size descending, then by lowest node id ascending
        sorted_comms = sorted(
            sorted_comm_node_ids,
            key=lambda c: (-len(c), c[0] if c else ""),
        )

        node_to_community: dict[str, int] = {}
        communities_list: list[dict[str, Any]] = []
        community_labels = _derive_contrastive_community_labels(
            sorted_comms, node_labels, node_types, G
        )

        for comm_id, comm_nodes in enumerate(sorted_comms):
            for nid in comm_nodes:
                node_to_community[nid] = comm_id

            comm_label = community_labels[comm_id]

            paper_count = sum(
                1 for nid in comm_nodes if node_types.get(nid, "paper").lower() == "paper"
            )

            communities_list.append(
                {
                    "id": comm_id,
                    "label": comm_label,
                    "paper_count": paper_count,
                    "node_ids": comm_nodes,
                }
            )

        return node_to_community, communities_list
