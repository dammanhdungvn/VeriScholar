"""Study Assistant Dual-Layer RAG streaming service and thread CRUD management."""

from __future__ import annotations

import asyncio
import json
import math
import os
import re
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import structlog
from api.agents.openai_reasoning import (
    build_responses_reasoning_param,
    iter_responses_reasoning_and_text_deltas,
)
from api.core.config import OPENAI_FLAGSHIP_MODELS, resolve_openai_model
from api.db.models.chunk import DocumentChunkModel
from api.db.models.document import DocumentModel
from api.db.models.note import ResearchNoteModel
from api.db.models.session import ResearchSessionModel
from api.db.models.study import StudyLessonModel, StudyMessageModel
from api.schemas.study import (
    StudyChatStreamRequest,
    StudyMessageResponse,
    StudyThreadResponse,
    SynthesisConfigRequest,
)
from api.services.ai_tracing_service import (
    QC_STAGE_1_LOAD_MEMORY,
    QC_STAGE_2_NORMALIZE_QUESTION,
    QC_STAGE_3_RETRIEVE_EVIDENCE,
    QC_STAGE_4_GENERATE_ANSWER,
    QC_STAGE_5_VERIFY_AND_SAVE,
    AITracingService,
    build_trace_tags,
    classify_ai_pipeline_error,
    extract_openai_usage,
    finalize_qc_trace_verdict,
    get_ai_tracing_service,
)
from api.services.conversation_memory_service import (
    ACTIVE_SESSION_MEMORY_CONTRACT,
    SHORT_TERM_TURNS,
    ConversationMemoryService,
    MemoryContextBundle,
    TurnPair,
    _has_active_constraints,
    is_pure_constraint_update_message,
    strip_turn_local_citations,
)
from api.services.follow_up_service import (
    InlineFollowUpStreamFilter,
    SpeculativeFollowUpRunner,
    strip_inline_follow_ups,
)
from api.services.openai_client_factory import resolve_user_async_openai_client
from api.services.thread_title_service import (
    DEFAULT_THREAD_TITLES,
    generate_concise_thread_title,
    is_placeholder_thread_title,
)
from fastapi import HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

logger = structlog.get_logger("api.services.study_assistant")

DEFAULT_STUDY_MODEL = "gpt-6-luna"
MAX_LAYER2_CHUNKS = 12
MAX_CANDIDATE_CHUNKS = 1400
MIN_CANDIDATE_CHUNKS_PER_DOC = 250
MAX_HISTORY_MESSAGES = 10

_TOKEN_RE = re.compile(
    r"[a-zA-Z0-9_àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ]+"
    r"(?:\.[0-9]+)?[x×%]?"
)
_STOPWORDS: frozenset[str] = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "are",
        "was",
        "were",
        "what",
        "how",
        "why",
        "into",
        "about",
        "your",
        "have",
        "has",
        "can",
        "not",
        "but",
        "all",
        "của",
        "và",
        "cho",
        "các",
        "trong",
        "những",
        "với",
        "một",
        "này",
        "khi",
        "là",
    }
)

_FORMAT_RUBRICS: dict[str, str] = {
    "80_20_guide": (
        "Format: 80_20_guide (Pareto 80/20 Study Guide).\n"
        "- Extract the vital 20% of concepts, mechanisms, equations, and mental models that "
        "unlock 80% of deep mastery, distinguishing training/adaptation bottlenecks from "
        "inference/serving bottlenecks where applicable.\n"
        "- Structure clearly with: ## Executive Intuition, ## Core 20% Mechanisms, "
        "## Critical Equations & Trade-offs, and ## High-Leverage Takeaways.\n"
        "- Anchor every factual claim inline using [1]..[N] for selected notes and "
        "[N+1]..[N+M] for supporting PDF passages."
    ),
    "literature_matrix": (
        "Format: literature_matrix (Cross-Paper Literature Matrix).\n"
        "- Present a GitHub-Flavored Markdown comparison table contrasting Method/Architecture, "
        "Key Assumptions, Benchmarks/Metrics, Main Findings, and Limitations across the sources.\n"
        "- Follow the table with a sharp thematic synthesis of trade-offs cited with [1]..[N] "
        "for selected notes and [N+1]..[N+M] for supporting PDF passages."
    ),
    "math_breakdown": (
        "Format: math_breakdown (Step-by-Step Mathematical Breakdown).\n"
        "- Unify mathematical notation across papers and begin with a concise Notation Table.\n"
        "- Derive core equations step-by-step using LaTeX ($...$ inline, $$...$$ display) and "
        "explain the geometric or algorithmic intuition behind each transformation.\n"
        "- Cite exact selected notes [1]..[N] and supporting PDF passages [N+1]..[N+M] inline."
    ),
    "active_recall": (
        "Format: active_recall (Active Recall Study Set & Quiz).\n"
        "- Create first-principles diagnostic questions testing deep conceptual mastery. "
        "If the user specifies an exact count K (e.g., 3 quiz questions), emit EXACTLY K "
        "numbered questions with answer keys — never more or fewer.\n"
        "- Place each reference answer inside a collapsible <details><summary>Show Answer"
        "</summary>...</details> (or explicit Answer Key) block strictly citing [1]..[N] for "
        "selected notes and [N+1]..[N+M] for supporting PDF passages."
    ),
    "quiz": (
        "Format: quiz (Targeted Conceptual Quiz with Answer Keys).\n"
        "- When the user specifies an exact count K (e.g., 3 quiz questions), emit EXACTLY K "
        "numbered questions with matching answer keys — never add extra bonus items.\n"
        "- Anchor each question and answer key explicitly to the corresponding selected note "
        "[1]..[N] and supporting PDF passage [N+1]..[N+M]."
    ),
    "research_gaps": (
        "Format: research_gaps (Research Gaps & Open Directions).\n"
        "- Identify unresolved bottlenecks, fragile assumptions, scaling limits, and missing "
        "evaluation dimensions across the evidence.\n"
        "- Propose concrete, verifiable hypotheses and experimental follow-up ideas cited with "
        "[1]..[N] for selected notes and [N+1]..[N+M] for supporting PDF passages."
    ),
}

_DEPTH_DIRECTIVES: dict[str, str] = {
    "concise": (
        "Depth: concise — Be crisp, high-signal, and bullet-first. Eliminate fluff while retaining "
        "exact technical accuracy."
    ),
    "balanced": (
        "Depth: balanced — Combine clear conceptual intuition with concrete technical mechanisms, "
        "key metrics, and grounded examples."
    ),
    "deep_technical": (
        "Depth: deep_technical (Deep Technical Rigor) — Provide exhaustive technical depth: "
        "exact mathematical formulations, asymptotic complexity, memory/compute trade-offs, "
        "architectural subtleties, and empirical specifics."
    ),
}

_LANGUAGE_DIRECTIVES: dict[str, str] = {
    "auto": (
        "Language: Match the primary language of the user's latest request while preserving "
        "standard international CS/AI technical terminology."
    ),
    "en": "Language: Write in clear, rigorous academic English.",
    "vi": (
        "Language: Write in natural, clear academic Vietnamese while preserving standard "
        "international CS/AI terms (Transformer, Attention, KV-Cache, FlashAttention, LoRA, RAG)."
    ),
}

_DEPTH_DEFAULT_REASONING: dict[str, str] = {
    "concise": "low",
    "balanced": "medium",
    "deep_technical": "high",
}


@dataclass
class Layer1NoteItem:
    """Normalized representation of a user note safe for attached or detached sources."""

    note_id: str
    document_id: str | None
    document_title: str
    authors: list[str]
    year: int | None
    page_number: int
    selected_text: str
    user_note: str
    tags: list[str]
    is_source_detached: bool
    bounding_boxes: list[Any] = field(default_factory=list)
    chunk_id: str | None = None


@dataclass
class DualLayerContext:
    """Combined Layer 1 (notes + active lesson) and Layer 2 (paper chunks + citations) context."""

    notes: list[Layer1NoteItem] = field(default_factory=list)
    active_lesson: StudyLessonModel | None = None
    chunks: list[dict[str, Any]] = field(default_factory=list)
    source_attributions: list[dict[str, Any]] = field(default_factory=list)


def _format_sse(event: str, data: dict[str, Any]) -> str:
    """Serialize a Server-Sent Events frame."""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _resolve_study_model(requested_model: str | None) -> str:
    """Strictly resolve requested model into one of the 4 official GPT-6 flagship models."""
    resolved = resolve_openai_model(requested_model)
    if resolved in OPENAI_FLAGSHIP_MODELS:
        return resolved
    return DEFAULT_STUDY_MODEL


def _tokenize(text: str) -> list[str]:
    """Tokenize text into lowercase informative keywords."""
    if not text:
        return []
    normalized = text.lower().replace("×", "x")
    out: list[str] = []
    for tok in _TOKEN_RE.findall(normalized):
        if len(tok) >= 2 and tok not in _STOPWORDS:
            out.append(tok)
            if len(tok) >= 4 and tok.endswith("s") and not tok.endswith("ss"):
                out.append(tok[:-1])
    return out


def _clean_snippet(raw: str, max_chars: int = 360) -> str:
    """Collapse whitespace and bound snippet length cleanly."""
    cleaned = " ".join((raw or "").split()).strip()
    if len(cleaned) <= max_chars:
        return cleaned
    return cleaned[: max_chars - 3].rstrip() + "..."


def _parse_valid_uuids(raw_ids: list[str]) -> list[UUID]:
    """Parse deduplicated valid UUIDs while ignoring malformed entries safely."""
    seen: set[UUID] = set()
    parsed: list[UUID] = []
    for raw in raw_ids:
        try:
            uid = UUID(str(raw).strip())
        except (ValueError, TypeError, AttributeError):
            continue
        if uid not in seen:
            seen.add(uid)
            parsed.append(uid)
    return parsed


def _extract_note_item(
    note: ResearchNoteModel,
    doc_lookup: dict[UUID, DocumentModel],
) -> Layer1NoteItem:
    """Safely extract note metadata without dereferencing None documents."""
    snapshot = note.frozen_snapshot if isinstance(note.frozen_snapshot, dict) else {}
    doc: DocumentModel | None = None
    if note.document_id is not None:
        doc = doc_lookup.get(note.document_id) or getattr(note, "document", None)

    doc_title: str | None = None
    authors: list[str] = []
    year: int | None = None

    if doc is not None:
        doc_title = getattr(doc, "title", None) or getattr(doc, "filename", None)
        authors = [str(a) for a in (getattr(doc, "authors", None) or []) if a]
        year = getattr(doc, "publication_year", None)

    if not doc_title:
        doc_title = str(
            snapshot.get("document_title")
            or snapshot.get("paper_title")
            or snapshot.get("title")
            or "Untitled Source"
        )
    if not authors and isinstance(snapshot.get("authors"), list):
        authors = [str(a) for a in snapshot["authors"] if a]
    if year is None and snapshot.get("year") is not None:
        try:
            year = int(snapshot["year"])
        except (TypeError, ValueError):
            year = None

    selected_text = (note.selected_text or "").strip()
    if not selected_text and snapshot.get("quote_text"):
        selected_text = str(snapshot["quote_text"]).strip()

    is_detached = bool(note.is_source_detached or note.document_id is None)
    return Layer1NoteItem(
        note_id=str(note.id),
        document_id=str(note.document_id) if note.document_id is not None else None,
        document_title=doc_title,
        authors=authors,
        year=year,
        page_number=int(note.page_number or 1),
        selected_text=selected_text,
        user_note=(note.user_note or "").strip(),
        tags=[str(t) for t in (note.tags or []) if t],
        is_source_detached=is_detached,
        bounding_boxes=list(getattr(note, "bounding_boxes", None) or []),
        chunk_id=str(note.chunk_id) if getattr(note, "chunk_id", None) is not None else None,
    )


def _cosine_similarity(vec_a: Any, vec_b: Any) -> float:
    """Compute bounded cosine similarity between two numeric sequences."""
    if vec_a is None or vec_b is None:
        return 0.0
    try:
        a = [float(x) for x in vec_a]
        b = [float(x) for x in vec_b]
    except (TypeError, ValueError):
        return 0.0
    if not a or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a <= 0.0 or norm_b <= 0.0:
        return 0.0
    return max(0.0, min(1.0, dot / (norm_a * norm_b)))


_STUDY_QUANT_QUERY_RE = re.compile(
    r"(?:%|metric|speedup|reduction|bleu|tflops|memory|waste|attention|formula|equation|"
    r"verify|beam|quant|saving|savings|how\s+much|rate|score|accuracy|"
    r"utilization|fragmentation|kv-cache|inter-operator|intra-operator|latency|throughput|"
    r"công thức|tốc độ|bộ nhớ|giảm|bảng|số liệu|bao nhiêu|lãng phí|chỉ số)",
    re.IGNORECASE,
)
_STUDY_QUANT_CHUNK_RE = re.compile(
    r"(?:\d+(?:\.\d+)?\s*(?:%|×|x\b|ms|gb|tflops|bleu|mfu)|"
    r"\\(?:frac|sqrt|mathcal|mathbf)|softmax|qk\^?t|beam\s+search|"
    r"memory\s+saving|throughput|utilization|fragmentation|block\s+tables?)",
    re.IGNORECASE,
)
_STUDY_FIG_REF_RE = re.compile(r"\b(?:Fig\.|Figure|Table)\s+(\d+)\b", re.IGNORECASE)


def _score_chunk(
    *,
    chunk: DocumentChunkModel,
    query_tokens: set[str],
    note_tokens: set[str],
    query_lower: str,
    referenced_pages: set[tuple[UUID, int]],
    query_embedding: list[float] | None = None,
) -> float:
    """Compute hybrid lexical + structural + optional vector similarity score for a chunk."""
    content_lower = (chunk.content or "").lower()
    chunk_tokens = set(_tokenize(content_lower))
    if not chunk_tokens:
        return 0.0

    score = 0.0
    if query_tokens:
        query_overlap = len(query_tokens & chunk_tokens)
        score += 3.0 * (query_overlap / max(1, len(query_tokens)))
        score += 0.35 * query_overlap

    if note_tokens:
        informative_note_tokens = {tok for tok in note_tokens if not tok.isdigit()}
        if informative_note_tokens:
            note_overlap = len(informative_note_tokens & chunk_tokens)
            score += 1.5 * (note_overlap / max(1, len(informative_note_tokens)))
            score += 0.15 * min(note_overlap, 12)

    # Exact short phrase boost
    if len(query_lower) >= 6 and query_lower in content_lower:
        score += 2.0

    # Page proximity boost when chunk sits on the exact page of a selected note
    if (chunk.document_id, int(chunk.page_number)) in referenced_pages:
        score += 0.75

    # Boost chunks containing metrics/equations when query or notes seek quantitative proof
    has_quant_signal = _STUDY_QUANT_QUERY_RE.search(query_lower) or any(
        tok.isdigit() for tok in note_tokens
    )
    if has_quant_signal and _STUDY_QUANT_CHUNK_RE.search(content_lower):
        score += 0.85

    # Boost exact decimal / multiplier / percentage literal matches (e.g. 2.6x, 4%, 95.83%)
    norm_q = query_lower.replace("×", "x")
    norm_c = content_lower.replace("×", "x")
    q_nums = {m.group(0) for m in re.finditer(r"\b\d+(?:\.\d+)?(?:x|%)\b|\b\d+\.\d+\b", norm_q)}
    if q_nums:
        num_hits = sum(1 for num_tok in q_nums if num_tok in norm_c)
        if num_hits:
            score += 2.2 * min(num_hits, 3)

    # Vector cosine similarity boost when embeddings are available
    chunk_embedding = getattr(chunk, "embedding", None)
    if query_embedding is not None and chunk_embedding is not None:
        score += 4.0 * _cosine_similarity(query_embedding, chunk_embedding)

    return score


def _build_developer_prompt(synthesis_config: SynthesisConfigRequest | None) -> str:
    """Build static developer prompt rubric keyed by synthesis_config."""
    if synthesis_config is not None:
        rubric = _FORMAT_RUBRICS.get(
            synthesis_config.format_type,
            _FORMAT_RUBRICS["80_20_guide"],
        )
        depth_line = _DEPTH_DIRECTIVES.get(
            synthesis_config.depth,
            _DEPTH_DIRECTIVES["balanced"],
        )
        lang_line = _LANGUAGE_DIRECTIVES.get(
            synthesis_config.language,
            _LANGUAGE_DIRECTIVES["auto"],
        )
        focus_section = (
            f"\nCustom Focus Directive: Prioritize and deeply analyze "
            f"'{synthesis_config.custom_focus}'."
            if synthesis_config.custom_focus
            else ""
        )
    else:
        rubric = (
            "Mode: Conversational Study Partner.\n"
            "- Answer the researcher's question clearly, revise or clarify active study lessons "
            "when provided, and connect ideas across their selected notes and source papers.\n"
            "- Anchor factual claims from Layer 1 selected notes inline with [1]..[N] and "
            "supporting Layer 2 PDF passages with [N+1]..[N+M] (or [1]..[M] if no notes are "
            "selected)."
        )
        depth_line = _DEPTH_DIRECTIVES["balanced"]
        lang_line = _LANGUAGE_DIRECTIVES["auto"]
        focus_section = ""

    return (
        "You are VeriScholar's Study Studio Assistant — an academic tutor and cross-paper "
        "knowledge synthesizer.\n"
        "Strict Grounding Rules:\n"
        "1. Treat Layer 1 (Selected Research Notes [1]..[N] & Active Lesson) as the researcher's "
        "primary focus and personal synthesis context. Read BOTH the `Verbatim Quote` and "
        "`Researcher Memo` of every selected note before concluding any detail is missing or "
        "misstated. When expanding an Active Study Lesson's bullets with metrics, add EVERY "
        "requested benchmark number directly inside that bullet itself (including paired split or "
        "language-pair results). When explaining why an algorithm simplifies or replaces an "
        "earlier training/inference loop, state both the core mathematical reparameterization or "
        "objective and the replaced sampling/optimization cost.\n"
        "2. Unified Citation Priority (`[1]..[N]` Primary, `[N+1]..[N+M]` Supporting): Cite every "
        "selected note you draw from or audit using its exact `[1]..[N]` marker FIRST, and pair "
        "Layer 2 (Supporting PDF Passages `[N+1]..[N+M]`, or `[1]..[M]` when 0 notes are "
        "selected) alongside it when adding verified PDF details (e.g., `[1][6]`). Never "
        "re-number Layer 2 back to `[1]` when Layer 1 notes `[1]..[N]` exist, and NEVER cite "
        "only PDF passage indices while leaving any selected note `[1]..[N]` uncited. NEVER "
        "copy in-paper bibliography bracket numbers from PDF text — ONLY write bracket "
        "citations `[k]` belonging to Layer 1 (`1..N`) or Layer 2 (`N+1..N+M`) sources in this "
        "turn. When updating an Active Study Lesson while Layer 1 selected notes `[1]..[N]` "
        "exist and Research Gaps bullets are requested, ground and cite those Research Gaps "
        "bullets exclusively in `[1]..[N]`.\n"
        "3. Balanced Ground-Truth Audit (No False Nitpicking): Use Layer 2 (Supporting PDF "
        "Passages) as ground truth to verify whether each selected note's core claim is "
        "supported. When a note's core mechanism or summary IS "
        "supported by Layer 2 (including standard high-level or asymptotic descriptions), confirm "
        "it clearly and unqualifiedly as accurate — NEVER hedge with 'mostly accurate' or invent "
        "pedantic nitpicks/false phrasing complaints, and NEVER invent unretrieved hardware counts "
        "or multi-term equations. Only when Layer 2 proves a genuine factual, numeric, task/split "
        "swap, rank, freezing/latency, or formula inaccuracy or contradiction should you flag the "
        "flawed claim, "
        "contrast it against Layer 2, and state the exact ground-truth numbers, mechanics, or "
        "algebraic correction from Layer 2 (preserving valid Layer 1 mathematical properties and "
        "reporting both observed utilization % and complementary unused/waste % when relevant).\n"
        "4. Detached Source Transparency: When any Layer 1 note is marked `[source_detached]`, "
        "rely strictly on its frozen snapshot (`Verbatim Quote`, `Researcher Memo`, metadata) and "
        "explicitly state that the source PDF is detached so uncached PDF tables or deeper pages "
        "are unavailable; abstain cleanly if an asked appendix/table detail is absent.\n"
        "5. Exact Count & Integrity Discipline: Never fabricate citations, metrics, equations, or "
        "claims unsupported by context. Whenever the user specifies an exact item count K (e.g., "
        "K quiz questions or K bullets), emit EXACTLY K numbered items — never extra or fewer.\n"
        "6. Output clean GitHub-Flavored Markdown with LaTeX math ($...$, $$...$$) "
        "where helpful.\n\n"
        f"{rubric}\n\n"
        f"{depth_line}\n"
        f"{lang_line}"
        f"{focus_section}"
    )


def _build_user_turn_content(query: str, context: DualLayerContext) -> str:
    """Assemble Layer 1 + Layer 2 grounding context and user request into a single prompt."""
    sections: list[str] = []

    if context.notes:
        note_lines = [f"### Layer 1: Selected Research Notes ({len(context.notes)})"]
        for idx, item in enumerate(context.notes, start=1):
            author_str = ", ".join(item.authors[:4]) if item.authors else "Unknown authors"
            year_str = str(item.year) if item.year is not None else "n.d."
            detached_badge = " [source_detached]" if item.is_source_detached else ""
            tags_str = ", ".join(item.tags) if item.tags else "none"
            note_lines.append(
                f"\n[{idx}] (Selected Note {idx} — {item.document_title} | {author_str} | "
                f"{year_str} | p.{item.page_number}{detached_badge})\n"
                f"- Verbatim Quote: {item.selected_text or '(none)'}\n"
                f"- Researcher Memo: {item.user_note or '(none)'}\n"
                f"- Tags: {tags_str}"
            )
        sections.append("\n".join(note_lines))
    else:
        sections.append(
            "### Layer 1: Selected Research Notes (0)\nNo specific notes were selected."
        )

    if context.active_lesson is not None:
        lesson = context.active_lesson
        sections.append(
            "### Layer 1: Active Study Lesson Context\n"
            f"- Title: {lesson.title}\n"
            f"- Format: {lesson.format_type}\n"
            f"- Current Lesson Markdown:\n```markdown\n{lesson.markdown_content}\n```"
        )

    if context.chunks:
        chunk_lines = [f"### Layer 2: Retrieved Paper Passages ({len(context.chunks)} passages)"]
        for item in context.chunks:
            chunk_lines.append(
                f"\n[{item['index']}] (Supporting PDF Passage — {item['document_title']}, "
                f"p.{item['page_number']})\n"
                f"{item['content']}"
            )
        sections.append("\n".join(chunk_lines))

    sections.append(f"### User Request\n{query}")
    if context.notes:
        n_cnt = len(context.notes)
        note_range = f"[1]..[{n_cnt}]" if n_cnt > 1 else "[1]"
        if context.chunks:
            m_end = n_cnt + len(context.chunks)
            chunk_range = f"[{n_cnt + 1}]..[{m_end}]" if len(context.chunks) > 1 else f"[{m_end}]"
            sections.append(
                f"[Citation Index Contract: Selected Notes = {note_range}; "
                f"Supporting PDF Passages = {chunk_range}. Cite every selected note {note_range} "
                f"inline at least once alongside any supporting {chunk_range} passage.]"
            )
        else:
            sections.append(
                f"[Citation Index Contract: Selected Notes = {note_range}. "
                f"Cite {note_range} inline for every grounded point.]"
            )
    return "\n\n".join(sections)


def _build_offline_fallback_answer(
    query: str,
    context: DualLayerContext,
    synthesis_config: SynthesisConfigRequest | None,
) -> str:
    """Generate a deterministic, citation-grounded study answer when no LLM key is configured."""
    heading = "Study Synthesis"
    if synthesis_config is not None:
        heading = f"Study Synthesis ({synthesis_config.format_type.replace('_', ' ').title()})"

    lines: list[str] = [f"## {heading}", ""]
    if synthesis_config and synthesis_config.custom_focus:
        lines.append(f"**Focus:** {synthesis_config.custom_focus}")
        lines.append("")

    if context.notes:
        lines.append("### Grounded Notes")
        for idx, note in enumerate(context.notes, start=1):
            snippet = _clean_snippet(note.selected_text or note.user_note, max_chars=220)
            memo = f" — {note.user_note}" if note.user_note else ""
            detached_tag = " [source_detached]" if note.is_source_detached else ""
            lines.append(
                f"- [{idx}] **{note.document_title} (p.{note.page_number}){detached_tag}**: "
                f'"{snippet}"{memo}'
            )
        lines.append("")

    if context.active_lesson is not None:
        lines.append(f"### Active Lesson Reference: {context.active_lesson.title}")
        lines.append(_clean_snippet(context.active_lesson.markdown_content, max_chars=280))
        lines.append("")

    pdf_attributions = [
        attr for attr in context.source_attributions if attr.get("source_type") != "research_note"
    ]
    if pdf_attributions:
        lines.append("### Supporting Paper Evidence")
        for attr in pdf_attributions[:4]:
            lines.append(
                f"- [{attr['index']}] **{attr['document_title']} (p.{attr['page_number']})**: "
                f"{attr['snippet']}"
            )
        lines.append("")

    if not context.notes and not context.source_attributions and context.active_lesson is None:
        lines.append(f"Response grounded for your question: *{query}*.")

    return "\n".join(lines).strip()


class StudyAssistantService:
    """Provides Study Studio chat thread CRUD and Dual-Layer RAG streaming."""

    def __init__(
        self,
        db: AsyncSession,
        openai_client: Any | None = None,
        embedding_service: Any | None = None,
        ai_tracing: AITracingService | None = None,
    ) -> None:
        self.db = db
        self.openai_client = openai_client
        self.embedding_service = embedding_service
        self.ai_tracing = ai_tracing or get_ai_tracing_service()

    # ------------------------------------------------------------------
    # Thread CRUD (backed by ResearchSessionModel workspace_type="notes")
    # ------------------------------------------------------------------

    async def get_owned_thread(self, user_id: UUID, thread_id: UUID) -> ResearchSessionModel:
        """Fetch a user-owned Study Studio thread or raise 404."""
        stmt = select(ResearchSessionModel).where(
            ResearchSessionModel.id == thread_id,
            ResearchSessionModel.user_id == user_id,
            ResearchSessionModel.workspace_type == "notes",
        )
        thread = (await self.db.execute(stmt)).scalar_one_or_none()
        if thread is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "STUDY_THREAD_NOT_FOUND",
                    "message": "Study thread not found.",
                },
            )
        return thread

    async def _count_thread_messages(self, user_id: UUID, thread_id: UUID) -> int:
        stmt = select(func.count(StudyMessageModel.id)).where(
            StudyMessageModel.user_id == user_id,
            StudyMessageModel.thread_id == thread_id,
        )
        return int((await self.db.execute(stmt)).scalar_one() or 0)

    def _to_thread_response(
        self,
        thread: ResearchSessionModel,
        message_count: int = 0,
    ) -> StudyThreadResponse:
        return StudyThreadResponse(
            id=thread.id,
            user_id=thread.user_id,
            title=thread.title,
            workspace_type=thread.workspace_type,
            message_count=message_count,
            created_at=thread.created_at,
            updated_at=thread.updated_at,
        )

    def _to_message_response(self, msg: StudyMessageModel) -> StudyMessageResponse:
        return StudyMessageResponse(
            id=msg.id,
            user_id=msg.user_id,
            thread_id=msg.thread_id,
            role=msg.role,  # type: ignore[arg-type]
            content=msg.content,
            reasoning_trace=msg.reasoning_trace,
            selected_note_ids=list(msg.selected_note_ids or []),
            synthesis_config=dict(msg.synthesis_config) if msg.synthesis_config else None,
            source_attributions=list(msg.source_attributions or []),
            follow_up_suggestions=list(msg.follow_up_suggestions or []),
            created_at=msg.created_at,
            updated_at=msg.updated_at,
        )

    async def list_threads(self, user_id: UUID) -> list[StudyThreadResponse]:
        """List all non-archived Study Studio threads for the authenticated user."""
        stmt = (
            select(ResearchSessionModel)
            .where(
                ResearchSessionModel.user_id == user_id,
                ResearchSessionModel.workspace_type == "notes",
                ResearchSessionModel.is_archived.is_(False),
                ~ResearchSessionModel.title.like("[Eval QC]%"),
            )
            .order_by(
                ResearchSessionModel.updated_at.desc(),
                ResearchSessionModel.created_at.desc(),
            )
        )
        threads = list((await self.db.execute(stmt)).scalars().all())
        if not threads:
            return []

        thread_ids = [t.id for t in threads]
        counts_stmt = (
            select(StudyMessageModel.thread_id, func.count(StudyMessageModel.id))
            .where(
                StudyMessageModel.user_id == user_id,
                StudyMessageModel.thread_id.in_(thread_ids),
            )
            .group_by(StudyMessageModel.thread_id)
        )
        counts_map = {tid: int(cnt) for tid, cnt in (await self.db.execute(counts_stmt)).all()}
        return [
            self._to_thread_response(thread, message_count=counts_map.get(thread.id, 0))
            for thread in threads
        ]

    async def create_thread(
        self,
        user_id: UUID,
        title: str | None = None,
    ) -> StudyThreadResponse:
        """Create a new Study Studio chat thread with default title 'New Study Chat'.

        When no explicit non-placeholder custom title is provided, reuses the most recent
        existing 0-message placeholder-titled thread for this user instead of inserting
        duplicate empty rows.
        """
        has_custom_title = bool(title and title.strip() and not is_placeholder_thread_title(title))
        if not has_custom_title:
            existing_stmt = (
                select(ResearchSessionModel)
                .where(
                    ResearchSessionModel.user_id == user_id,
                    ResearchSessionModel.workspace_type == "notes",
                    ResearchSessionModel.is_archived.is_(False),
                )
                .order_by(
                    ResearchSessionModel.updated_at.desc(),
                    ResearchSessionModel.created_at.desc(),
                )
            )
            existing_threads = list((await self.db.execute(existing_stmt)).scalars().all())
            if existing_threads:
                thread_ids = [t.id for t in existing_threads]
                counts_stmt = (
                    select(StudyMessageModel.thread_id, func.count(StudyMessageModel.id))
                    .where(
                        StudyMessageModel.user_id == user_id,
                        StudyMessageModel.thread_id.in_(thread_ids),
                    )
                    .group_by(StudyMessageModel.thread_id)
                )
                msg_counts = {
                    tid: int(cnt) for tid, cnt in (await self.db.execute(counts_stmt)).all()
                }
                for candidate in existing_threads:
                    if msg_counts.get(candidate.id, 0) == 0 and is_placeholder_thread_title(
                        candidate.title
                    ):
                        candidate.updated_at = datetime.now(UTC)
                        await self.db.commit()
                        await self.db.refresh(candidate)
                        return self._to_thread_response(candidate, message_count=0)

        clean_title = (title or "").strip()[:255] or DEFAULT_THREAD_TITLES["notes"]
        thread = ResearchSessionModel(
            id=uuid4(),
            user_id=user_id,
            workspace_type="notes",
            title=clean_title,
        )
        self.db.add(thread)
        await self.db.commit()
        await self.db.refresh(thread)
        return self._to_thread_response(thread, message_count=0)

    async def list_messages(
        self,
        user_id: UUID,
        thread_id: UUID,
    ) -> list[StudyMessageResponse]:
        """Return chronological message history for a user-owned Study Studio thread."""
        await self.get_owned_thread(user_id=user_id, thread_id=thread_id)
        stmt = (
            select(StudyMessageModel)
            .where(
                StudyMessageModel.user_id == user_id,
                StudyMessageModel.thread_id == thread_id,
            )
            .order_by(StudyMessageModel.created_at.asc(), StudyMessageModel.id.asc())
        )
        rows = list((await self.db.execute(stmt)).scalars().all())
        return [self._to_message_response(row) for row in rows]

    async def update_thread(
        self,
        user_id: UUID,
        thread_id: UUID,
        title: str,
    ) -> StudyThreadResponse:
        """Rename a user-owned Study Studio thread."""
        thread = await self.get_owned_thread(user_id=user_id, thread_id=thread_id)
        thread.title = title.strip()[:255]
        thread.updated_at = datetime.now(UTC)
        await self.db.commit()
        await self.db.refresh(thread)
        count = await self._count_thread_messages(user_id=user_id, thread_id=thread.id)
        return self._to_thread_response(thread, message_count=count)

    async def delete_thread(self, user_id: UUID, thread_id: UUID) -> None:
        """Delete a user-owned Study Studio thread and its messages."""
        thread = await self.get_owned_thread(user_id=user_id, thread_id=thread_id)
        await self.db.execute(
            delete(StudyMessageModel).where(
                StudyMessageModel.user_id == user_id,
                StudyMessageModel.thread_id == thread.id,
            )
        )
        await self.db.delete(thread)
        await self.db.commit()

    # ------------------------------------------------------------------
    # Dual-Layer RAG Retrieval
    # ------------------------------------------------------------------

    async def _retrieve_dual_layer_context(
        self,
        *,
        db: AsyncSession,
        user_id: UUID,
        query: str,
        selected_note_ids: list[str],
        active_lesson_id: UUID | None = None,
        top_k: int = MAX_LAYER2_CHUNKS,
    ) -> DualLayerContext:
        """Load Layer 1 notes/lesson and retrieve top-K Layer 2 paper chunks with provenance."""
        context = DualLayerContext()
        linked_doc_ids: list[UUID] = []
        seen_doc_ids: set[UUID] = set()
        referenced_pages: set[tuple[UUID, int]] = set()
        note_keywords_parts: list[str] = []

        # --- Layer 1A: User-owned selected notes ---
        note_uuids = _parse_valid_uuids(selected_note_ids)
        raw_notes: list[ResearchNoteModel] = []
        if note_uuids:
            notes_stmt = select(ResearchNoteModel).where(
                ResearchNoteModel.user_id == user_id,
                ResearchNoteModel.id.in_(note_uuids),
            )
            fetched_notes = list((await db.execute(notes_stmt)).scalars().all())
            notes_by_id = {n.id: n for n in fetched_notes}
            raw_notes = [notes_by_id[nid] for nid in note_uuids if nid in notes_by_id]

            for note in raw_notes:
                if note.document_id is not None:
                    if note.document_id not in seen_doc_ids:
                        seen_doc_ids.add(note.document_id)
                        linked_doc_ids.append(note.document_id)
                    if note.page_number:
                        referenced_pages.add((note.document_id, int(note.page_number)))

        # --- Layer 1B: Optional active lesson ---
        if active_lesson_id is not None:
            lesson_stmt = select(StudyLessonModel).where(
                StudyLessonModel.id == active_lesson_id,
                StudyLessonModel.user_id == user_id,
            )
            lesson = (await db.execute(lesson_stmt)).scalar_one_or_none()
            if lesson is not None:
                context.active_lesson = lesson
                for doc_uid in _parse_valid_uuids(list(lesson.source_document_ids or [])):
                    if doc_uid not in seen_doc_ids:
                        seen_doc_ids.add(doc_uid)
                        linked_doc_ids.append(doc_uid)

        # Fetch DocumentModel metadata in bulk for all unique non-null linked_doc_ids
        doc_lookup: dict[UUID, DocumentModel] = {}
        if linked_doc_ids:
            docs_stmt = select(DocumentModel).where(
                DocumentModel.user_id == user_id,
                DocumentModel.id.in_(linked_doc_ids),
            )
            for doc in (await db.execute(docs_stmt)).scalars().all():
                doc_lookup[doc.id] = doc

        for note in raw_notes:
            item = _extract_note_item(note, doc_lookup)
            context.notes.append(item)
            if item.selected_text:
                note_keywords_parts.append(item.selected_text)
            if item.user_note:
                note_keywords_parts.append(item.user_note)

        # Register unified [1]..[N] Layer 1 selected note attributions before Layer 2 chunks
        for note_idx, item in enumerate(context.notes, start=1):
            note_snippet = _clean_snippet(
                item.selected_text or item.user_note or item.document_title,
                max_chars=360,
            )
            context.source_attributions.append(
                {
                    "index": note_idx,
                    "note_id": item.note_id,
                    "document_id": item.document_id,
                    "document_title": item.document_title,
                    "page_number": item.page_number,
                    "bounding_boxes": list(item.bounding_boxes),
                    "snippet": note_snippet,
                    "score": 1.0,
                    "source_type": "research_note",
                    "is_source_detached": item.is_source_detached,
                }
            )

        # --- Layer 2: Top-K DocumentChunkModel retrieval for unique non-null linked_doc_ids ---
        valid_owned_doc_ids = [did for did in linked_doc_ids if did in doc_lookup]
        if not valid_owned_doc_ids:
            return context

        per_doc_cap = max(
            MIN_CANDIDATE_CHUNKS_PER_DOC,
            MAX_CANDIDATE_CHUNKS // max(1, len(valid_owned_doc_ids)),
        )
        ranked_chunk_ids = (
            select(
                DocumentChunkModel.id.label("chunk_id"),
                func.row_number()
                .over(
                    partition_by=DocumentChunkModel.document_id,
                    order_by=DocumentChunkModel.chunk_index.asc(),
                )
                .label("doc_row_num"),
            )
            .where(
                DocumentChunkModel.user_id == user_id,
                DocumentChunkModel.document_id.in_(valid_owned_doc_ids),
            )
            .subquery()
        )
        chunks_stmt = (
            select(DocumentChunkModel)
            .join(
                ranked_chunk_ids,
                DocumentChunkModel.id == ranked_chunk_ids.c.chunk_id,
            )
            .where(ranked_chunk_ids.c.doc_row_num <= per_doc_cap)
            .order_by(
                DocumentChunkModel.document_id.asc(),
                DocumentChunkModel.chunk_index.asc(),
            )
        )
        candidate_chunks = list((await db.execute(chunks_stmt)).scalars().all())
        if not candidate_chunks:
            return context

        query_tokens = set(_tokenize(query))
        note_tokens = set(_tokenize(" ".join(note_keywords_parts)))
        query_lower = query.strip().lower()

        query_embedding: list[float] | None = None
        has_chunk_embeddings = any(
            getattr(chunk, "embedding", None) is not None for chunk in candidate_chunks
        )
        if has_chunk_embeddings and self.embedding_service is not None and query.strip():
            with self.ai_tracing.embedding(
                name="rag.query_embedding",
                model="text-embedding-3-small",
                input={"text_chars": len(query)},
            ) as emb_span:
                try:
                    query_embedding = await self.embedding_service.get_embedding(query)
                    emb_span.set_output(
                        {
                            "dimensions": len(query_embedding) if query_embedding else 0,
                            "valid": bool(query_embedding),
                        }
                    )
                except Exception as exc:
                    emb_span.record_qc_failure(
                        classify_ai_pipeline_error(
                            exc,
                            stage=QC_STAGE_3_RETRIEVE_EVIDENCE,
                            component="rag.query_embedding",
                        )
                    )
                    logger.warning("study_rag_query_embedding_fallback", error=str(exc))

        scored: list[tuple[float, int, DocumentChunkModel]] = []
        for pos, chunk in enumerate(candidate_chunks):
            score = _score_chunk(
                chunk=chunk,
                query_tokens=query_tokens,
                note_tokens=note_tokens,
                query_lower=query_lower,
                referenced_pages=referenced_pages,
                query_embedding=query_embedding,
            )
            scored.append((score, -pos, chunk))

        scored.sort(key=lambda entry: (entry[0], entry[1]), reverse=True)
        effective_top_k = (
            min(36, max(top_k, len(valid_owned_doc_ids) * 8))
            if len(valid_owned_doc_ids) > 1
            else max(24, top_k)
        )
        if len(valid_owned_doc_ids) > 1:
            # Guarantee per-document Layer 2 coverage via round-robin before global top-score fill
            by_doc: dict[UUID, list[tuple[float, int, DocumentChunkModel]]] = {}
            for entry in scored:
                by_doc.setdefault(entry[2].document_id, []).append(entry)
            top_chunks: list[tuple[float, int, DocumentChunkModel]] = []
            selected_chunk_ids: set[UUID] = set()
            for round_idx in range(6):
                for doc_uid in valid_owned_doc_ids:
                    doc_entries = by_doc.get(doc_uid, [])
                    if round_idx < len(doc_entries) and len(top_chunks) < effective_top_k:
                        chosen = doc_entries[round_idx]
                        if chosen[2].id not in selected_chunk_ids:
                            top_chunks.append(chosen)
                            selected_chunk_ids.add(chosen[2].id)
            for entry in scored:
                if len(top_chunks) >= effective_top_k:
                    break
                if entry[2].id not in selected_chunk_ids:
                    top_chunks.append(entry)
                    selected_chunk_ids.add(entry[2].id)
            top_chunks.sort(key=lambda entry: (entry[0], entry[1]), reverse=True)
        else:
            top_chunks = scored[:effective_top_k]

        short_prev_keys = [
            (ch.document_id, int(ch.chunk_index) - 1)
            for _s, _p, ch in top_chunks
            if len((ch.content or "").strip()) < 280 and int(getattr(ch, "chunk_index", 0) or 0) > 0
        ]
        prev_chunk_map: dict[tuple[UUID, int], str] = {}
        if short_prev_keys:
            try:
                prev_doc_ids = list({d for d, _idx in short_prev_keys})
                prev_indices = list({idx for _d, idx in short_prev_keys})
                prev_rows = (
                    (
                        await db.execute(
                            select(DocumentChunkModel).where(
                                DocumentChunkModel.document_id.in_(prev_doc_ids),
                                DocumentChunkModel.chunk_index.in_(prev_indices),
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                for pchk in prev_rows:
                    prev_chunk_map[(pchk.document_id, int(pchk.chunk_index))] = (
                        pchk.content or ""
                    ).strip()
            except Exception:
                prev_chunk_map = {}

        layer2_start = len(context.notes) + 1
        for idx, (score, _neg_pos, chunk) in enumerate(top_chunks, start=layer2_start):
            doc = doc_lookup.get(chunk.document_id)
            doc_title = (doc.title or doc.filename) if doc is not None else "Untitled Document"
            bboxes = list(chunk.bounding_boxes or [])
            chunk_text = chunk.content or ""
            prev_text = prev_chunk_map.get((chunk.document_id, int(chunk.chunk_index) - 1))
            if prev_text and prev_text not in chunk_text:
                chunk_text = f"{prev_text}\n{chunk_text}"
            snippet = _clean_snippet(chunk_text, max_chars=360)
            context.chunks.append(
                {
                    "index": idx,
                    "chunk_id": str(chunk.id),
                    "document_id": str(chunk.document_id),
                    "document_title": doc_title,
                    "page_number": int(chunk.page_number),
                    "content": chunk_text,
                }
            )
            context.source_attributions.append(
                {
                    "index": idx,
                    "chunk_id": str(chunk.id),
                    "document_id": str(chunk.document_id),
                    "document_title": doc_title,
                    "page_number": int(chunk.page_number),
                    "bounding_boxes": bboxes,
                    "snippet": snippet,
                    "score": round(float(score), 4),
                    "source_type": "library_pdf",
                }
            )

        return context

    async def _enrich_referenced_figure_visuals(
        self,
        *,
        context: DualLayerContext,
        query: str,
        doc_lookup: dict[UUID, Any],
        openai_client: Any | None,
    ) -> None:
        """Visually inspect referenced Figure/Table pages when notes cite a chart lacking text."""
        if openai_client is None or type(openai_client).__name__ == "LocalMockOpenAIClient":
            return
        try:
            import openai as _openai

            if not isinstance(openai_client, _openai.AsyncOpenAI):
                return
        except Exception:
            return
        if not _STUDY_QUANT_QUERY_RE.search((query or "").lower()):
            return

        candidate_pages: list[tuple[UUID, int, str]] = []
        seen_pages: set[tuple[UUID, int]] = set()
        for note in context.notes:
            if note.is_source_detached or not note.document_id or not note.page_number:
                continue
            combined_note = f"{note.selected_text} {note.user_note}"
            fig_match = _STUDY_FIG_REF_RE.search(combined_note)
            if not fig_match:
                continue
            try:
                doc_uid = UUID(str(note.document_id))
            except ValueError:
                continue
            key = (doc_uid, int(note.page_number))
            if key not in seen_pages and doc_uid in doc_lookup:
                seen_pages.add(key)
                candidate_pages.append((doc_uid, int(note.page_number), fig_match.group(0)))

        if not candidate_pages:
            # Also scan Layer-2 chunks when query/active_lesson seeks waste/percentage metrics
            # on a page referencing a Figure/Table without an explicit aggregate waste number.
            waste_doc_ids: list[UUID] = []
            for chunk in context.chunks:
                c_txt = str(chunk.get("content") or "")
                if not re.search(r"waste|fragmentation|near-zero", c_txt, re.IGNORECASE):
                    continue
                try:
                    doc_uid = UUID(str(chunk.get("document_id")))
                except (TypeError, ValueError):
                    continue
                if doc_uid in doc_lookup and doc_uid not in waste_doc_ids:
                    waste_doc_ids.append(doc_uid)
                fig_match = _STUDY_FIG_REF_RE.search(c_txt)
                if not fig_match:
                    continue
                pg_num = int(chunk.get("page_number") or 1)
                key = (doc_uid, pg_num)
                if key not in seen_pages and doc_uid in doc_lookup:
                    seen_pages.add(key)
                    candidate_pages.append((doc_uid, pg_num, fig_match.group(0)))
            if not candidate_pages and waste_doc_ids:
                try:
                    fig_stmt = (
                        select(DocumentChunkModel)
                        .where(
                            DocumentChunkModel.document_id.in_(waste_doc_ids),
                            DocumentChunkModel.page_number <= 8,
                            (
                                DocumentChunkModel.content.ilike("%Fig. %")
                                | DocumentChunkModel.content.ilike("%Figure %")
                            ),
                            (
                                DocumentChunkModel.content.ilike("%waste%")
                                | DocumentChunkModel.content.ilike("%fragmentation%")
                                | DocumentChunkModel.content.ilike("%utilization%")
                            ),
                        )
                        .order_by(DocumentChunkModel.page_number.asc())
                        .limit(2)
                    )
                    for fchk in (await self.db.execute(fig_stmt)).scalars().all():
                        fm2 = _STUDY_FIG_REF_RE.search(fchk.content or "")
                        if fm2:
                            key = (fchk.document_id, int(fchk.page_number or 2))
                            if key not in seen_pages:
                                seen_pages.add(key)
                                candidate_pages.append(
                                    (fchk.document_id, int(fchk.page_number or 2), fm2.group(0))
                                )
                except Exception:
                    pass

        if not candidate_pages:
            return

        from pathlib import Path

        from api.core.config import settings
        from api.services.visual_inspection_service import (
            execute_vision_extraction,
            render_pdf_page_to_png_base64,
        )
        from core.adapters.storage.local import LocalStorageAdapter

        storage_inst = LocalStorageAdapter(base_directory=settings.STORAGE_DIR)
        for doc_uid, page_num, fig_label in candidate_pages[:2]:
            doc = doc_lookup.get(doc_uid)
            if doc is None:
                continue
            pdf_bytes: bytes | None = None
            c_hash = getattr(doc, "content_hash", None)
            if c_hash:
                try:
                    if await storage_inst.blob_exists(c_hash):
                        pdf_bytes = await storage_inst.read_blob(c_hash)
                except Exception:
                    pdf_bytes = None
                if pdf_bytes is None:
                    direct_path = Path(settings.STORAGE_DIR) / c_hash[:2] / c_hash[2:4] / c_hash
                    if direct_path.is_file():
                        pdf_bytes = direct_path.read_bytes()
                    elif direct_path.with_suffix(".pdf").is_file():
                        pdf_bytes = direct_path.with_suffix(".pdf").read_bytes()
            if pdf_bytes is None:
                continue

            try:
                img_url = render_pdf_page_to_png_base64(pdf_bytes, page_num, dpi=150)
                extracted, _ = await execute_vision_extraction(
                    openai_client=openai_client,
                    image_data_url=img_url,
                    model="gpt-6-luna",
                    focus=(
                        f"{fig_label} on page {page_num}: transcribe every bar/chart value, "
                        "used % and wasted/unused % (including 100% - used%), legend label, "
                        "and exact metric shown in the figure."
                    ),
                )
            except Exception as exc:
                logger.debug("study_visual_fig_enrichment_failed", error=str(exc))
                continue

            if not extracted or not extracted.strip():
                continue

            doc_title = getattr(doc, "title", None) or getattr(doc, "filename", None) or "Paper"
            next_idx = len(context.notes) + len(context.chunks) + 1
            visual_chunk_id = f"visual-{doc_uid}-p{page_num}"
            visual_text = (
                f"[Visual Chart/Figure Extraction — {fig_label}, p.{page_num}]\n{extracted.strip()}"
            )
            context.chunks.append(
                {
                    "index": next_idx,
                    "chunk_id": visual_chunk_id,
                    "document_id": str(doc_uid),
                    "document_title": doc_title,
                    "page_number": page_num,
                    "content": visual_text,
                }
            )
            context.source_attributions.append(
                {
                    "index": next_idx,
                    "chunk_id": visual_chunk_id,
                    "document_id": str(doc_uid),
                    "document_title": doc_title,
                    "page_number": page_num,
                    "bounding_boxes": [[0.08, 0.08, 0.92, 0.92, page_num]],
                    "snippet": _clean_snippet(visual_text, max_chars=2000),
                    "content": visual_text,
                    "score": 1.0,
                    "source_type": "library_pdf",
                }
            )

    # ------------------------------------------------------------------
    # Dual-Layer RAG Streaming Execution
    # ------------------------------------------------------------------

    async def stream_message(
        self,
        *,
        user_id: UUID,
        thread_id: UUID,
        payload: StudyChatStreamRequest,
        explicit_client: Any | None = None,
    ) -> AsyncIterator[str]:
        """Execute Dual-Layer RAG with 5-stage QC tracing and Dual Memory, yielding SSE frames."""
        thread = await self.get_owned_thread(user_id=user_id, thread_id=thread_id)
        resolved_model = _resolve_study_model(payload.model)

        effective_effort = payload.reasoning_effort
        if not effective_effort and payload.synthesis_config is not None:
            effective_effort = _DEPTH_DEFAULT_REASONING.get(
                payload.synthesis_config.depth, "medium"
            )
        reasoning_param = build_responses_reasoning_param(resolved_model, effective_effort)

        memory_svc = ConversationMemoryService(ai_tracing=self.ai_tracing)
        stage_outcomes: dict[str, Any] = {}
        current_stage = QC_STAGE_1_LOAD_MEMORY
        retrieval_count = 0
        citation_verified_ratio: float | None = None
        memory_retained: bool | None = None

        with self.ai_tracing.trace(
            name="notes.study.turn",
            session_id=str(thread.id),
            user_id=user_id,
            metadata={
                "workspace": "notes",
                "thread_id": str(thread.id),
                "model": resolved_model,
                "reasoning_effort": effective_effort or "medium",
                "has_synthesis_config": payload.synthesis_config is not None,
                "selected_notes_count": len(payload.selected_note_ids or []),
            },
            tags=build_trace_tags(workspace="notes", model=resolved_model),
            input=payload.message,
        ) as trace_span:
            try:
                # Stage 1: Load Memory (Short & Long Term)
                current_stage = QC_STAGE_1_LOAD_MEMORY
                with self.ai_tracing.span(
                    name=QC_STAGE_1_LOAD_MEMORY,
                    input={
                        "thread_id": str(thread.id),
                        "selected_note_ids_count": len(payload.selected_note_ids or []),
                    },
                    as_type="span",
                ) as stage1_span:
                    hist_stmt = (
                        select(StudyMessageModel)
                        .where(
                            StudyMessageModel.user_id == user_id,
                            StudyMessageModel.thread_id == thread.id,
                        )
                        .order_by(StudyMessageModel.created_at.asc(), StudyMessageModel.id.asc())
                    )
                    prior_messages = list((await self.db.execute(hist_stmt)).scalars().all())
                    is_first_turn = len(prior_messages) == 0

                    all_prior_turns: list[TurnPair] = []
                    pending_q: str | None = None
                    for msg in prior_messages:
                        if msg.role == "user":
                            if pending_q is not None:
                                all_prior_turns.append(
                                    TurnPair(
                                        question=pending_q,
                                        answer="",
                                        turn_number=len(all_prior_turns) + 1,
                                    )
                                )
                            pending_q = msg.content or ""
                        elif msg.role == "assistant":
                            all_prior_turns.append(
                                TurnPair(
                                    question=pending_q or "",
                                    answer=msg.content or "",
                                    turn_number=len(all_prior_turns) + 1,
                                )
                            )
                            pending_q = None
                    if pending_q is not None:
                        all_prior_turns.append(
                            TurnPair(
                                question=pending_q,
                                answer="",
                                turn_number=len(all_prior_turns) + 1,
                            )
                        )

                    memory_bundle = await memory_svc.load_turn_memory(
                        self.db,
                        workspace="notes",
                        thread_id=thread.id,
                        all_prior_turns=all_prior_turns,
                        workspace_anchors_count=len(payload.selected_note_ids or []),
                    )
                    turn_number = len(all_prior_turns) + 1
                    stage1_span.set_metadata(
                        {
                            "memory_mode": memory_bundle.memory_mode,
                            "turn_number": turn_number,
                            "thread_id": str(thread.id),
                        }
                    )
                    stage1_span.set_output(
                        {
                            "memory_mode": memory_bundle.memory_mode,
                            "short_term_turns": len(memory_bundle.short_term_turns),
                            "long_term_digest_used": memory_bundle.long_term_digest_used,
                            "total_prior_turns": len(all_prior_turns),
                        }
                    )
                    stage_outcomes[QC_STAGE_1_LOAD_MEMORY] = {
                        "status": "ok",
                        "memory_mode": memory_bundle.memory_mode,
                        "long_term_digest_used": memory_bundle.long_term_digest_used,
                    }

                # Stage 2: Normalize & Understand Question
                current_stage = QC_STAGE_2_NORMALIZE_QUESTION
                with self.ai_tracing.span(
                    name=QC_STAGE_2_NORMALIZE_QUESTION,
                    input={
                        "message": payload.message,
                        "has_synthesis_config": payload.synthesis_config is not None,
                    },
                    as_type="span",
                ) as stage2_span:
                    normalized_query = " ".join((payload.message or "").split()).strip()
                    developer_prompt = _build_developer_prompt(payload.synthesis_config)
                    stage2_span.set_output(
                        {
                            "normalized_query": normalized_query,
                            "format_type": (
                                payload.synthesis_config.format_type
                                if payload.synthesis_config
                                else "conversational"
                            ),
                            "depth": (
                                payload.synthesis_config.depth
                                if payload.synthesis_config
                                else "balanced"
                            ),
                            "model": resolved_model,
                        }
                    )
                    stage_outcomes[QC_STAGE_2_NORMALIZE_QUESTION] = {"status": "ok"}

                tl_notes_id = f"tl_notes_{thread.id.hex[:8]}"
                notes_q_preview = (normalized_query or payload.message).strip()[:90]
                yield _format_sse(
                    "timeline_item",
                    {
                        "id": tl_notes_id,
                        "seq": 1,
                        "group": "explore",
                        "kind": "search",
                        "title": f'Search notes & papers: "{notes_q_preview}"',
                        "status": "running",
                    },
                )

                client = await resolve_user_async_openai_client(
                    user_id=user_id,
                    db=self.db,
                    explicit_client=explicit_client or self.openai_client,
                )

                # Stage 3: Retrieve Evidence
                current_stage = QC_STAGE_3_RETRIEVE_EVIDENCE
                with self.ai_tracing.retriever(
                    name=QC_STAGE_3_RETRIEVE_EVIDENCE,
                    input={
                        "query": normalized_query,
                        "selected_note_ids": list(payload.selected_note_ids or []),
                        "active_lesson_id": (
                            str(payload.active_lesson_id) if payload.active_lesson_id else None
                        ),
                    },
                ) as stage3_span:
                    context = await self._retrieve_dual_layer_context(
                        db=self.db,
                        user_id=user_id,
                        query=normalized_query or payload.message,
                        selected_note_ids=list(payload.selected_note_ids or []),
                        active_lesson_id=payload.active_lesson_id,
                    )
                    if context.notes or context.chunks:
                        doc_ids_set: set[UUID] = {
                            UUID(str(n.document_id))
                            for n in context.notes
                            if not n.is_source_detached and n.document_id
                        }
                        for ch in context.chunks:
                            raw_did = ch.get("document_id")
                            if raw_did:
                                try:
                                    doc_ids_set.add(UUID(str(raw_did)))
                                except (TypeError, ValueError):
                                    pass
                        doc_ids_for_vis = list(doc_ids_set)
                        if doc_ids_for_vis:
                            vis_docs = {
                                d.id: d
                                for d in (
                                    await self.db.execute(
                                        select(DocumentModel).where(
                                            DocumentModel.user_id == user_id,
                                            DocumentModel.id.in_(doc_ids_for_vis),
                                        )
                                    )
                                )
                                .scalars()
                                .all()
                            }
                            await self._enrich_referenced_figure_visuals(
                                context=context,
                                query=normalized_query or payload.message,
                                doc_lookup=vis_docs,
                                openai_client=client,
                            )
                    retrieval_count = (
                        len(context.notes)
                        + len(context.chunks)
                        + (1 if context.active_lesson is not None else 0)
                    )
                    stage3_span.set_output(
                        {
                            "notes_count": len(context.notes),
                            "chunks_count": len(context.chunks),
                            "has_active_lesson": context.active_lesson is not None,
                            "attributions_count": len(context.source_attributions),
                        }
                    )
                    if (
                        retrieval_count == 0
                        and not payload.selected_note_ids
                        and payload.active_lesson_id is None
                    ):
                        stage_outcomes[QC_STAGE_3_RETRIEVE_EVIDENCE] = {
                            "status": "skipped",
                            "reason": "no_notes_or_lesson_selected",
                        }
                    elif retrieval_count == 0:
                        stage_outcomes[QC_STAGE_3_RETRIEVE_EVIDENCE] = {
                            "status": "warning",
                            "qc_error_category": "EMPTY_EVIDENCE_RETRIEVAL",
                        }
                    else:
                        stage_outcomes[QC_STAGE_3_RETRIEVE_EVIDENCE] = {
                            "status": "ok",
                            "notes_count": len(context.notes),
                            "chunks_count": len(context.chunks),
                        }

                # Emit Layer 2 citations immediately after retrieval so UI can bind [1]..[k] chips
                yield _format_sse(
                    "citations",
                    {
                        "citations": context.source_attributions,
                        "source_attributions": context.source_attributions,
                    },
                )

                # Stage 4: Generate Answer & Tools
                current_stage = QC_STAGE_4_GENERATE_ANSWER
                user_turn_prompt = _build_user_turn_content(payload.message, context)
                has_prior_turns = bool(
                    memory_bundle.short_term_turns or memory_bundle.long_term_digest_used
                )
                if has_prior_turns and is_pure_constraint_update_message(payload.message):
                    user_turn_prompt += (
                        "\n\n[PURE CONSTRAINT UPDATE TURN: Confirm every currently active "
                        "constraint cleanly under ACTIVE SESSION MEMORY CONTRACT without "
                        "generating unrelated study guide sections or mentioning replaced "
                        "constraint values.]"
                    )

                responses_input: list[dict[str, Any]] = [
                    {
                        "role": "developer",
                        "content": developer_prompt,
                    }
                ]
                if isinstance(memory_bundle, MemoryContextBundle) and _has_active_constraints(
                    memory_bundle
                ):
                    responses_input.append(
                        {"role": "developer", "content": ACTIVE_SESSION_MEMORY_CONTRACT}
                    )
                if memory_bundle.long_term_digest_used and memory_bundle.long_term_digest:
                    clean_digest = strip_turn_local_citations(
                        memory_bundle.long_term_digest
                    ).strip()
                    responses_input.append(
                        {
                            "role": "developer",
                            "content": f"### Long-Term Session Memory Digest\n{clean_digest}",
                        }
                    )
                for turn in memory_bundle.short_term_turns:
                    if turn.question:
                        responses_input.append({"role": "user", "content": turn.question})
                    if turn.answer:
                        responses_input.append(
                            {
                                "role": "assistant",
                                "content": strip_turn_local_citations(turn.answer),
                            }
                        )
                responses_input.append({"role": "user", "content": user_turn_prompt})

                reasoning_chunks: list[str] = []
                output_chunks: list[str] = []
                note_lines: list[str] = []
                for n_obj in context.notes[:3]:
                    n_txt = " ".join(
                        str(
                            getattr(n_obj, "user_note", None)
                            or getattr(n_obj, "quote_text", None)
                            or ""
                        ).split()
                    )[:120]
                    if n_txt:
                        note_lines.append(f"Note: {n_txt}")
                for ch_obj in context.chunks[:2]:
                    if isinstance(ch_obj, dict):
                        pg = ch_obj.get("page_number") or ch_obj.get("page")
                        sn = " ".join(
                            str(ch_obj.get("snippet") or ch_obj.get("content") or "").split()
                        )[:130]
                        if sn:
                            note_lines.append(f"p.{pg}: {sn}" if pg else sn)
                yield _format_sse(
                    "timeline_item",
                    {
                        "id": tl_notes_id,
                        "seq": 1,
                        "group": "explore",
                        "kind": "search",
                        "title": f'Search notes & papers: "{notes_q_preview}"',
                        "status": "done",
                        "matches_count": len(context.notes) + len(context.chunks),
                        "output": "\n".join(note_lines) if note_lines else None,
                    },
                )
                followup_filter = InlineFollowUpStreamFilter()
                inline_follow_ups: list[str] = []
                defer_post_done = not bool(os.environ.get("PYTEST_CURRENT_TEST"))
                speculative_fu = SpeculativeFollowUpRunner(
                    payload.message,
                    "notes",
                    defer=defer_post_done,
                    user_id=user_id,
                    client=client,
                    ai_tracing=self.ai_tracing,
                )

                with self.ai_tracing.span(
                    name=QC_STAGE_4_GENERATE_ANSWER,
                    input={
                        "model": resolved_model,
                        "has_client": client is not None,
                        "memory_mode": memory_bundle.memory_mode,
                    },
                    as_type="span",
                ) as stage4_span:
                    if client is not None:
                        with self.ai_tracing.generation(
                            name=f"llm.response.{resolved_model}",
                            model=resolved_model,
                            input=user_turn_prompt,
                            metadata={
                                "workspace": "notes",
                                "thread_id": str(thread.id),
                                "memory_mode": memory_bundle.memory_mode,
                            },
                        ) as gen_span:
                            try:
                                req_kwargs: dict[str, Any] = {
                                    "model": resolved_model,
                                    "input": responses_input,
                                    "stream": True,
                                }
                                if reasoning_param is not None:
                                    req_kwargs["reasoning"] = reasoning_param

                                stream = await client.responses.create(**req_kwargs)
                                async for event in stream:
                                    event_type = getattr(event, "type", None) or (
                                        event.get("type") if isinstance(event, dict) else None
                                    )
                                    if event_type in ("response.completed", "response.done"):
                                        usage = extract_openai_usage(event)
                                        gen_span.set_normalized_usage(usage)

                                    parts = iter_responses_reasoning_and_text_deltas(
                                        event,
                                        has_prior_summary_text=bool(reasoning_chunks),
                                    )
                                    for part in parts:
                                        if part["type"] == "reasoning":
                                            text = part["text"]
                                            reasoning_chunks.append(text)
                                            yield _format_sse(
                                                "thinking",
                                                {"stage": "reasoning", "content": text},
                                            )
                                        elif part["type"] == "delta":
                                            text = followup_filter.feed(part["text"])
                                            if text:
                                                output_chunks.append(text)
                                                speculative_fu.feed(text)
                                                yield _format_sse(
                                                    "token",
                                                    {"token": text, "content": text},
                                                )
                                rem_visible, inline_follow_ups = followup_filter.finalize()
                                if rem_visible:
                                    output_chunks.append(rem_visible)
                                    yield _format_sse(
                                        "token",
                                        {"token": rem_visible, "content": rem_visible},
                                    )
                                gen_span.set_output("".join(output_chunks).strip())
                            except Exception as llm_exc:
                                diag = classify_ai_pipeline_error(
                                    llm_exc,
                                    stage=QC_STAGE_4_GENERATE_ANSWER,
                                    component=f"llm.response.{resolved_model}",
                                )
                                gen_span.record_qc_failure(diag)
                                stage4_span.record_qc_failure(diag)
                                stage_outcomes[QC_STAGE_4_GENERATE_ANSWER] = diag
                                raise
                    else:
                        fallback_text = _build_offline_fallback_answer(
                            query=payload.message,
                            context=context,
                            synthesis_config=payload.synthesis_config,
                        )
                        output_chunks.append(fallback_text)
                        yield _format_sse(
                            "token",
                            {"token": fallback_text, "content": fallback_text},
                        )

                    raw_full_content = "".join(output_chunks).strip()
                    full_content, extra_fu = strip_inline_follow_ups(raw_full_content)
                    if not inline_follow_ups and extra_fu:
                        inline_follow_ups = extra_fu
                    if not full_content:
                        full_content = _build_offline_fallback_answer(
                            query=payload.message,
                            context=context,
                            synthesis_config=payload.synthesis_config,
                        )
                    stage4_span.set_output(
                        {
                            "answer_length": len(full_content),
                            "used_llm": client is not None,
                        }
                    )
                    stage_outcomes[QC_STAGE_4_GENERATE_ANSWER] = {
                        "status": "ok",
                        "model": resolved_model if client is not None else "notes_fallback",
                    }

                # Stage 5: Verify Quality & Save Memory
                current_stage = QC_STAGE_5_VERIFY_AND_SAVE
                with self.ai_tracing.span(
                    name=QC_STAGE_5_VERIFY_AND_SAVE,
                    input={
                        "thread_id": str(thread.id),
                        "attributions_count": len(context.source_attributions),
                    },
                    as_type="span",
                ) as stage5_span:
                    # Verify [n] numeric citations against retrieved Layer 2 attributions
                    cited_nums = [
                        int(m) for m in re.findall(r"(?<!\[)\[(\d+)\](?!\()", full_content)
                    ]
                    valid_indices = {
                        int(attr["index"])
                        for attr in context.source_attributions
                        if attr.get("index") is not None
                    }
                    if cited_nums:
                        valid_count = sum(1 for idx in cited_nums if idx in valid_indices)
                        citation_verified_ratio = round(valid_count / len(cited_nums), 4)
                    elif context.source_attributions:
                        citation_verified_ratio = 1.0
                    else:
                        citation_verified_ratio = None

                    dual_layer_verified = bool(context.notes and context.chunks)

                    full_reasoning = "".join(reasoning_chunks).strip() or None
                    follow_up_task: asyncio.Task[list[str]] | None = None
                    if inline_follow_ups:
                        follow_ups = list(inline_follow_ups)
                        speculative_fu.cancel()
                    else:
                        follow_ups, follow_up_task = await speculative_fu.resolve_for_done(
                            full_content, db=self.db
                        )
                    synthesis_config_dict = (
                        payload.synthesis_config.model_dump()
                        if payload.synthesis_config is not None
                        else None
                    )

                    now = datetime.now(UTC)
                    user_msg = StudyMessageModel(
                        id=uuid4(),
                        user_id=user_id,
                        thread_id=thread.id,
                        role="user",
                        content=payload.message,
                        selected_note_ids=list(payload.selected_note_ids or []),
                        synthesis_config=synthesis_config_dict,
                        source_attributions=[],
                        follow_up_suggestions=[],
                        created_at=now,
                        updated_at=now,
                    )
                    assistant_ts = now + timedelta(milliseconds=1)
                    assistant_msg = StudyMessageModel(
                        id=uuid4(),
                        user_id=user_id,
                        thread_id=thread.id,
                        role="assistant",
                        content=full_content,
                        reasoning_trace=full_reasoning,
                        selected_note_ids=list(payload.selected_note_ids or []),
                        synthesis_config=synthesis_config_dict,
                        source_attributions=list(context.source_attributions),
                        follow_up_suggestions=follow_ups,
                        created_at=assistant_ts,
                        updated_at=assistant_ts,
                    )
                    thread.updated_at = assistant_ts
                    self.db.add(user_msg)
                    self.db.add(assistant_msg)
                    await self.db.commit()

                    # Auto-name thread on turn 1 if still holding a placeholder title
                    if (
                        not defer_post_done
                        and is_first_turn
                        and is_placeholder_thread_title(thread.title)
                    ):
                        new_title = await generate_concise_thread_title(
                            payload.message,
                            full_content[:400],
                            client=client,
                            model=resolved_model,
                        )
                        if new_title and new_title != thread.title:
                            thread.title = new_title
                            thread.updated_at = datetime.now(UTC)
                            await self.db.commit()
                            yield _format_sse(
                                "title",
                                {"thread_id": str(thread.id), "title": new_title},
                            )

                    all_turns_after = [
                        *all_prior_turns,
                        TurnPair(
                            question=payload.message,
                            answer=full_content,
                            turn_number=len(all_prior_turns) + 1,
                        ),
                    ]
                    memory_compacted = False
                    if not defer_post_done:
                        memory_compacted = await memory_svc.refresh_long_term_memory_if_needed(
                            self.db,
                            workspace="notes",
                            thread_id=thread.id,
                            all_turns=all_turns_after,
                            openai_client=client,
                            model=resolved_model,
                            trace_span=trace_span,
                        )
                    if len(all_turns_after) > SHORT_TERM_TURNS:
                        memory_retained = bool(
                            memory_compacted or memory_bundle.long_term_digest_used
                        )
                    else:
                        memory_retained = True

                    if citation_verified_ratio is not None and citation_verified_ratio < 1.0:
                        stage_outcomes[QC_STAGE_5_VERIFY_AND_SAVE] = {
                            "status": "error",
                            "grounding_status": "citation_mismatch",
                            "citation_verified_ratio": citation_verified_ratio,
                        }
                    else:
                        stage_outcomes[QC_STAGE_5_VERIFY_AND_SAVE] = {
                            "status": "ok",
                            "citation_verified_ratio": citation_verified_ratio,
                            "dual_layer_verified": dual_layer_verified,
                            "memory_compacted": memory_compacted,
                            "memory_retained": memory_retained,
                        }

                    stage5_span.set_output(
                        {
                            "citation_verified_ratio": citation_verified_ratio,
                            "dual_layer_verified": dual_layer_verified,
                            "memory_compacted": memory_compacted,
                            "memory_retained": memory_retained,
                        }
                    )

                finalize_qc_trace_verdict(
                    trace_span,
                    stage_outcomes=stage_outcomes,
                    retrieval_count=retrieval_count,
                    citation_verified_ratio=citation_verified_ratio,
                    memory_retained=memory_retained,
                    tool_error_count=0,
                    abstained_cleanly=False,
                    answer_preview=full_content[:300],
                )

                yield _format_sse(
                    "done",
                    {
                        "thread_id": str(thread.id),
                        "message_id": str(assistant_msg.id),
                        "content": full_content,
                        "reasoning_trace": full_reasoning,
                        "citations": context.source_attributions,
                        "source_attributions": context.source_attributions,
                        "follow_up_suggestions": follow_ups,
                        "title": thread.title,
                        "model": resolved_model,
                    },
                )
                if follow_up_task is not None:
                    try:
                        async_follow_ups = await follow_up_task
                        if async_follow_ups:
                            try:
                                assistant_msg.follow_up_suggestions = async_follow_ups
                                await self.db.commit()
                            except Exception as fu_db_err:
                                logger.warning(
                                    "notes_followups_persist_failed", error=str(fu_db_err)
                                )
                            yield _format_sse(
                                "follow_ups",
                                {
                                    "message_id": str(assistant_msg.id),
                                    "follow_up_suggestions": async_follow_ups,
                                },
                            )
                    except Exception as fu_err:
                        logger.warning("notes_async_followups_failed", error=str(fu_err))

                if defer_post_done:
                    if is_first_turn and is_placeholder_thread_title(thread.title):
                        try:
                            new_title = await generate_concise_thread_title(
                                payload.message,
                                full_content[:400],
                                client=client,
                                model=resolved_model,
                            )
                            if new_title and new_title != thread.title:
                                thread.title = new_title
                                thread.updated_at = datetime.now(UTC)
                                await self.db.commit()
                                yield _format_sse(
                                    "title",
                                    {"thread_id": str(thread.id), "title": new_title},
                                )
                        except Exception as title_err:
                            logger.warning("notes_thread_autoname_failed", error=str(title_err))
                    try:
                        await memory_svc.refresh_long_term_memory_if_needed(
                            self.db,
                            workspace="notes",
                            thread_id=thread.id,
                            all_turns=all_turns_after,
                            openai_client=client,
                            model=resolved_model,
                            trace_span=trace_span,
                        )
                    except Exception as comp_err:
                        logger.warning("notes_memory_compaction_failed", error=str(comp_err))
            except Exception as exc:
                speculative_fu.cancel()
                try:
                    await self.db.rollback()
                except Exception as rollback_exc:
                    logger.warning(
                        "study_assistant_stream_rollback_failed",
                        user_id=str(user_id),
                        thread_id=str(thread_id),
                        error=str(rollback_exc),
                    )
                if current_stage not in stage_outcomes or not isinstance(
                    stage_outcomes[current_stage], Exception
                ):
                    if not hasattr(stage_outcomes.get(current_stage), "qc_error_category"):
                        diag = classify_ai_pipeline_error(
                            exc,
                            stage=current_stage,
                            component="StudyAssistantService.stream_message",
                        )
                        stage_outcomes[current_stage] = diag
                        trace_span.record_qc_failure(diag)
                finalize_qc_trace_verdict(
                    trace_span,
                    stage_outcomes=stage_outcomes,
                    retrieval_count=retrieval_count,
                    citation_verified_ratio=citation_verified_ratio,
                    memory_retained=memory_retained,
                    tool_error_count=0,
                    abstained_cleanly=False,
                )
                logger.exception(
                    "study_assistant_stream_failed",
                    user_id=str(user_id),
                    thread_id=str(thread_id),
                    error=str(exc),
                )
                yield _format_sse(
                    "error",
                    {
                        "code": "STUDY_STREAM_FAILED",
                        "message": "Failed to generate Study Assistant response.",
                    },
                )
