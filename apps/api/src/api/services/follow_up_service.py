"""Deterministic offline/mock-safe follow-up suggestion generator for chat turns."""

from __future__ import annotations

import re

_CITE_TAG_RE = re.compile(r"\[\s*cite\s*:[^\]]*\]", re.IGNORECASE)
_BRACKET_META_RE = re.compile(r"\[[^\]]*\]")
_MARKDOWN_DECOR_RE = re.compile(r"[`*_#>~]+")
_URL_RE = re.compile(r"https?://\S+")
_WHITESPACE_RE = re.compile(r"\s+")
_VIETNAMESE_CHAR_RE = re.compile(
    r"[àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ]",
    re.IGNORECASE,
)
_TERM_CANDIDATE_RE = re.compile(
    r"\b(?:[A-Z][A-Za-z0-9\-]{1,24}(?:\s+[A-Z][A-Za-z0-9\-]{1,24})?|[a-z]{4,20})\b"
)

_STOPWORDS = frozenset(
    {
        "about",
        "above",
        "after",
        "again",
        "against",
        "also",
        "another",
        "answer",
        "because",
        "before",
        "between",
        "both",
        "compared",
        "could",
        "does",
        "during",
        "each",
        "explain",
        "from",
        "have",
        "here",
        "how",
        "into",
        "more",
        "most",
        "other",
        "paper",
        "question",
        "rather",
        "section",
        "should",
        "some",
        "such",
        "than",
        "that",
        "their",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "those",
        "through",
        "under",
        "using",
        "very",
        "what",
        "when",
        "where",
        "which",
        "while",
        "with",
        "would",
    }
)

_MAX_SUGGESTION_CHARS = 90


def _clean_text(raw: str) -> str:
    """Strip [Cite:...] tags, bracketed metadata, URLs, and markdown noise."""
    cleaned = _CITE_TAG_RE.sub(" ", raw or "")
    cleaned = _BRACKET_META_RE.sub(" ", cleaned)
    cleaned = _URL_RE.sub(" ", cleaned)
    cleaned = _MARKDOWN_DECOR_RE.sub(" ", cleaned)
    cleaned = cleaned.replace("[", " ").replace("]", " ")
    return _WHITESPACE_RE.sub(" ", cleaned).strip()


def _extract_focus_terms(question: str, answer: str) -> tuple[str, str]:
    """Extract up to two concise domain terms grounded in question & answer."""
    combined = f"{_clean_text(question)} {_clean_text(answer)}".strip()
    if not combined:
        return ("this method", "the baseline")

    seen_lower: set[str] = set()
    preferred: list[str] = []
    secondary: list[str] = []

    for match in _TERM_CANDIDATE_RE.finditer(combined):
        term = match.group(0).strip()
        lower = term.lower()
        if lower in _STOPWORDS or lower in seen_lower or len(term) < 3:
            continue
        seen_lower.add(lower)
        if any(ch.isupper() for ch in term):
            preferred.append(term)
        else:
            secondary.append(term)

    ranked = preferred + secondary
    primary = ranked[0][:32] if ranked else "this method"
    second = ranked[1][:32] if len(ranked) > 1 else "the baseline"
    return (primary, second)


def _clamp_prompt(text: str, max_len: int = _MAX_SUGGESTION_CHARS) -> str:
    """Ensure prompt is free of citation brackets and fits cleanly within max_len."""
    cleaned = _clean_text(text)
    if len(cleaned) <= max_len:
        return cleaned
    cutoff = cleaned[: max_len - 1].rsplit(" ", 1)[0].rstrip(",;:-")
    if not cutoff:
        cutoff = cleaned[: max_len - 1]
    return f"{cutoff}?" if text.endswith("?") else f"{cutoff}…"


def build_follow_up_suggestions(
    question: str,
    answer: str,
    workspace_type: str = "reading",
) -> list[str]:
    """Generate 2-3 concise, grounded follow-up prompts without [Cite:...] markup."""
    clean_q = _clean_text(question)
    clean_a = _clean_text(answer)
    is_vi = bool(_VIETNAMESE_CHAR_RE.search(f"{clean_q} {clean_a}"))
    primary, secondary = _extract_focus_terms(clean_q, clean_a)

    if is_vi:
        if workspace_type == "graph":
            candidates = [
                f"Các bài báo liên quan nào mở rộng {primary} trong đồ thị?",
                f"So sánh {primary} với {secondary} về hạn chế chính?",
                f"Khoảng trống nghiên cứu quanh {primary} là gì?",
            ]
        elif workspace_type == "writing":
            candidates = [
                f"Viết đoạn so sánh {primary} và {secondary} theo văn phong bài báo?",
                f"Bổ sung lập luận và trích dẫn cho phần {primary}?",
                f"Kiểm tra tính mạch lạc và ký hiệu toán học quanh {primary}?",
            ]
        else:
            candidates = [
                f"Giải thích chi tiết cơ chế và giả định của {primary}?",
                f"So sánh {primary} với {secondary} về độ phức tạp?",
                f"Hạn chế thực nghiệm lớn nhất của {primary} là gì?",
            ]
    else:
        if workspace_type == "graph":
            candidates = [
                f"Which connected papers extend or challenge {primary}?",
                f"Compare {primary} and {secondary} across the knowledge graph?",
                f"What research gaps or bottlenecks surround {primary}?",
            ]
        elif workspace_type == "writing":
            candidates = [
                f"Draft a concise paragraph comparing {primary} and {secondary}?",
                f"Which claims about {primary} still need supporting citations?",
                f"Tighten the mathematical notation and flow around {primary}?",
            ]
        else:
            candidates = [
                f"What key assumptions or trade-offs underlie {primary}?",
                f"How does {primary} compare against {secondary} empirically?",
                f"Walk through the mathematical details behind {primary}?",
            ]

    deduped: list[str] = []
    for item in candidates:
        bounded = _clamp_prompt(item)
        if bounded and bounded not in deduped:
            deduped.append(bounded)
    return deduped[:3]
