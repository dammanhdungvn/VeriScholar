"""Deterministic offline/mock-safe follow-up suggestion generator for chat turns."""

from __future__ import annotations

import asyncio
import json
import os
import re
from typing import Any
from uuid import UUID

import structlog

logger = structlog.get_logger("api.services.follow_up_service")

_CITE_TAG_RE = re.compile(r"\[\s*cite\s*:[^\]]*\]", re.IGNORECASE)
_BRACKET_META_RE = re.compile(r"\[[^\]]*\]")
_MARKDOWN_DECOR_RE = re.compile(r"[`*_#>~]+")
_URL_RE = re.compile(r"https?://\S+")
_WHITESPACE_RE = re.compile(r"\s+")
_VIETNAMESE_CHAR_RE = re.compile(
    r"[àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ]",
    re.IGNORECASE,
)
# Match technical terms/proper nouns only at true Unicode word boundaries so
# ASCII prefixes of Vietnamese words (e.g. "truy" in "truy cập") are never sliced.
_TERM_CANDIDATE_RE = re.compile(
    r"(?<![\w\-])(?:[A-Z][A-Za-z0-9\-]{1,24}(?:\s+[A-Z][A-Za-z0-9\-]{1,24}){0,2})(?![\w\-])"
)
_FILE_EXT_RE = re.compile(
    r"\.(?:tex|bib|pdf|cls|sty|png|jpg|jpeg|webp|cpp|py|ts|js|json|log|aux)$",
    re.IGNORECASE,
)

_FUNCTION_WORDS = frozenset(
    {
        "a",
        "all",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "can",
        "do",
        "for",
        "from",
        "has",
        "have",
        "how",
        "in",
        "into",
        "is",
        "it",
        "its",
        "not",
        "of",
        "on",
        "or",
        "our",
        "that",
        "the",
        "their",
        "this",
        "to",
        "was",
        "we",
        "were",
        "what",
        "why",
        "with",
        "you",
        "your",
    }
)

_NOISE_TERMS = frozenset(
    {
        # Generic / meta prompt words
        "about",
        "above",
        "abstract",
        "after",
        "again",
        "against",
        "all",
        "also",
        "another",
        "answer",
        "approach",
        "article",
        "author",
        "authors",
        "based",
        "because",
        "before",
        "between",
        "both",
        "compare",
        "compared",
        "conclusion",
        "context",
        "could",
        "data",
        "detail",
        "details",
        "document",
        "does",
        "draft",
        "during",
        "each",
        "english",
        "error",
        "evidence",
        "explain",
        "figure",
        "file",
        "files",
        "folder",
        "french",
        "from",
        "german",
        "gpu",
        "gpus",
        "graph",
        "have",
        "here",
        "how",
        "images",
        "into",
        "key",
        "layer",
        "layers",
        "line",
        "log",
        "main",
        "method",
        "model",
        "more",
        "most",
        "need",
        "note",
        "notes",
        "other",
        "overview",
        "page",
        "paper",
        "papers",
        "pdf",
        "question",
        "query",
        "rather",
        "reference",
        "references",
        "result",
        "results",
        "resume",
        "scope",
        "search",
        "section",
        "session",
        "should",
        "single",
        "some",
        "source",
        "sources",
        "such",
        "summarize",
        "summary",
        "system",
        "table",
        "than",
        "that",
        "the",
        "their",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "those",
        "through",
        "tool",
        "under",
        "using",
        "very",
        "warning",
        "warnings",
        "what",
        "when",
        "where",
        "which",
        "while",
        "with",
        "workspace",
        "would",
        "you",
        # Internal platform / compiler / LaTeX noise
        "verischolar",
        "clsilatexcompiler",
        "graphagent",
        "graph agent",
        "socratic",
        "co-author",
        "pdflatex",
        "xelatex",
        "lualatex",
        "latex",
        "bibtex",
        "latexmk",
        "overfull",
        "underfull",
        "hbox",
        "vbox",
        "cv",
        # Common Vietnamese sentence starters (unaccented or capitalized)
        "ba",
        "bài",
        "bạn",
        "ben",
        "bên",
        "bốn",
        "các",
        "cach",
        "cách",
        "can",
        "cần",
        "chi",
        "chỉ",
        "chin",
        "chính",
        "cho",
        "chung",
        "của",
        "cung",
        "cũng",
        "cuoi",
        "cuối",
        "day",
        "diem",
        "điểm",
        "do",
        "đó",
        "dung",
        "đúng",
        "giữ",
        "hai",
        "hay",
        "hiện",
        "hoac",
        "hoặc",
        "khac",
        "khác",
        "khi",
        "không",
        "kia",
        "kết",
        "lam",
        "làm",
        "lon",
        "lớn",
        "mình",
        "mô",
        "moi",
        "mới",
        "mot",
        "một",
        "nam",
        "năm",
        "nay",
        "này",
        "nen",
        "nên",
        "nếu",
        "ngoai",
        "ngoài",
        "nhanh",
        "nho",
        "nhỏ",
        "nhu",
        "như",
        "nhung",
        "nhưng",
        "những",
        "noi",
        "nói",
        "phai",
        "phải",
        "phan",
        "phần",
        "phiên",
        "qua",
        "rieng",
        "riêng",
        "sai",
        "sau",
        "so",
        "tác",
        "tam",
        "tám",
        "tang",
        "tăng",
        "thay",
        "theo",
        "thư",
        "tóm",
        "tot",
        "tốt",
        "trong",
        "trên",
        "tu",
        "từ",
        "tuy",
        "van",
        "vẫn",
        "với",
        "xem",
        "xet",
        "xét",
        "xin",
        "đã",
        "đây",
        "để",
        "ở",
    }
)

_ABSTENTION_RE = re.compile(
    r"(?:chưa xác định được|không tìm thấy|không có bằng chứng|không chứa bằng chứng|"
    r"giới hạn ở folder|không thể tìm ngoài|không nằm trong|"
    r"not present in|no matching paper|no relevant|cannot determine|not found in)",
    re.IGNORECASE,
)
_SUMMARY_INTENT_RE = re.compile(
    r"\b(?:summary|summarize|summarise|overview|tl;?dr)\b|tóm tắt|tổng quan",
    re.IGNORECASE,
)
_WRITING_MAINTENANCE_RE = re.compile(
    r"(?:đã xóa|xóa bỏ|biên dịch|compile|overfull|underfull|\\hbox|warning|cảnh báo|"
    r"thư mục|references\.bib|main\.tex|file thừa|dọn dẹp|cleanup)",
    re.IGNORECASE,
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


def _normalize_term(raw_term: str) -> str | None:
    """Normalize a candidate technical phrase and reject noise/fragments."""
    words = raw_term.strip().split()
    while words and words[0].lower() in _FUNCTION_WORDS:
        words.pop(0)
    while words and words[-1].lower() in _FUNCTION_WORDS:
        words.pop()
    if not words:
        return None
    # Reject multi-word title/sentence fragments with function words (e.g. "Attention Is All")
    if len(words) > 1 and any(w.lower() in _FUNCTION_WORDS for w in words):
        return None

    term = " ".join(words)
    lower = term.lower()
    if len(term) < 3 or len(term) > 32:
        return None
    if _FILE_EXT_RE.search(term):
        return None
    if _VIETNAMESE_CHAR_RE.search(term):
        return None
    if lower in _NOISE_TERMS:
        return None
    if all(w.lower() in _NOISE_TERMS for w in words):
        return None
    # Drop bare numeric tokens
    if term.isdigit():
        return None
    return term


_PLAIN_TITLE_WORD_RE = re.compile(r"^[A-Z][a-z]+$")
_SENTENCE_START_BEFORE_RE = re.compile(r"(?:^|[.!?\n:;—–\-]\s*)$")


def _is_sentence_start_only_plain_word(term: str, text: str) -> bool:
    """Reject single plain TitleCase words (e.g., 'Xin', 'Hai') that only appear at sentence starts.

    Real domain terms are CamelCase ('RotatE', 'GraphRAG'), ALL-CAPS ('KG', 'GNN'), hyphenated
    ('Self-Attention'), multi-word ('Layer Normalization'), or appear mid-sentence ('Transformer').
    """
    if not _PLAIN_TITLE_WORD_RE.match(term):
        return False
    occurrences = list(re.finditer(rf"(?<![\w\-]){re.escape(term)}(?![\w\-])", text))
    if not occurrences:
        return True
    for occ in occurrences:
        prefix = text[max(0, occ.start() - 4) : occ.start()]
        if not _SENTENCE_START_BEFORE_RE.search(prefix):
            return False
    return True


def _extract_focus_terms(question: str, answer: str) -> tuple[str | None, str | None]:
    """Extract up to two clean technical domain terms grounded primarily in the answer."""
    # Prioritize answer first so user command words (e.g., "Summary paper") never hijack primary.
    sources = [_clean_text(answer), _clean_text(question)]
    combined_text = "\n".join(s for s in sources if s)
    seen_lower: set[str] = set()
    ranked: list[str] = []

    for text in sources:
        if not text:
            continue
        for match in _TERM_CANDIDATE_RE.finditer(text):
            normalized = _normalize_term(match.group(0))
            if not normalized:
                continue
            if _is_sentence_start_only_plain_word(normalized, combined_text):
                continue
            lower = normalized.lower()
            if lower in seen_lower:
                continue
            seen_lower.add(lower)
            ranked.append(normalized)
            if len(ranked) >= 6:
                break
        if len(ranked) >= 6:
            break

    primary = ranked[0] if ranked else None
    secondary = None
    if primary:
        p_low = primary.lower()
        for cand in ranked[1:]:
            c_low = cand.lower()
            if c_low != p_low and c_low not in p_low and p_low not in c_low:
                secondary = cand
                break
    return (primary, secondary)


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
    """Generate 2-3 concise, genuinely useful follow-up prompts without [Cite:...] markup."""
    clean_q = _clean_text(question)
    clean_a = _clean_text(answer)
    is_vi = bool(_VIETNAMESE_CHAR_RE.search(f"{clean_q} {clean_a}"))
    is_abstention = bool(_ABSTENTION_RE.search(clean_a))
    is_summary_req = bool(_SUMMARY_INTENT_RE.search(clean_q))
    is_writing_maint = workspace_type == "writing" and bool(
        _WRITING_MAINTENANCE_RE.search(f"{clean_q} {clean_a}")
    )
    primary, secondary = _extract_focus_terms(clean_q, clean_a)

    if is_vi:
        if is_abstention:
            if workspace_type == "graph":
                candidates = [
                    "Mở rộng phạm vi tìm kiếm sang toàn bộ thư viện bài báo?",
                    "Liệt kê các bài báo liên quan gần nhất trong kho tài liệu?",
                    "Tìm kiếm các bài báo mới về chủ đề này trên arXiv?",
                ]
            else:
                candidates = [
                    "Các bài báo hiện có đề cập đến khái niệm liên quan nào?",
                    "Tóm tắt các phần có liên quan gần nhất trong tài liệu?",
                    "Đề xuất từ khóa tìm kiếm chính xác hơn cho câu hỏi này?",
                ]
        elif workspace_type == "graph":
            if primary and secondary:
                candidates = [
                    f"Các bài báo nào trong kho mở rộng hoặc cải tiến {primary}?",
                    f"So sánh {primary} và {secondary} về ưu nhược điểm chính?",
                    f"Khoảng trống nghiên cứu nổi bật quanh {primary} là gì?",
                ]
            elif primary:
                candidates = [
                    f"Các bài báo nào trong kho mở rộng hoặc cải tiến {primary}?",
                    f"Lần theo tiến trình phát triển của {primary} qua các bài báo?",
                    f"Khoảng trống nghiên cứu nổi bật quanh {primary} là gì?",
                ]
            else:
                candidates = [
                    "Lần theo tiến trình phát triển chính của chủ đề này qua các bài báo?",
                    "So sánh các phương pháp nổi bật nhất trong mạng lưới tài liệu?",
                    "Những khoảng trống nghiên cứu lớn chưa được giải quyết là gì?",
                ]
        elif workspace_type == "writing":
            if is_writing_maint:
                has_overfull = "overfull" in clean_a.lower() or "hbox" in clean_a.lower()
                candidates = [
                    "Sửa các cảnh báo Overfull \\hbox để căn chỉnh bố cục sạch hơn?"
                    if has_overfull
                    else "Rà soát lại định dạng và bố cục tổng thể của bản thảo?",
                    "Kiểm tra tính nhất quán câu chữ và cấu trúc trình bày trong main.tex?",
                    "Tối ưu các gói lệnh và cấu trúc tệp để bản thảo gọn gàng hơn?",
                ]
            elif primary and secondary:
                candidates = [
                    f"Viết đoạn so sánh {primary} và {secondary} theo văn phong học thuật?",
                    f"Bổ sung lập luận và trích dẫn phù hợp cho phần {primary}?",
                    f"Rà soát tính mạch lạc và ký hiệu toán học quanh {primary}?",
                ]
            elif primary:
                candidates = [
                    f"Mở rộng lập luận và trích dẫn hỗ trợ cho phần {primary}?",
                    f"Rà soát tính mạch lạc và ký hiệu toán học quanh {primary}?",
                    "Kiểm tra lại định dạng bảng biểu và trích dẫn trong bản thảo?",
                ]
            else:
                candidates = [
                    "Rà soát tính mạch lạc và văn phong học thuật của đoạn vừa viết?",
                    "Kiểm tra các luận điểm còn thiếu trích dẫn hỗ trợ?",
                    "Cải thiện định dạng bảng biểu, công thức và bố cục LaTeX?",
                ]
        else:  # reading / notes
            if is_summary_req:
                if primary:
                    candidates = [
                        f"Giải phẫu chi tiết cơ chế hoạt động của {primary}?",
                        "Các kết quả thực nghiệm và so sánh baseline nổi bật là gì?",
                        f"Những giả định và hạn chế chính của {primary} là gì?",
                    ]
                else:
                    candidates = [
                        "Giải phẫu chi tiết kiến trúc và cơ chế cốt lõi của bài báo?",
                        "Các kết quả thực nghiệm và so sánh baseline nổi bật là gì?",
                        "Những giả định và hạn chế chính của phương pháp này là gì?",
                    ]
            elif primary and secondary:
                candidates = [
                    f"Giải thích chi tiết cơ chế và giả định của {primary}?",
                    f"So sánh {primary} với {secondary} về độ phức tạp và hiệu năng?",
                    f"Hạn chế thực nghiệm lớn nhất của {primary} là gì?",
                ]
            elif primary:
                candidates = [
                    f"Giải thích chi tiết cơ chế và công thức cốt lõi của {primary}?",
                    f"Kết quả thực nghiệm và ablation chính của {primary} ra sao?",
                    f"Hạn chế thực nghiệm lớn nhất của {primary} là gì?",
                ]
            else:
                candidates = [
                    "Giải thích chi tiết cơ chế và công thức cốt lõi của phương pháp này?",
                    "Các kết quả thực nghiệm và ablation chính trong bài báo là gì?",
                    "Những giả định và hạn chế lớn nhất của phương pháp này là gì?",
                ]
    else:
        if is_abstention:
            if workspace_type == "graph":
                candidates = [
                    "Broaden the search scope to all papers in the library?",
                    "List the closest related papers currently indexed in the graph?",
                    "Search arXiv for recent papers covering this topic?",
                ]
            else:
                candidates = [
                    "Which related concepts are covered in the current papers?",
                    "Summarize the closest relevant sections in this document?",
                    "Suggest better technical keywords to search for this topic?",
                ]
        elif workspace_type == "graph":
            if primary and secondary:
                candidates = [
                    f"Which connected papers extend or improve upon {primary}?",
                    f"Compare {primary} and {secondary} across the knowledge graph?",
                    f"What open research gaps surround {primary}?",
                ]
            elif primary:
                candidates = [
                    f"Which connected papers extend or improve upon {primary}?",
                    f"Trace the historical evolution of {primary} across these papers?",
                    f"What open research gaps surround {primary}?",
                ]
            else:
                candidates = [
                    "Trace the conceptual evolution of this topic across papers?",
                    "Compare the leading methods connected in this graph?",
                    "What major open research gaps remain unresolved?",
                ]
        elif workspace_type == "writing":
            if is_writing_maint:
                has_overfull = "overfull" in clean_a.lower() or "hbox" in clean_a.lower()
                candidates = [
                    "Fix the Overfull \\hbox warnings to tighten the layout?"
                    if has_overfull
                    else "Review overall formatting and layout consistency in main.tex?",
                    "Check phrasing clarity and section structure across the draft?",
                    "Audit LaTeX packages and references for cleanliness?",
                ]
            elif primary and secondary:
                candidates = [
                    f"Draft a concise paragraph comparing {primary} and {secondary}?",
                    f"Which claims about {primary} still need supporting citations?",
                    f"Tighten the mathematical notation and flow around {primary}?",
                ]
            elif primary:
                candidates = [
                    f"Which claims about {primary} still need supporting citations?",
                    f"Tighten the mathematical notation and flow around {primary}?",
                    "Audit table formatting and citation consistency in the draft?",
                ]
            else:
                candidates = [
                    "Tighten the academic prose and flow of this section?",
                    "Which claims in this draft still need supporting citations?",
                    "Audit table formatting, equations, and LaTeX layout?",
                ]
        else:  # reading / notes
            if is_summary_req:
                if primary:
                    candidates = [
                        f"Walk through the core architecture and mechanics of {primary}?",
                        "What are the main empirical benchmarks and baseline comparisons?",
                        f"What key assumptions and limitations underlie {primary}?",
                    ]
                else:
                    candidates = [
                        "Walk through the core architecture and mathematical details?",
                        "What are the main empirical benchmarks and baseline comparisons?",
                        "What key assumptions and limitations underlie this method?",
                    ]
            elif primary and secondary:
                candidates = [
                    f"What key assumptions or trade-offs underlie {primary}?",
                    f"How does {primary} compare against {secondary} empirically?",
                    f"Walk through the mathematical details behind {primary}?",
                ]
            elif primary:
                candidates = [
                    f"What key assumptions or trade-offs underlie {primary}?",
                    f"Walk through the mathematical details behind {primary}?",
                    f"What are the main ablation results and limitations of {primary}?",
                ]
            else:
                candidates = [
                    "Walk through the core mathematical formulation of this method?",
                    "What are the main empirical results and ablations reported?",
                    "What key assumptions or limitations should we keep in mind?",
                ]

    deduped: list[str] = []
    for item in candidates:
        bounded = _clamp_prompt(item)
        if bounded and bounded not in deduped:
            deduped.append(bounded)
    return deduped[:3]


_FORBIDDEN_FOLLOWUP_SUBSTRINGS = (
    "verischolar",
    "clsilatexcompiler",
    "pdflatex",
    "xelatex",
    "lualatex",
    "hybrid search",
    "pgvector",
)

_WORKSPACE_FOLLOWUP_HINTS = {
    "reading": (
        "The user is reading academic PDF paper(s). Suggest natural next questions to deepen "
        "understanding of the paper's core mechanism, math/architecture, empirical benchmarks, "
        "or limitations."
    ),
    "graph": (
        "The user is exploring a personal research Knowledge Graph across papers. Suggest natural "
        "next questions about connected papers, methodological lineage, cross-paper trade-offs, "
        "or research gaps."
    ),
    "writing": (
        "The user is co-authoring a LaTeX academic document or CV. Suggest practical next editing "
        "actions (improving phrasing/structure, fixing LaTeX layout warnings, strengthening "
        "arguments, or checking citations)."
    ),
    "notes": (
        "The user is studying and synthesizing personal research notes. Suggest natural next study "
        "questions to connect notes, test comprehension, or bridge gaps across papers."
    ),
}


def _sanitize_llm_suggestions(raw_items: Any) -> list[str]:
    """Validate, sanitize, and bound LLM-generated follow-up suggestions."""
    if not isinstance(raw_items, list):
        return []
    cleaned_list: list[str] = []
    seen_lower: set[str] = set()
    for item in raw_items:
        if not isinstance(item, str):
            continue
        bounded = _clamp_prompt(item, max_len=_MAX_SUGGESTION_CHARS)
        if len(bounded) < 8:
            continue
        lower = bounded.lower()
        if any(bad in lower for bad in _FORBIDDEN_FOLLOWUP_SUBSTRINGS):
            continue
        if lower in seen_lower:
            continue
        seen_lower.add(lower)
        cleaned_list.append(bounded)
        if len(cleaned_list) >= 3:
            break
    return cleaned_list


def _extract_response_output_text(response: Any) -> str:
    """Extract text payload from an OpenAI Responses API response object."""
    text = getattr(response, "output_text", None)
    if isinstance(text, str) and text.strip():
        return text.strip()
    output = getattr(response, "output", None)
    if isinstance(output, list):
        parts: list[str] = []
        for item in output:
            content = getattr(item, "content", None)
            if isinstance(content, list):
                for block in content:
                    b_text = getattr(block, "text", None)
                    if isinstance(b_text, str) and b_text.strip():
                        parts.append(b_text.strip())
        if parts:
            return "\n".join(parts)
    return ""


async def generate_follow_up_suggestions(
    question: str,
    answer: str,
    workspace_type: str = "reading",
    *,
    user_id: UUID | str | None = None,
    db: Any | None = None,
    ai_tracing: Any | None = None,
    client: Any | None = None,
    timeout_seconds: float = 8.0,
) -> list[str]:
    """Generate 3 contextual follow-up suggestions via LLM with Langfuse tracing and fast fallback.

    Falls back deterministically to `build_follow_up_suggestions` when running offline, in mock
    mode, under pytest without an injected client, or if the LLM call times out or fails.
    """
    clean_q = _clean_text(question)
    clean_a = _clean_text(answer)
    if not clean_q and not clean_a:
        return build_follow_up_suggestions(question, answer, workspace_type=workspace_type)

    # Avoid real network calls during automated pytest runs unless a mock client is injected
    if client is None and os.environ.get("PYTEST_CURRENT_TEST"):
        return build_follow_up_suggestions(question, answer, workspace_type=workspace_type)

    active_client = client
    if active_client is None:
        try:
            from api.services.openai_client_factory import resolve_user_async_openai_client

            uid = UUID(str(user_id)) if user_id and not isinstance(user_id, UUID) else user_id
            active_client = await resolve_user_async_openai_client(
                db=db,
                user_id=uid if isinstance(uid, UUID) else None,
                timeout=timeout_seconds,
            )
        except Exception as exc:
            logger.debug("followup_client_resolve_failed", error=str(exc))
            active_client = None

    if active_client is None:
        return build_follow_up_suggestions(question, answer, workspace_type=workspace_type)

    from api.core.config import get_openai_dispatch_params
    from api.services.ai_tracing_service import (
        PromptRef,
        extract_openai_usage,
        get_ai_tracing_service,
    )

    tracing = ai_tracing or get_ai_tracing_service()
    model_name = "gpt-6-luna"
    is_vi = bool(_VIETNAMESE_CHAR_RE.search(f"{clean_q} {clean_a}"))
    lang_rule = (
        "Write all 3 suggestions in natural Vietnamese (keeping standard AI/CS technical terms "
        "in English such as Transformer, Attention, LoRA, RAG, BLEU, LaTeX)."
        if is_vi
        else "Write all 3 suggestions in concise academic English."
    )
    ws_hint = _WORKSPACE_FOLLOWUP_HINTS.get(workspace_type, _WORKSPACE_FOLLOWUP_HINTS["reading"])
    system_prompt = (
        "You generate 3 high-value, context-specific follow-up prompts for a scholarly research "
        f"assistant. {ws_hint}\n"
        f"{lang_rule}\n"
        "Strict rules:\n"
        '- Return ONLY valid JSON: {"suggestions": ["...", "...", "..."]}.\n'
        "- Each suggestion MUST be a genuinely helpful next question/action grounded in the "
        "actual topic of the turn, <= 85 characters, ending with '?'.\n"
        "- NEVER include [Cite:...] tags, brackets, markdown, internal platform/tool names "
        "(VeriScholar, CLSILatexCompiler, pdfLaTeX, hybrid search), or nonsensical comparisons.\n"
        "- If the assistant could not find an answer in the current scope, suggest practical "
        "recovery steps (e.g., broadening scope, clarifying terminology, checking related papers)."
    )
    user_payload = (
        f"Workspace: {workspace_type}\n"
        f"User prompt: {clean_q[:400]}\n"
        f"Assistant answer: {clean_a[:1200]}\n"
        "Return the 3 follow-up suggestions as a JSON object."
    )

    dispatch = get_openai_dispatch_params(model_name, reasoning_effort="off")
    create_kwargs: dict[str, Any] = {
        "model": model_name,
        "instructions": system_prompt,
        "input": user_payload,
        "text": {"format": {"type": "json_object"}},
    }
    if "temperature" in dispatch:
        create_kwargs["temperature"] = dispatch["temperature"]

    with tracing.generation(
        name="llm.followups.generate",
        model=model_name,
        prompt_ref=PromptRef.from_text("followups_system", system_prompt),
        input=user_payload,
        metadata={
            "workspace": workspace_type,
            "feature": "follow_up_suggestions",
        },
    ) as gen_span:
        try:
            response = await asyncio.wait_for(
                active_client.responses.create(**create_kwargs),
                timeout=timeout_seconds,
            )
            usage = extract_openai_usage(response)
            if hasattr(gen_span, "set_normalized_usage"):
                gen_span.set_normalized_usage(usage)
            raw_text = _extract_response_output_text(response)
            if hasattr(gen_span, "set_output"):
                gen_span.set_output(raw_text)

            parsed = json.loads(raw_text) if raw_text else {}
            if isinstance(parsed, dict):
                raw_items = (
                    parsed.get("suggestions")
                    or parsed.get("follow_up_suggestions")
                    or parsed.get("questions")
                    or next((v for v in parsed.values() if isinstance(v, list)), [])
                )
            elif isinstance(parsed, list):
                raw_items = parsed
            else:
                raw_items = []
            sanitized = _sanitize_llm_suggestions(raw_items)
            if len(sanitized) >= 2:
                return sanitized[:3]

            if hasattr(gen_span, "mark_fallback"):
                gen_span.mark_fallback(
                    reason="llm_followups_insufficient_valid_items",
                    error_code="FOLLOWUP_PARSE_FALLBACK",
                )
            logger.warning(
                "llm_followups_insufficient_valid_items",
                raw_preview=(raw_text or "")[:200],
            )
        except Exception as exc:
            if hasattr(gen_span, "mark_fallback"):
                gen_span.mark_fallback(
                    reason=f"llm_followups_error: {type(exc).__name__}",
                    error_code="FOLLOWUP_LLM_ERROR",
                )
            logger.warning("llm_followups_generation_fallback", error=str(exc))

    return build_follow_up_suggestions(question, answer, workspace_type=workspace_type)


INLINE_FOLLOWUP_START = "<<<FOLLOW_UPS>>>"
INLINE_FOLLOWUP_END = "<<<END_FOLLOW_UPS>>>"
_INLINE_FOLLOWUP_BLOCK_RE = re.compile(
    r"\s*<<<FOLLOW_UPS>>>(.*?)(?:<<<END_FOLLOW_UPS>>>|$)",
    re.DOTALL,
)

INLINE_FOLLOWUP_PROMPT_INSTRUCTION = (
    "\n\nINLINE FOLLOW-UP SUGGESTIONS (REQUIRED AT VERY END OF RESPONSE):\n"
    "After finishing your complete answer, append a single compact hidden trailer on a new line "
    "containing exactly 3 concise, high-value, context-specific follow-up questions in the exact "
    "same language as your answer (keep standard English AI/CS technical terms when writing in "
    "Vietnamese; each <= 85 characters, ending with '?'; never mention internal tools or "
    "[Cite:...] tags):\n"
    '<<<FOLLOW_UPS>>>["Question 1?", "Question 2?", "Question 3?"]<<<END_FOLLOW_UPS>>>'
)


def _parse_inline_followup_payload(raw_payload: str) -> list[str]:
    """Parse JSON array or object payload inside <<<FOLLOW_UPS>>>...<<<END_FOLLOW_UPS>>>."""
    text = (raw_payload or "").strip()
    if not text:
        return []
    # Strip optional code fences if model wrapped the JSON
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text).strip()
    try:
        parsed = json.loads(text)
    except Exception:
        # Try extracting first JSON array substring
        start_idx = text.find("[")
        end_idx = text.rfind("]")
        if start_idx == -1 or end_idx <= start_idx:
            return []
        try:
            parsed = json.loads(text[start_idx : end_idx + 1])
        except Exception:
            return []
    if isinstance(parsed, dict):
        raw_items = (
            parsed.get("suggestions")
            or parsed.get("follow_up_suggestions")
            or parsed.get("questions")
            or next((v for v in parsed.values() if isinstance(v, list)), [])
        )
    elif isinstance(parsed, list):
        raw_items = parsed
    else:
        raw_items = []
    return _sanitize_llm_suggestions(raw_items)


def strip_inline_follow_ups(text: str) -> tuple[str, list[str]]:
    """Strip any <<<FOLLOW_UPS>>> trailer from completed text and return (clean_text, followups)."""
    if not text or INLINE_FOLLOWUP_START not in text:
        return (text or "", [])
    match = _INLINE_FOLLOWUP_BLOCK_RE.search(text)
    if not match:
        return (text, [])
    follow_ups = _parse_inline_followup_payload(match.group(1))
    clean_text = (text[: match.start()] + text[match.end() :]).rstrip()
    return (clean_text, follow_ups)


class InlineFollowUpStreamFilter:
    """Zero-latency streaming filter that hides <<<FOLLOW_UPS>>>[...]<<<END_FOLLOW_UPS>>>.

    Emits visible deltas immediately unless the trailing bytes could be a partial prefix of
    `<<<FOLLOW_UPS>>>`. Never leaks the hidden trailer into the streamed answer.
    """

    def __init__(self) -> None:
        self._pending: str = ""
        self._in_trailer: bool = False
        self._trailer_buf: str = ""

    def feed(self, delta: str) -> str:
        """Process one streamed token delta and return the visible text safe to emit now."""
        if not delta:
            return ""
        if self._in_trailer:
            self._trailer_buf += delta
            return ""

        combined = self._pending + delta
        self._pending = ""

        marker_idx = combined.find(INLINE_FOLLOWUP_START)
        if marker_idx != -1:
            visible = combined[:marker_idx]
            self._in_trailer = True
            self._trailer_buf = combined[marker_idx + len(INLINE_FOLLOWUP_START) :]
            return visible

        # Hold back only a trailing prefix that could start `<<<FOLLOW_UPS>>>`
        max_prefix = min(len(combined), len(INLINE_FOLLOWUP_START) - 1)
        hold_len = 0
        for length in range(max_prefix, 0, -1):
            if INLINE_FOLLOWUP_START.startswith(combined[-length:]):
                hold_len = length
                break
        if hold_len > 0:
            self._pending = combined[-hold_len:]
            return combined[:-hold_len]
        return combined

    def finalize(self) -> tuple[str, list[str]]:
        """Flush any held non-marker text and return (remaining_visible, extracted_follow_ups)."""
        remaining = ""
        if not self._in_trailer and self._pending:
            remaining = self._pending
            self._pending = ""
        if not self._in_trailer:
            return (remaining, [])
        raw = self._trailer_buf
        end_idx = raw.find(INLINE_FOLLOWUP_END)
        if end_idx != -1:
            raw = raw[:end_idx]
        return (remaining, _parse_inline_followup_payload(raw))


class SpeculativeFollowUpRunner:
    """Runs follow-up generation in parallel mid-stream so `event: done` never stalls.

    - Fires `generate_follow_up_suggestions(...)` in the background once the visible answer
      reaches `min_chars` (default 320 chars) using the pre-resolved OpenAI client (`db=None`
      so it never collides with the main request's `AsyncSession`).
    - When the stream finishes (`resolve_for_done`):
      * If `defer=False` (pytest): awaits synchronously and returns `(suggestions, None)`.
      * If the speculative task already finished: returns `(suggestions, None)` -> 0ms freeze
        AND 0ms chip latency.
      * If still running: returns `([], task)` -> 0ms freeze on `event: done`, caller awaits
        `task` after `event: done` and yields `event: follow_ups`.
      * If never started (short answer < `min_chars`): launches task now and returns `([], task)`.
    """

    def __init__(
        self,
        question: str,
        workspace_type: str,
        *,
        defer: bool,
        user_id: UUID | str | None = None,
        client: Any | None = None,
        ai_tracing: Any | None = None,
        min_chars: int = 140,
    ) -> None:
        self._question = question
        self._workspace_type = workspace_type
        self._defer = defer
        self._user_id = user_id
        self._client = client
        self._ai_tracing = ai_tracing
        self._min_chars = min_chars
        self._accumulated: list[str] = []
        self._accumulated_len: int = 0
        self._task: asyncio.Task[list[str]] | None = None

    def set_client(self, client: Any | None) -> None:
        if client is not None and self._client is None:
            self._client = client

    def feed(self, delta: str) -> None:
        """Record streamed visible text and launch speculative follow-ups once ready."""
        if not delta or not self._defer or self._task is not None:
            return
        self._accumulated.append(delta)
        self._accumulated_len += len(delta)
        if self._accumulated_len >= self._min_chars and self._client is not None:
            snapshot = "".join(self._accumulated)
            self._task = asyncio.create_task(
                generate_follow_up_suggestions(
                    self._question,
                    snapshot,
                    workspace_type=self._workspace_type,
                    user_id=self._user_id,
                    db=None,
                    ai_tracing=self._ai_tracing,
                    client=self._client,
                )
            )

    async def resolve_for_done(
        self,
        final_answer: str,
        *,
        db: Any | None = None,
    ) -> tuple[list[str], asyncio.Task[list[str]] | None]:
        """Return `(immediate_suggestions, pending_task)` without blocking `event: done`."""
        if not self._defer:
            suggestions = await generate_follow_up_suggestions(
                self._question,
                final_answer,
                workspace_type=self._workspace_type,
                user_id=self._user_id,
                db=db if self._client is None else None,
                ai_tracing=self._ai_tracing,
                client=self._client,
            )
            return (suggestions, None)

        if self._task is not None:
            if self._task.done():
                try:
                    done_items = self._task.result()
                    if done_items:
                        return (done_items, None)
                except Exception as exc:
                    logger.warning("speculative_followups_task_failed", error=str(exc))
                return ([], None)
            return ([], self._task)

        self._task = asyncio.create_task(
            generate_follow_up_suggestions(
                self._question,
                final_answer,
                workspace_type=self._workspace_type,
                user_id=self._user_id,
                db=db if self._client is None else None,
                ai_tracing=self._ai_tracing,
                client=self._client,
            )
        )
        return ([], self._task)

    def cancel(self) -> None:
        if self._task is not None and not self._task.done():
            self._task.cancel()
