"""Pure domain citation parser and multi-tab capacity invariants.

Adheres strictly to Hexagonal Isolation: pure Python standard library only.
"""

from __future__ import annotations

import re
from typing import Any
from uuid import UUID

from core.domain.exceptions import DomainError

MAX_SESSION_DOCUMENTS: int = 5
_SECTION_NUM_PREFIX_RE = re.compile(r"^\d+(?:\.\d+)*\.?\s+")
_CITE_TAG_RE = re.compile(r"\[Cite:(\d+)(?:\\?\|([^\]]+))?\]", re.IGNORECASE)
_MARKER_RE = re.compile(r"\[\[?cite:(\d+)(?:\\?\|[^\]]+)?\]\]?", re.IGNORECASE)


class SessionTabLimitExceededError(DomainError):
    """Raised when session exceeds 5 documents capacity limit."""

    code: str = "MAX_SESSION_DOCUMENTS_REACHED"

    def __init__(
        self,
        message: str = (
            "Phiên đọc chỉ hỗ trợ tối đa 5 bài báo cùng lúc để bảo đảm độ chính xác cao nhất."
        ),
    ) -> None:
        super().__init__(message)
        self.code = "MAX_SESSION_DOCUMENTS_REACHED"


class DocumentAlreadyInSessionError(DomainError):
    """Raised when document already exists in the session tabs."""

    code: str = "REFERENCE_ALREADY_IN_SESSION"

    def __init__(
        self,
        message: str = "Tài liệu này đã tồn tại trong phiên nghiên cứu hiện tại.",
    ) -> None:
        super().__init__(message)
        self.code = "REFERENCE_ALREADY_IN_SESSION"


def validate_session_tab_capacity(current_doc_ids: list[UUID], new_doc_id: UUID) -> None:
    """Validate tab limit and duplicate document invariants for deep reading session.

    Raises:
        DocumentAlreadyInSessionError: If new_doc_id is already in current_doc_ids.
        SessionTabLimitExceededError: If current_doc_ids length is >= MAX_SESSION_DOCUMENTS.
    """
    if new_doc_id in current_doc_ids:
        raise DocumentAlreadyInSessionError()

    if len(current_doc_ids) >= MAX_SESSION_DOCUMENTS:
        raise SessionTabLimitExceededError()


def extract_citation_markers(markdown_text: str) -> list[int]:
    """Extract citation index numbers from [[cite:N]], [Cite:N], and [Cite:N|Label].

    Maintains order of first appearance and eliminates duplicates.
    """
    seen: set[int] = set()
    result: list[int] = []
    for match in _MARKER_RE.finditer(markdown_text):
        idx = int(match.group(1))
        if idx not in seen:
            seen.add(idx)
            result.append(idx)
    return result


def derive_citation_concept_name(item: Any, page_number: int) -> str:
    """Derive a concise citation pill concept name without falling back to paper title."""
    for field in ("concept_name", "section_title"):
        raw_val = item.get(field) if isinstance(item, dict) else getattr(item, field, None)
        if isinstance(raw_val, str):
            cleaned = raw_val.strip()
            if cleaned:
                if len(cleaned) > 28 and _SECTION_NUM_PREFIX_RE.match(cleaned):
                    cleaned = _SECTION_NUM_PREFIX_RE.sub("", cleaned, count=1).strip()
                if cleaned:
                    return cleaned[:40].strip()

    if isinstance(item, dict):
        raw_content = item.get("content") or item.get("text_content") or item.get("snippet") or ""
    else:
        raw_content = (
            getattr(item, "content", "")
            or getattr(item, "text_content", "")
            or getattr(item, "snippet", "")
            or ""
        )
    if isinstance(raw_content, str) and raw_content.strip():
        first_line = raw_content.strip().split("\n")[0].strip("#* ").strip()
        if (
            3 <= len(first_line) <= 50
            and not first_line.endswith((".", ":", ","))
            and not first_line.isdigit()
        ):
            return first_line

    return f"Page {page_number}"


def parse_cite_tags(text: str) -> list[tuple[int, str | None]]:
    """Parse [Cite:N] and [Cite:N|Label] citation markers from assistant text."""
    if not text:
        return []
    results: list[tuple[int, str | None]] = []
    for match in _CITE_TAG_RE.finditer(text):
        idx = int(match.group(1))
        raw_label = match.group(2)
        label = raw_label.strip() if raw_label and raw_label.strip() else None
        results.append((idx, label))
    return results


def enrich_citations_with_semantic_labels(
    answer: str,
    citations: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Return a non-mutating copy of citations enriched with [Cite:N|Label] semantic labels."""
    if not citations:
        return []
    label_by_cid: dict[str, str] = {}
    for idx, raw_label in parse_cite_tags(answer):
        if not raw_label:
            continue
        cleaned = raw_label.strip()[:40].strip()
        if not cleaned:
            continue
        cid = f"cit_{idx}"
        if cid not in label_by_cid:
            label_by_cid[cid] = cleaned

    enriched: list[dict[str, Any]] = []
    for cit in citations:
        item = dict(cit)
        cid = str(item.get("citation_id") or "")
        if cid in label_by_cid:
            item["concept_name"] = label_by_cid[cid]
        enriched.append(item)
    return enriched
