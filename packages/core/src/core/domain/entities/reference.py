"""Reference domain entity and parsing logic for scientific documents."""

import re
import unicodedata
from typing import Self
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


class ParsedReferenceInfo(BaseModel):
    """Structured fields parsed from a raw reference citation string."""

    title: str | None = Field(
        default=None, description="Extracted academic work title or paper title"
    )
    authors: list[str] = Field(
        default_factory=list,
        description="Extracted list of author names formatted as Surname, Initials",
    )
    year: int | None = Field(default=None, description="Publication year (4-digit integer)")
    arxiv_id: str | None = Field(default=None, description="arXiv identifier e.g. 2404.14219")
    doi: str | None = Field(
        default=None, description="Digital Object Identifier without URL prefix"
    )


class ExtractedReference(BaseModel):
    """Single reference item with index, original raw text, and parsed metadata."""

    ref_index: int
    raw_text: str
    parsed: ParsedReferenceInfo


class ResolvedAcademicReference(BaseModel):
    """Richly resolved academic reference with open-access and citation metadata."""

    ref_index: int
    raw_text: str
    title: str
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    doi: str | None = None
    arxiv_id: str | None = None
    open_access_pdf_url: str | None = None
    abstract: str | None = None
    citation_count: int | None = None
    sources: list[str] = Field(default_factory=list)
    landing_url: str | None = None
    is_ingested: bool = False
    resolved_document_id: UUID | None = None
    is_publicly_validated: bool = Field(
        default=False,
        description=(
            "Whether the resolver returned a canonical DOI or arXiv identity suitable "
            "for public academic graph promotion"
        ),
    )
    access_status: str = Field(
        default="abstract_only",
        description=(
            "Access status ('open_access_pdf', 'paywalled', 'no_public_pdf', or 'abstract_only')"
        ),
    )

    @model_validator(mode="after")
    def _sync_access_status(self) -> Self:
        if self.open_access_pdf_url:
            self.access_status = "open_access_pdf"
        elif self.doi or self.landing_url:
            if self.access_status in ("abstract_only", "unverified"):
                self.access_status = "paywalled"
        elif self.access_status in ("abstract_only", "unverified"):
            self.access_status = "no_public_pdf"
        return self


def has_public_academic_identifier(reference: ResolvedAcademicReference) -> bool:
    """Return whether a resolved reference has a canonical public identifier.

    A title-only deterministic fallback is useful for display but is not strong enough
    to create a durable graph entity. DOI and arXiv identifiers are the minimum
    promotion evidence available in the current schema.
    """
    return bool(reference.doi or reference.arxiv_id)


_ARXIV_PATTERN = re.compile(
    r"(?i)(?:\barxiv(?:\.org/abs/|/abs/|[:\s]+|\s+preprint\s+(?:arxiv:)?|\.)|doi\.org/10\.\d+/arxiv\.|\bCoRR,?\s*abs/)\s*"
    r"([0-9]{4}\.[0-9]{4,5}(?:v[0-9]+)?|[a-z\-]+(?:\.[a-z\-]+)?/[0-9]{7})"
)
_DOI_PATTERN = re.compile(r"\b(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)")
_YEAR_PATTERN = re.compile(r"\b(19\d{2}|20\d{2})\b")


def _pair_authors(tokens: list[str]) -> list[str]:
    """Pair up comma-separated Surname, Initials into unified author entries."""
    paired: list[str] = []
    i = 0
    while i < len(tokens):
        token = tokens[i]
        if i + 1 < len(tokens) and re.match(r"^[A-Z](\.[A-Z])*\.?$", tokens[i + 1]):
            initials = tokens[i + 1] if tokens[i + 1].endswith(".") else f"{tokens[i + 1]}."
            paired.append(f"{token}, {initials}")
            i += 2
        else:
            paired.append(token)
            i += 1
    return paired


def _parse_authors(author_segment: str) -> list[str]:
    """Extract list of authors from a citation author segment."""
    if not author_segment:
        return []
    raw_tokens = [
        a.strip()
        for a in re.split(r",\s*(?:and\s+|&\s*)?|;\s*|\s+and\s+|\s+&\s+", author_segment)
        if a.strip()
    ]
    return _pair_authors(raw_tokens)


_ENTRY_START_RE = re.compile(
    r"^(?:(?:van|von|de|del|di|le|la|den|der)\s+)*"
    r"[A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÖØ-öø-ÿ'’-]+(?:[\s-][A-Za-zÀ-ÖØ-öø-ÿ'’-]+){0,2},\s*"
    r"(?:[A-Z]\.|et\s+al\b|&\b|and\b|[A-Z][a-z]+,)"
)

_VENUE_LOOKAHEAD = (
    r"(?:In\b|Advances\b|Proceedings\b|arXiv|doi|https?|vol\.|pp\.|pages|\(?\b(?:19|20)\d{2}\b)"
    r"|[A-Z][A-Za-z0-9'-]*"
)
_TITLE_REST_PATTERN = re.compile(
    rf"^(.+?)(?:(?<=[?!])\s+(?={_VENUE_LOOKAHEAD})|\.\s+(?={_VENUE_LOOKAHEAD})|\.\s*$|$)"
)

_INLINE_HYPHEN_EXCEPTIONS = {
    "and",
    "or",
    "to",
    "of",
    "in",
    "for",
    "with",
    "based",
    "free",
    "like",
    "wise",
    "level",
    "term",
    "step",
}


def _dehyphenate_broken_hyphen(match: re.Match[str]) -> str:
    right = match.group(2)
    if right.lower() in _INLINE_HYPHEN_EXCEPTIONS:
        return match.group(0)
    return f"{match.group(1)}{right}"


def _extract_title_from_rest(rest: str) -> str:
    """Extract paper title from citation remainder after authors/(year)."""
    stripped = rest.strip()
    m_title = _TITLE_REST_PATTERN.match(stripped)
    if m_title:
        title = m_title.group(1).strip()
    else:
        title = re.split(r"(?<=[?!])\s+|\.\s+", stripped)[0].strip()
    title = re.sub(r",\s*(?:19|20)\d{2}[a-z]?\.?$", "", title).strip()
    title = re.sub(r"\.+$", "", title).strip()
    return title


def _looks_like_complete_entry(buffer: str) -> bool:
    """Return True when accumulated citation text has year + terminal punctuation."""
    tail = buffer.rstrip()
    if not tail:
        return False
    has_year = bool(re.search(r"(?:19|20)\d{2}", tail))
    ends_cleanly = tail.endswith((".", ")", "?", "]", '"', "”")) and not tail.endswith(",")
    not_trailing_conjunction = not re.search(r"\b(?:and|or|in)\s*$", tail, re.IGNORECASE)
    return has_year and ends_cleanly and not_trailing_conjunction


def _split_author_year_entries(block: str) -> list[str]:
    """Split an unnumbered bibliography block into individual Author-Year entries."""
    lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
    if not lines:
        return []

    entries: list[str] = []
    current_lines: list[str] = []
    for line in lines:
        if (
            current_lines
            and _ENTRY_START_RE.match(line)
            and _looks_like_complete_entry(" ".join(current_lines))
        ):
            entries.append("\n".join(current_lines))
            current_lines = [line]
        else:
            current_lines.append(line)

    if current_lines:
        entries.append("\n".join(current_lines))

    return [entry for entry in entries if len(entry) >= 12 and len(entry.split()) >= 2]


def parse_reference_item(raw_item: str, ref_index: int) -> ExtractedReference:
    """Parse a single raw reference string into structured academic fields."""
    # Normalize Unicode ligatures (e.g. ﬁ -> fi, ﬂ -> fl) and strip soft hyphens / line-wrap hyphens
    normalized = (
        unicodedata.normalize("NFKC", raw_item.strip()).replace("\xad", "").replace("\u00ad", "")
    )
    normalized = re.sub(r"([A-Za-z]{2,})-\s*\n\s*([a-z]{2,})", r"\1\2", normalized)
    normalized = re.sub(r"([A-Za-z]{2,})-\s+([a-z]{2,})", _dehyphenate_broken_hyphen, normalized)
    # Clean marker like [1], 1., etc.
    cleaned = re.sub(r"^\s*\[\d+\]\s*", "", normalized)
    cleaned = re.sub(r"^\s*\d+\.\s*", "", cleaned).strip()
    # Normalize whitespace/newlines inside the reference
    cleaned = re.sub(r"\s+", " ", cleaned)

    # Strip PDF running headers / footers at page boundaries
    cleaned = re.sub(r"\s+Reconstructing Context\s+\d+\b", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(
        r"\s*Published as a conference paper at\s+[A-Z]+\s+\d{4}\b",
        "",
        cleaned,
        flags=re.IGNORECASE,
    ).strip()

    # Normalize broken URLs/identifiers caused by PDF line-wrapping
    cleaned = re.sub(r"https?:\s*//\s*", "https://", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"arxiv\.\s*org", "arxiv.org", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"doi\.\s*org", "doi.org", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"https?://doi\.org/https?://doi\.org/", "https://doi.org/", cleaned)

    # 1. Extract DOI
    doi_match = _DOI_PATTERN.search(cleaned)
    doi = doi_match.group(1).rstrip(".") if doi_match else None

    # 2. Extract arXiv ID
    arxiv_match = _ARXIV_PATTERN.search(cleaned)
    arxiv_id = arxiv_match.group(1) if arxiv_match else None

    # 3. Extract Year with priority to academic citation dates (supports (2014a))
    year: int | None = None
    paren_year_match = re.search(
        r"\((?:(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec|\d{1,2})\s+)?((?:19|20)\d{2})[a-z]?\)",
        cleaned,
        re.IGNORECASE,
    )
    if paren_year_match:
        year = int(paren_year_match.group(1))
    else:
        # Standalone year not followed by decimal/digits (avoiding arXiv IDs like 2004.04906)
        year_candidates = re.findall(r"(?<!\d|\/)(?:19|20)\d{2}(?!\.\d|\d)", cleaned)
        year = int(year_candidates[0]) if year_candidates else None

    # 4. Extract Authors and Title using academic citation patterns
    authors: list[str] = []
    title: str | None = None

    # Format 1: Quoted title e.g. "Title." or “Title.”
    quoted_match = re.search(r"\"([^\"]+)\"|“([^”]+)”|`([^`]+)`", cleaned)
    if quoted_match:
        title = (
            (quoted_match.group(1) or quoted_match.group(2) or quoted_match.group(3))
            .strip()
            .rstrip(".")
        )
        author_segment = cleaned[: quoted_match.start()].rstrip(", ")
        authors = _parse_authors(author_segment)

    # Format 3: APA style e.g. "Cho, K., ... (2014a). Title. Venue..."
    # Checked BEFORE colon-separated authors so titles like "ADADELTA: An adaptive..." stay intact.
    if not title:
        apa_match = re.search(
            r"\((?:(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec|\d{1,2})\s+)?(?:19|20)\d{2}[a-z]?\)\.\s+(.+)$",
            cleaned,
            re.IGNORECASE,
        )
        if apa_match:
            author_cand = cleaned[: apa_match.start()].rstrip(", ")
            if ": " not in author_cand:
                authors = _parse_authors(author_cand)
                title = _extract_title_from_rest(apa_match.group(1))

    # Format 2: Colon-separated authors (Springer LNCS, NeurIPS, ICML, arXiv)
    # e.g., "Abdin, M., ..., Zhou, X.: Phi-3 technical report..."
    colon_idx = cleaned.find(": ")
    if not title and colon_idx != -1 and colon_idx < 3000:
        candidate = cleaned[:colon_idx].strip()
        lower_cand = candidate.lower()
        ignored_prefixes = ("arxiv", "doi", "http", "in:", "vol.", "pp.")
        has_author_sep = (
            "," in candidate or " and " in candidate or "&" in candidate or ".ai" in lower_cand
        )
        colon_cand_valid = candidate.endswith(".") or not re.search(
            r"(?<!\bet\s)(?<!\bal)[A-Za-zÀ-ÖØ-öø-ÿ]{2,}\.\s+[A-Z]", candidate
        )
        if (
            not any(p in lower_cand for p in ignored_prefixes)
            and has_author_sep
            and colon_cand_valid
        ):
            authors = _parse_authors(candidate)
            rest = cleaned[colon_idx + 2 :].strip()
            m_title = re.match(
                r"^(.+?)(?:\s*\((?:(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec|\d{1,2})\s+)?(?:19|20)\d{2}\)|\.\s+(?:vol\.|pp\.|In:|https?://|[A-Z][a-z]+)|\s*,\s*https?://)",
                rest,
                re.IGNORECASE,
            )
            if m_title:
                title = m_title.group(1).strip().rstrip(".")
            else:
                title = _extract_title_from_rest(rest)

    # Format 4: Period-separated fallback (never split on middle initials like "Quoc V.")
    if not title:
        m_et_al = re.match(r"^(.+?\bet\s+al\.)\s+([A-Z0-9\"“].+)$", cleaned)
        m_surname_initials = re.match(
            r"^((?:[^.]|\b[A-Z]\.)*?,\s*(?:[A-Z]\.\s*)+)\s+([A-Z0-9\"“].+)$",
            cleaned,
        )
        m_first_middle_last = re.match(
            r"^((?:[^.]|\b[A-Z]\.)*?[A-Za-zÀ-ÖØ-öø-ÿ'’-]{2,}(?:,\s*(?:Jr|Sr|II|III|IV))?\.)\s+([A-Z0-9\"“].+)$",
            cleaned,
        )
        split_match = m_et_al or m_surname_initials or m_first_middle_last
        if split_match:
            author_part = split_match.group(1).strip().rstrip(".")
            rest_part = split_match.group(2).strip()
            authors = _parse_authors(author_part)
            title = _extract_title_from_rest(rest_part)
        else:
            parts = re.split(r"(?<!\b[A-Z])\.\s+", cleaned)
            if len(parts) >= 2:
                authors = _parse_authors(parts[0].strip())
                title = _extract_title_from_rest(parts[1].strip())
            else:
                title = cleaned

    # Post-process title: strip any remaining trailing date in parentheses or comma year
    if title:
        title = re.sub(
            r"\s*\((?:(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec|\d{1,2})\s+)?(?:19|20)\d{2}[a-z]?\)$",
            "",
            title,
            flags=re.IGNORECASE,
        ).strip()
        title = re.sub(r",\s*(?:19|20)\d{2}[a-z]?\.?$", "", title).strip()
        title = re.sub(r"\.+$", "", title).strip()

    parsed_info = ParsedReferenceInfo(
        title=title,
        authors=authors,
        year=year,
        arxiv_id=arxiv_id,
        doi=doi,
    )
    return ExtractedReference(
        ref_index=ref_index,
        raw_text=cleaned,
        parsed=parsed_info,
    )


def extract_references_from_text(references_text: str) -> list[ExtractedReference]:
    """Extract and parse all reference entries from a raw references text block."""
    if not references_text or not references_text.strip():
        return []

    normalized_text = unicodedata.normalize("NFKC", references_text.replace("\r\n", "\n"))

    # Try bracketed numbering anchored to line starts first, then inline fallback
    bracket_line_matches = re.findall(r"(?m)^\s*\[(\d{1,4})\]\s+", normalized_text)
    if bracket_line_matches:
        bracket_blocks = re.findall(
            r"(?ms)^\s*(\[\d{1,4}\]\s*.+?)(?=(?:^\s*\[\d{1,4}\]\s+|\Z))",
            normalized_text,
        )
        return [
            parse_reference_item(block, idx) for idx, block in enumerate(bracket_blocks, start=1)
        ]

    bracket_blocks = re.findall(
        r"(\[\d{1,4}\]\s*.+?)(?=(?:\[\d{1,4}\]|\Z))", normalized_text, re.DOTALL
    )
    if len(bracket_blocks) >= 2:
        return [
            parse_reference_item(block, idx) for idx, block in enumerate(bracket_blocks, start=1)
        ]

    # Try numbered lines: 1. ... 2. ... (require 1-3 digits + dot + space at line start)
    numbered_blocks = re.findall(
        r"(?:^|\n)\s*(\d{1,3})\.\s+(.+?)(?=(?:\n\s*\d{1,3}\.\s+|\Z))",
        normalized_text,
        re.DOTALL,
    )
    if numbered_blocks and int(numbered_blocks[0][0]) <= 5:
        extracted: list[ExtractedReference] = []
        for num_str, block in numbered_blocks:
            idx = int(num_str) if num_str.isdigit() else len(extracted) + 1
            extracted.append(parse_reference_item(block, idx))
        return extracted

    # Split paragraph blocks (\n\n) and also split unnumbered Author-Year citations inside them
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n+", normalized_text) if p.strip()]
    entries: list[str] = []
    for paragraph in paragraphs:
        split_items = _split_author_year_entries(paragraph)
        if split_items:
            entries.extend(split_items)
        elif len(paragraph) >= 12:
            entries.append(paragraph)

    return [parse_reference_item(entry, idx) for idx, entry in enumerate(entries, start=1)]
