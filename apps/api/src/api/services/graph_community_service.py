"""Deterministic Louvain Community Partitioning Service for Knowledge Graph."""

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
            "Efficient LLM Systems",
            (
                "flashattention",
                "vllm",
                "pagedattention",
                "zero",
                "megatron",
                "deepspeed",
                "kv cache",
                "speculative decoding",
                "tensor parallelism",
            ),
            3,
        ),
        (
            "Retrieval-Augmented Generation",
            (
                "rag",
                "graphrag",
                "self-rag",
                "retrieval",
                "bm25",
                "colbert",
                "dpr",
                "hyde",
                "reranking",
                "dense passage",
            ),
            3,
        ),
        (
            "Graph Representation Learning",
            (
                "gcn",
                "gat",
                "graphsage",
                "transe",
                "rotate",
                "graph neural",
                "graph attention",
                "knowledge graph",
                "knowledge graphs",
                "message passing",
                "link prediction",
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
            "Code & Verification",
            (
                "codebert",
                "graphcodebert",
                "codellama",
                "starcoder",
                "fuzzing",
                "symbolic",
                "compcert",
                "swe-bench",
                "formal verification",
                "static analysis",
            ),
            3,
        ),
        (
            "Distributed Data Systems",
            (
                "mapreduce",
                "gfs",
                "bigtable",
                "spanner",
                "spark",
                "kafka",
                "zookeeper",
                "raft",
                "paxos",
                "dynamo",
                "chord",
                "borg",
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
            "Vision & Multimodal Models",
            (
                "clip",
                "blip",
                "blip-2",
                "llava",
                "vision transformer",
                "vit",
                "resnet",
                "yolo",
                "multimodal",
            ),
            2,
        ),
        (
            "Reasoning & AI Agents",
            (
                "chain-of-thought",
                "tree of thoughts",
                "react",
                "self-refine",
                "toolformer",
                "autonomous agent",
            ),
            2,
        ),
        (
            "Efficient Fine-Tuning",
            (
                "lora",
                "qlora",
                "peft",
                "quantization",
                "low-rank adaptation",
            ),
            2,
        ),
        (
            "Foundation Language Models",
            (
                "gpt-3",
                "gpt-4",
                "llama",
                "chinchilla",
                "scaling laws",
                "few-shot",
                "in-context learning",
            ),
            2,
        ),
        (
            "Transformers & Attention",
            (
                "attention",
                "transformer",
                "transformers",
                "scaled dot-product",
                "multi-head attention",
                "self-attention",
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


def _fallback_concise_label(best_label: str, comm_id: int) -> str:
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


def _derive_topic_label(
    comm_nodes: list[str],
    node_labels: dict[str, str],
    node_types: dict[str, str],
    G: nx.Graph,
    comm_id: int,
) -> str:
    """Derive a concise 2-4 word scholarly topic label for a graph community."""

    def _node_rank_key(nid: str) -> tuple[int, float, str]:
        is_paper = 1 if node_types.get(nid, "paper").lower() == "paper" else 0
        deg = float(G.degree(nid, weight="weight"))
        return (-is_paper, -deg, nid)

    ranked_nodes = sorted(comm_nodes, key=_node_rank_key)
    best_node_id = ranked_nodes[0]
    best_label = node_labels.get(best_node_id, "").strip()

    concept_method_labels: list[str] = []
    top_paper_labels: list[str] = []
    for nid in ranked_nodes:
        lbl = node_labels.get(nid, "").strip()
        if not lbl:
            continue
        ntype = node_types.get(nid, "paper").lower()
        if ntype in {"concept", "method"}:
            concept_method_labels.append(lbl)
        elif ntype == "paper" and len(top_paper_labels) < 5:
            top_paper_labels.append(lbl)

    evidence_labels = concept_method_labels + top_paper_labels
    if not evidence_labels:
        evidence_labels = [lbl for nid in ranked_nodes if (lbl := node_labels.get(nid, "").strip())]

    corpus_text = " | ".join(evidence_labels).lower()
    if corpus_text:
        best_topic: str | None = None
        best_score = 0
        for topic_label, patterns, weight in _TOPIC_RULES:
            matches = sum(1 for pat in patterns if pat.search(corpus_text))
            score = matches * weight
            if score > best_score:
                best_score = score
                best_topic = topic_label
        if best_topic is not None:
            return best_topic

    return _fallback_concise_label(best_label, comm_id)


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
        used_labels: dict[str, int] = {}
        seen_labels: set[str] = set()

        for comm_id, comm_nodes in enumerate(sorted_comms):
            for nid in comm_nodes:
                node_to_community[nid] = comm_id

            base_label = _derive_topic_label(comm_nodes, node_labels, node_types, G, comm_id)
            count = used_labels.get(base_label, 0) + 1
            used_labels[base_label] = count
            if count == 1 and base_label not in seen_labels:
                comm_label = base_label
            else:
                while True:
                    candidate = f"{base_label} ({count})"
                    if candidate not in seen_labels:
                        comm_label = candidate
                        break
                    count += 1
                used_labels[base_label] = count
            seen_labels.add(comm_label)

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
