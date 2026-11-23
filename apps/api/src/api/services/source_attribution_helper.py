"""Shared helpers for building and extracting standardized source_attributions."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any, Literal

SourceType = Literal["library_graph", "library_pdf", "arxiv_live"]

_STOP_WORDS: frozenset[str] = frozenset(
    {"a", "an", "the", "of", "on", "in", "for", "to", "and", "with", "by"}
)


def _coerce_year(raw: Any) -> int | None:
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return raw if 1000 <= raw <= 3000 else None
    if isinstance(raw, float):
        y = int(raw)
        return y if 1000 <= y <= 3000 else None
    if isinstance(raw, str):
        m = re.search(r"\b(19\d{2}|20\d{2})\b", raw)
        if m:
            return int(m.group(1))
    return None


def _coerce_score(raw: Any) -> float | None:
    if raw is None or isinstance(raw, bool):
        return None
    try:
        return round(float(raw), 4)
    except (TypeError, ValueError):
        return None


def _clean_snippet(raw: Any, max_chars: int = 400) -> str | None:
    if raw is None:
        return None
    text = " ".join(str(raw).split()).strip()
    if not text:
        return None
    return text[:max_chars]


def _extract_year_from_bibtex(bibtex_entry: str | None) -> int | None:
    if not bibtex_entry:
        return None
    m = re.search(r"year\s*=\s*[\{\"']?(\d{4})[\}\"']?", bibtex_entry, re.IGNORECASE)
    return int(m.group(1)) if m else None


def build_bibtex_key_and_entry(
    title: str | None,
    authors: Any = None,
    year: int | str | None = None,
    fallback_id: str | None = None,
    arxiv_id: str | None = None,
) -> tuple[str, str]:
    """Generate a deterministic BibTeX citation key and normalized @article entry."""
    first_author_last = "scholar"
    author_list: list[str] = []
    if isinstance(authors, list):
        author_list = [str(a).strip() for a in authors if str(a).strip()]
    elif isinstance(authors, str) and authors.strip():
        author_list = [a.strip() for a in re.split(r"\s+and\s+|;", authors) if a.strip()]

    if author_list:
        first_author = author_list[0]
        if "," in first_author:
            last_raw = first_author.split(",", 1)[0].strip()
        else:
            parts = first_author.split()
            last_raw = parts[-1] if parts else first_author
        cleaned_last = re.sub(r"[^a-zA-Z0-9]", "", last_raw).lower()
        if cleaned_last:
            first_author_last = cleaned_last

    coerced_year = _coerce_year(year)
    year_str = (
        str(coerced_year)
        if coerced_year is not None
        else (str(year).strip() if year and str(year).strip() else "")
    )

    title_words = [re.sub(r"[^a-zA-Z0-9]", "", w).lower() for w in (title or "").split()]
    title_words = [w for w in title_words if w]
    fallback_tok = re.sub(r"[^a-zA-Z0-9]", "", str(fallback_id or "ref")).lower()[:10] or "ref"
    first_word = next(
        (w for w in title_words if w not in _STOP_WORDS),
        title_words[0] if title_words else fallback_tok,
    )
    bibtex_key = f"{first_author_last}{year_str}{first_word}"

    author_bib = " and ".join(author_list) if author_list else "Unknown"
    title_bib = (title or "Untitled Paper").replace("{", "").replace("}", "").strip() or (
        "Untitled Paper"
    )
    year_bib = year_str or "n.d."

    fields = [
        f"author={{{author_bib}}}",
        f"title={{{title_bib}}}",
        f"year={{{year_bib}}}",
    ]
    if arxiv_id and str(arxiv_id).strip():
        clean_aid = str(arxiv_id).strip()
        fields.append(f"eprint={{{clean_aid}}}")
        fields.append("archivePrefix={arXiv}")

    bibtex_entry = f"@article{{{bibtex_key}, {', '.join(fields)}}}"
    return bibtex_key, bibtex_entry


def build_source_attribution(
    *,
    id: str,
    source_type: SourceType,
    title: str,
    year: int | str | None = None,
    document_id: str | None = None,
    node_id: str | None = None,
    arxiv_id: str | None = None,
    snippet: str | None = None,
    score: float | None = None,
    bibtex_key: str | None = None,
    bibtex_entry: str | None = None,
) -> dict[str, Any]:
    """Build a canonical source attribution dictionary."""
    clean_title = str(title or "").strip() or "Untitled Source"
    return {
        "id": str(id),
        "source_type": source_type,
        "title": clean_title,
        "year": _coerce_year(year),
        "document_id": str(document_id) if document_id else None,
        "node_id": str(node_id) if node_id else None,
        "arxiv_id": str(arxiv_id) if arxiv_id else None,
        "snippet": _clean_snippet(snippet),
        "score": _coerce_score(score),
        "bibtex_key": str(bibtex_key) if bibtex_key else None,
        "bibtex_entry": str(bibtex_entry) if bibtex_entry else None,
    }


def _iter_tool_observations(
    tool_observations: Sequence[Mapping[str, Any]],
) -> list[tuple[str, dict[str, Any]]]:
    pairs: list[tuple[str, dict[str, Any]]] = []
    for obs in tool_observations:
        if not isinstance(obs, Mapping):
            continue
        t_name = str(obs.get("name") or obs.get("tool_name") or "").strip()
        raw_res = obs.get("result")
        if raw_res is None:
            raw_res = obs.get("output")
        if isinstance(raw_res, Mapping):
            pairs.append((t_name, dict(raw_res)))
    return pairs


def _extract_arxiv_paper_attributions(
    papers: Sequence[Any],
    seen_keys: set[tuple[str, str]],
) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for paper in papers:
        if not isinstance(paper, Mapping):
            continue
        title = str(paper.get("title") or "").strip() or "Untitled arXiv Paper"
        arxiv_id = paper.get("arxiv_id")
        arxiv_str = str(arxiv_id).strip() if arxiv_id else None
        year = (
            paper.get("publication_year")
            if paper.get("publication_year") is not None
            else paper.get("year")
        )
        authors = paper.get("authors")
        bibtex_key = paper.get("bibtex_key")
        bibtex_entry = paper.get("bibtex_entry")
        if not bibtex_key or not bibtex_entry:
            gen_key, gen_entry = build_bibtex_key_and_entry(
                title=title,
                authors=authors,
                year=year,
                fallback_id=arxiv_str or title,
                arxiv_id=arxiv_str,
            )
            bibtex_key = bibtex_key or gen_key
            bibtex_entry = bibtex_entry or gen_entry

        dedup_key = ("arxiv_live", (arxiv_str or title).lower())
        if dedup_key in seen_keys:
            continue
        seen_keys.add(dedup_key)

        items.append(
            build_source_attribution(
                id=f"arxiv:{arxiv_str or bibtex_key}",
                source_type="arxiv_live",
                title=title,
                year=year,
                document_id=None,
                node_id=None,
                arxiv_id=arxiv_str,
                snippet=paper.get("abstract") or paper.get("snippet"),
                score=paper.get("score"),
                bibtex_key=bibtex_key,
                bibtex_entry=bibtex_entry,
            )
        )
    return items


def extract_graph_attributions(
    tool_observations: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Extract deduplicated source attributions from GraphAgent tool observations."""
    attributions: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str]] = set()

    for t_name, res in _iter_tool_observations(tool_observations):
        if t_name == "search_knowledge_graph":
            subgraph = res.get("subgraph") if isinstance(res.get("subgraph"), Mapping) else {}
            raw_nodes = res.get("nodes")
            if not isinstance(raw_nodes, list):
                raw_nodes = subgraph.get("nodes") if isinstance(subgraph.get("nodes"), list) else []

            raw_evidence = res.get("evidence_chunks")
            if not isinstance(raw_evidence, list):
                raw_evidence = (
                    subgraph.get("evidence") if isinstance(subgraph.get("evidence"), list) else []
                )

            doc_meta_by_id: dict[str, dict[str, Any]] = {}
            chunk_snippet_by_doc: dict[str, str] = {}
            for ev in raw_evidence:
                if not isinstance(ev, Mapping):
                    continue
                ev_doc = ev.get("document_id")
                ev_text = _clean_snippet(
                    ev.get("chunk_text") or ev.get("content") or ev.get("excerpt")
                )
                if ev_doc and ev_text and str(ev_doc) not in chunk_snippet_by_doc:
                    chunk_snippet_by_doc[str(ev_doc)] = ev_text

            paper_or_wiki_nodes: list[Mapping[str, Any]] = []
            other_nodes: list[Mapping[str, Any]] = []
            for n in raw_nodes:
                if not isinstance(n, Mapping):
                    continue
                meta = n.get("metadata") if isinstance(n.get("metadata"), Mapping) else {}
                doc_id = (
                    n.get("document_id")
                    or n.get("paper_id")
                    or meta.get("document_id")
                    or meta.get("paper_id")
                )
                title = meta.get("title") or n.get("name") or n.get("label")
                year = meta.get("year") or meta.get("publication_year") or n.get("year")
                authors = meta.get("authors") or n.get("authors")
                arxiv_id = meta.get("arxiv_id") or n.get("arxiv_id")
                ntype = str(n.get("type") or "").strip().lower()

                if doc_id and ntype in ("paper", "wikipage", ""):
                    doc_meta_by_id[str(doc_id)] = {
                        "title": title,
                        "year": year,
                        "authors": authors,
                        "arxiv_id": arxiv_id,
                    }

                if ntype in ("paper", "wikipage", ""):
                    paper_or_wiki_nodes.append(n)
                else:
                    other_nodes.append(n)

            selected_nodes = paper_or_wiki_nodes if paper_or_wiki_nodes else other_nodes
            for n in selected_nodes:
                meta = n.get("metadata") if isinstance(n.get("metadata"), Mapping) else {}
                node_id = n.get("id")
                doc_id = (
                    n.get("document_id")
                    or n.get("paper_id")
                    or meta.get("document_id")
                    or meta.get("paper_id")
                )
                title = str(meta.get("title") or n.get("name") or n.get("label") or "").strip()
                if not title and not doc_id and not node_id:
                    continue
                display_title = title or "Library Knowledge Node"
                year = meta.get("year") or meta.get("publication_year") or n.get("year")
                authors = meta.get("authors") or n.get("authors")
                arxiv_id = meta.get("arxiv_id") or n.get("arxiv_id")
                score = (
                    meta.get("score") if meta.get("score") is not None else meta.get("similarity")
                )
                if score is None:
                    score = n.get("score")

                snippet = (
                    meta.get("summary")
                    or meta.get("description")
                    or meta.get("abstract")
                    or n.get("snippet")
                    or (chunk_snippet_by_doc.get(str(doc_id)) if doc_id else None)
                )
                bibtex_key, bibtex_entry = build_bibtex_key_and_entry(
                    title=display_title,
                    authors=authors,
                    year=year,
                    fallback_id=str(doc_id or node_id or display_title),
                    arxiv_id=str(arxiv_id) if arxiv_id else None,
                )

                dedup_id = str(doc_id or node_id or display_title).lower()
                dedup_key = ("library_graph", dedup_id)
                if dedup_key in seen_keys:
                    continue
                seen_keys.add(dedup_key)

                attributions.append(
                    build_source_attribution(
                        id=f"graph:{node_id or doc_id or bibtex_key}",
                        source_type="library_graph",
                        title=display_title,
                        year=year,
                        document_id=str(doc_id) if doc_id else None,
                        node_id=str(node_id) if node_id else None,
                        arxiv_id=str(arxiv_id) if arxiv_id else None,
                        snippet=snippet,
                        score=score,
                        bibtex_key=bibtex_key,
                        bibtex_entry=bibtex_entry,
                    )
                )

            for ev in raw_evidence:
                if not isinstance(ev, Mapping):
                    continue
                snippet = _clean_snippet(
                    ev.get("chunk_text") or ev.get("content") or ev.get("excerpt")
                )
                if not snippet:
                    continue
                doc_id = ev.get("document_id")
                chunk_id = ev.get("chunk_id") or ev.get("id")
                doc_info = doc_meta_by_id.get(str(doc_id), {}) if doc_id else {}
                title = str(
                    ev.get("document_title")
                    or ev.get("title")
                    or doc_info.get("title")
                    or "Library Document"
                ).strip()
                year = ev.get("year") or ev.get("publication_year") or doc_info.get("year")
                authors = ev.get("authors") or doc_info.get("authors")
                arxiv_id = ev.get("arxiv_id") or doc_info.get("arxiv_id")
                score = ev.get("score") if ev.get("score") is not None else ev.get("similarity")

                bibtex_key, bibtex_entry = build_bibtex_key_and_entry(
                    title=title,
                    authors=authors,
                    year=year,
                    fallback_id=str(doc_id or chunk_id or title),
                    arxiv_id=str(arxiv_id) if arxiv_id else None,
                )
                dedup_id = str(doc_id or chunk_id or snippet[:64]).lower()
                dedup_key = ("library_pdf", dedup_id)
                if dedup_key in seen_keys:
                    continue
                seen_keys.add(dedup_key)

                attributions.append(
                    build_source_attribution(
                        id=f"pdf:{doc_id or chunk_id or bibtex_key}",
                        source_type="library_pdf",
                        title=title,
                        year=year,
                        document_id=str(doc_id) if doc_id else None,
                        node_id=None,
                        arxiv_id=str(arxiv_id) if arxiv_id else None,
                        snippet=snippet,
                        score=score,
                        bibtex_key=bibtex_key,
                        bibtex_entry=bibtex_entry,
                    )
                )

        elif t_name == "search_formula_in_graph":
            papers = res.get("papers") if isinstance(res.get("papers"), list) else []
            paper_meta_by_doc: dict[str, dict[str, Any]] = {}
            for p in papers:
                if not isinstance(p, Mapping):
                    continue
                node_id = p.get("node_id") or p.get("id")
                doc_id = p.get("document_id") or p.get("paper_id")
                title = str(p.get("title") or p.get("name") or "").strip()
                if not title and not doc_id and not node_id:
                    continue
                display_title = title or "Library Paper"
                year = p.get("year") or p.get("publication_year")
                authors = p.get("authors")
                arxiv_id = p.get("arxiv_id")
                if doc_id:
                    paper_meta_by_doc[str(doc_id)] = {
                        "title": display_title,
                        "year": year,
                        "authors": authors,
                        "arxiv_id": arxiv_id,
                    }
                bibtex_key = p.get("bibtex_key")
                bibtex_entry = p.get("bibtex_entry")
                if not bibtex_key or not bibtex_entry:
                    gen_key, gen_entry = build_bibtex_key_and_entry(
                        title=display_title,
                        authors=authors,
                        year=year,
                        fallback_id=str(doc_id or node_id or display_title),
                        arxiv_id=str(arxiv_id) if arxiv_id else None,
                    )
                    bibtex_key = bibtex_key or gen_key
                    bibtex_entry = bibtex_entry or gen_entry
                dedup_id = str(doc_id or node_id or display_title).lower()
                dedup_key = ("library_graph", dedup_id)
                if dedup_key in seen_keys:
                    continue
                seen_keys.add(dedup_key)
                attributions.append(
                    build_source_attribution(
                        id=f"graph:{node_id or doc_id or bibtex_key}",
                        source_type="library_graph",
                        title=display_title,
                        year=year,
                        document_id=str(doc_id) if doc_id else None,
                        node_id=str(node_id) if node_id else None,
                        arxiv_id=str(arxiv_id) if arxiv_id else None,
                        snippet=p.get("snippet"),
                        score=p.get("score"),
                        bibtex_key=bibtex_key,
                        bibtex_entry=bibtex_entry,
                    )
                )

            raw_evidence = (
                res.get("evidence_chunks") if isinstance(res.get("evidence_chunks"), list) else []
            )
            for ev in raw_evidence:
                if not isinstance(ev, Mapping):
                    continue
                snippet = _clean_snippet(
                    ev.get("chunk_text") or ev.get("content") or ev.get("excerpt")
                )
                if not snippet:
                    continue
                doc_id = ev.get("document_id")
                chunk_id = ev.get("chunk_id") or ev.get("id")
                doc_info = paper_meta_by_doc.get(str(doc_id), {}) if doc_id else {}
                title = str(
                    ev.get("document_title")
                    or ev.get("title")
                    or doc_info.get("title")
                    or "Library Document"
                ).strip()
                year = ev.get("year") or ev.get("publication_year") or doc_info.get("year")
                authors = ev.get("authors") or doc_info.get("authors")
                arxiv_id = ev.get("arxiv_id") or doc_info.get("arxiv_id")
                score = ev.get("score") if ev.get("score") is not None else ev.get("similarity")
                bibtex_key, bibtex_entry = build_bibtex_key_and_entry(
                    title=title,
                    authors=authors,
                    year=year,
                    fallback_id=str(doc_id or chunk_id or title),
                    arxiv_id=str(arxiv_id) if arxiv_id else None,
                )
                dedup_id = str(doc_id or chunk_id or snippet[:64]).lower()
                dedup_key = ("library_pdf", dedup_id)
                if dedup_key in seen_keys:
                    continue
                seen_keys.add(dedup_key)
                attributions.append(
                    build_source_attribution(
                        id=f"pdf:{doc_id or chunk_id or bibtex_key}",
                        source_type="library_pdf",
                        title=title,
                        year=year,
                        document_id=str(doc_id) if doc_id else None,
                        node_id=None,
                        arxiv_id=str(arxiv_id) if arxiv_id else None,
                        snippet=snippet,
                        score=score,
                        bibtex_key=bibtex_key,
                        bibtex_entry=bibtex_entry,
                    )
                )

        elif t_name in ("search_academic_web_arxiv", "search_arxiv", "search_arxiv_live"):
            papers = res.get("papers") if isinstance(res.get("papers"), list) else []
            attributions.extend(_extract_arxiv_paper_attributions(papers, seen_keys))

    return attributions


def extract_writing_attributions(
    tool_observations: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Extract deduplicated source attributions from LatexCoauthorAgent tool observations."""
    attributions: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str]] = set()

    for t_name, res in _iter_tool_observations(tool_observations):
        if t_name == "query_library_evidence":
            evidence_list = res.get("evidence") if isinstance(res.get("evidence"), list) else []
            for idx, ev in enumerate(evidence_list):
                if not isinstance(ev, Mapping):
                    continue
                raw_source_type = ev.get("source_type")
                source_type: SourceType = (
                    raw_source_type
                    if raw_source_type in ("library_graph", "library_pdf")
                    else "library_pdf"
                )
                doc_id = ev.get("document_id")
                node_id = ev.get("node_id")
                chunk_id = ev.get("chunk_id") or ev.get("id")
                title = str(
                    ev.get("document_title")
                    or ev.get("source_title")
                    or ev.get("title")
                    or "Library Source"
                ).strip()
                bibtex_key = ev.get("citation_key_hint") or ev.get("bibtex_key")
                bibtex_entry = ev.get("bibtex_entry")
                year = (
                    ev.get("year")
                    or ev.get("publication_year")
                    or _extract_year_from_bibtex(str(bibtex_entry) if bibtex_entry else None)
                )
                authors = ev.get("authors")
                arxiv_id = ev.get("arxiv_id")

                if not bibtex_key or not bibtex_entry:
                    gen_key, gen_entry = build_bibtex_key_and_entry(
                        title=title,
                        authors=authors,
                        year=year,
                        fallback_id=str(doc_id or chunk_id or idx),
                        arxiv_id=str(arxiv_id) if arxiv_id else None,
                    )
                    bibtex_key = bibtex_key or gen_key
                    bibtex_entry = bibtex_entry or gen_entry

                snippet = (
                    ev.get("excerpt")
                    or ev.get("claim")
                    or ev.get("chunk_text")
                    or ev.get("content")
                )
                dedup_id = str(doc_id or node_id or bibtex_key or title).lower()
                dedup_key = (source_type, dedup_id)
                if dedup_key in seen_keys:
                    continue
                seen_keys.add(dedup_key)

                item_prefix = "graph" if source_type == "library_graph" else "pdf"
                attributions.append(
                    build_source_attribution(
                        id=f"{item_prefix}:{doc_id or node_id or chunk_id or bibtex_key}",
                        source_type=source_type,
                        title=title,
                        year=year,
                        document_id=str(doc_id) if doc_id else None,
                        node_id=str(node_id) if node_id else None,
                        arxiv_id=str(arxiv_id) if arxiv_id else None,
                        snippet=snippet,
                        score=ev.get("score"),
                        bibtex_key=bibtex_key,
                        bibtex_entry=bibtex_entry,
                    )
                )

        elif t_name in ("search_arxiv_live", "search_academic_web_arxiv", "search_arxiv"):
            papers = res.get("papers") if isinstance(res.get("papers"), list) else []
            attributions.extend(_extract_arxiv_paper_attributions(papers, seen_keys))

    return attributions
