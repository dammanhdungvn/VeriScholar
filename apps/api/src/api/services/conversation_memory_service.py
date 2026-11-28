"""Shared Dual Memory Engine (Short-Term verbatim + Long-Term rolling digest).

Consumed across all 4 VeriScholar AI workspaces (`/reading`, `/notes`, `/graph`, `/writing`).
Storage lives strictly on `session_threads` (`/reading`) and `research_sessions`
(`/notes`, `/graph`, `/writing`) — never mutating `drafts` so `trg_drafts_occ` never fires
spurious OCC version bumps during chat compaction.
"""

from __future__ import annotations

import asyncio
import inspect
import re
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

import structlog
from api.agents.openai_reasoning import build_responses_reasoning_param
from api.db.models.session import ResearchSessionModel, SessionThreadModel
from api.services.ai_tracing_service import (
    QC_STAGE_5_VERIFY_AND_SAVE,
    AITracingService,
    PromptRef,
    classify_ai_pipeline_error,
    extract_openai_usage,
    get_ai_tracing_service,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

logger = structlog.get_logger("api.services.conversation_memory")

SHORT_TERM_TURNS = 5

SECTION_CONSTRAINTS = "[User Constraints & Preferences]"
SECTION_FINDINGS = "[Established Findings & Numbers]"
SECTION_SCOPE = "[Target Scope]"
SECTION_DIRECTION = "[Open Thread Direction]"

DIGEST_SECTIONS: tuple[str, ...] = (
    SECTION_CONSTRAINTS,
    SECTION_FINDINGS,
    SECTION_SCOPE,
    SECTION_DIRECTION,
)

_SLOT_LABELS: dict[str, str] = {
    "hardware": "Hardware/GPU",
    "language": "Language",
    "notation": "Notation",
    "format": "Format/Style",
    "latency": "Latency/Throughput",
    "citation": "Citation Style",
    "dataset": "Dataset/Benchmark",
}

_REVISION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"(?:change|switch|update|move|convert|revise|modify|đổi|chuyển|cập nhật|sửa)"
        r"(?:\s+[^,.;\n]{1,50}?)?\s+(?:from|từ)\s+([^,.;\n]+?)\s+"
        r"(?:to|sang|thành|into)\s+([^,.;\n]+?)"
        r"(?=(?:[,.;\n]|\s+(?:and|và|while|nhưng|giữ|keep)\b|$))",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:replace|thay)\s+([^,.;\n]+?)\s+(?:with|by|bằng)\s+([^,.;\n]+?)"
        r"(?=(?:[,.;\n]|\s+(?:and|và|while|nhưng|giữ|keep)\b|$))",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:instead of|thay vì)\s+([^,.;\n]+?)[,;\s]+(?:use|dùng|chọn|switch to)?\s*"
        r"([^,.;\n]+?)(?=(?:[,.;\n]|$))",
        re.IGNORECASE,
    ),
)

_KEEP_REFERENCE_RE = re.compile(
    r"(?:giữ nguyên|giữ lại|keep|preserve|retain|unchanged|same as)"
    r"\b.*\b(?:turn\s*\d+|trước|cũ|ban đầu|earlier)",
    re.IGNORECASE,
)

_HARDWARE_RE = re.compile(
    r"\b(?:gpu|vram|fp16|fp32|bf16|int8|int4|nf4|a100|h100|rtx|tpu|cuda|ram|memory budget|"
    r"ngân sách gpu|phần cứng|\d+\s*gb)\b",
    re.IGNORECASE,
)
_LANGUAGE_RE = re.compile(
    r"\b(?:tiếng việt|vietnamese|english|tiếng anh|bilingual|song ngữ)\b",
    re.IGNORECASE,
)
_NOTATION_RE = re.compile(
    r"(?:\\mathbf|\\mathcal|\\mathbb|\bnotation\b|\bký hiệu\b|\bquy ước\b|\bsymbol(?:s)?\b)",
    re.IGNORECASE,
)
_FORMAT_RE = re.compile(
    r"\b(?:format|định dạng|markdown|latex|booktabs|ieee|neurips|icml|acl|cvpr|concise|ngắn gọn)\b",
    re.IGNORECASE,
)
_LATENCY_RE = re.compile(
    r"\b(?:latency|độ trễ|throughput|tokens/s|\d+\s*ms)\b",
    re.IGNORECASE,
)
_CITATION_RE = re.compile(
    r"\b(?:citation|trích dẫn|bibtex|references\.bib|apa|chicago)\b",
    re.IGNORECASE,
)
_DATASET_RE = re.compile(
    r"\b(?:wmt14|imagenet|squad|swe-bench|mmlu|gsm8k|dataset|benchmark|en-de|en-fr)\b",
    re.IGNORECASE,
)

_CONSTRAINT_CUE_RE = re.compile(
    r"(?:\b(?:use|using|budget|must|always|never|prefer|target|keep|enforce|output|answer in|"
    r"dùng|ngân sách|trả lời bằng|hãy|luôn|tuyệt đối|giữ|định dạng|quy ước|ký hiệu)\b|"
    r"fp16|fp32|bf16|int8|int4|nf4|\d+\s*gb|tiếng việt|vietnamese|english|\\mathbf|\\mathcal)",
    re.IGNORECASE,
)

_FINDING_CUE_RE = re.compile(
    r"(?:\[Cite:[^\]]+\]|\[\d+\]|\\cite\{[^}]+\}|\d+(?:\.\d+)?\s*(?:%|x|gb|mb|ms|s|tflops|bleu|f1|acc|gb/s)|"
    r"=\s*[^\s]+|O\([^)]+\))",
    re.IGNORECASE,
)

_SCOPE_TOKEN_RE = re.compile(
    r"(?:\b[a-zA-Z0-9_.-]+\.(?:tex|bib|sty|cls|py|pdf)\b|"
    r"\b\d{4}\.\d{4,5}(?:v\d+)?\b|"
    r"\b(?:Attention Is All You Need|FlashAttention(?:-2)?|PagedAttention|GraphRAG|"
    r"Self-RAG|QLoRA|LoRA|RoFormer|SmoothQuant|DistServe|Sarathi-Serve|HippoRAG|"
    r"DiffPool|SWE-bench|SWE-agent|Agentless|ResNet|Swin Transformer|DeepSeek-R1)\b)",
    re.IGNORECASE,
)


def _clip(text: str | None, max_chars: int) -> str:
    raw = re.sub(r"\s+", " ", (text or "").strip())
    if len(raw) <= max_chars:
        return raw
    return f"{raw[: max(0, max_chars - 3)].rstrip()}..."


def _detect_constraint_slot(text: str) -> str | None:
    if _HARDWARE_RE.search(text):
        return "hardware"
    if _NOTATION_RE.search(text):
        return "notation"
    if _LANGUAGE_RE.search(text):
        return "language"
    if _LATENCY_RE.search(text):
        return "latency"
    if _CITATION_RE.search(text):
        return "citation"
    if _FORMAT_RE.search(text):
        return "format"
    if _DATASET_RE.search(text):
        return "dataset"
    return None


def _format_slot_bullet(slot: str, value: str) -> str:
    label = _SLOT_LABELS.get(slot, "Constraint")
    clean = value.strip().lstrip("-•* ").strip()
    prefix = f"{label}:"
    if clean.lower().startswith(prefix.lower()):
        return clean
    return f"{label}: {clean}"


def _extract_slot_value(slot: str, clause: str) -> str:
    text = clause.strip()
    if slot == "language":
        if re.search(r"tiếng việt|vietnamese", text, re.IGNORECASE):
            return "Vietnamese (tiếng Việt)"
        if re.search(r"\benglish\b|tiếng anh", text, re.IGNORECASE):
            return "English"
    if slot == "notation":
        m = re.search(
            r"(?:ký hiệu|notation|quy ước(?:\s+ký hiệu)?)\s*[:\-]?\s*"
            r"(.+?)(?:\s+(?:for|cho)\s+.*)?$",
            text,
            re.IGNORECASE,
        )
        if m and m.group(1).strip():
            return m.group(1).strip().rstrip(".,;")
    if slot == "hardware":
        m = re.search(
            r"(?:ngân sách\s*gpu|gpu\s*budget|hardware(?:/gpu)?|gpu)\s*[:\-]?\s*(.+?)$",
            text,
            re.IGNORECASE,
        )
        if m and m.group(1).strip():
            val = m.group(1).strip().rstrip(".,;")
            return f"GPU {val}" if "gpu" not in val.lower() and "budget" not in val.lower() else val
    return text.rstrip(".,;")


def _split_clauses(text: str) -> list[str]:
    if not text:
        return []
    raw_parts = re.split(r"[\n;]+|\.\s+", text)
    clauses: list[str] = []
    for part in raw_parts:
        sub = part.strip()
        if not sub:
            continue
        # Split on comma only when not inside LaTeX math symbol lists (e.g., \mathbf{Q, K, V})
        if _NOTATION_RE.search(sub):
            # Split before explicit clause connectors while preserving math symbol lists
            pieces = re.split(
                r",\s*(?=(?:answer|use|keep|giữ|trả lời|hãy|và|and|tôi|đổi|switch|update)\b)|"
                r"\s+(?:and|và)\s+(?=(?:keep|use|answer|giữ|trả lời|dùng|hãy)\b)",
                sub,
                flags=re.IGNORECASE,
            )
            clauses.extend(p.strip() for p in pieces if p.strip())
        else:
            pieces = re.split(
                r",\s+|\s+(?:and|và)\s+(?=(?:keep|use|answer|giữ|trả lời|dùng|hãy)\b)",
                sub,
                flags=re.IGNORECASE,
            )
            clauses.extend(p.strip() for p in pieces if p.strip())
    return clauses


def _parse_existing_digest(digest: str | None) -> dict[str, list[str]]:
    parsed: dict[str, list[str]] = {sec: [] for sec in DIGEST_SECTIONS}
    if not digest or not digest.strip():
        return parsed

    current_sec: str | None = None
    for raw_line in digest.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        normalized_line = re.sub(r"^[#*\-\s]+", "", line).strip()
        matched_header = next(
            (sec for sec in DIGEST_SECTIONS if normalized_line.startswith(sec)), None
        )
        if matched_header is not None:
            current_sec = matched_header
            continue
        if current_sec is not None:
            cleaned = re.sub(r"^[-*•]\s*", "", line).strip()
            if cleaned and cleaned.lower() not in {"none", "none.", "none recorded yet."}:
                parsed[current_sec].append(cleaned)
    return parsed


def _contains_ci(haystack: str, needle: str) -> bool:
    if not needle or len(needle.strip()) < 2:
        return False
    return needle.strip().lower() in haystack.lower()


def _extract_response_text(response: Any) -> str:
    if response is None:
        return ""
    raw_output = getattr(response, "output_text", None)
    if isinstance(raw_output, str) and raw_output.strip():
        return raw_output.strip()
    if isinstance(response, dict):
        dict_out = response.get("output_text")
        if isinstance(dict_out, str) and dict_out.strip():
            return dict_out.strip()
    output_items = getattr(response, "output", None)
    if output_items is None and isinstance(response, dict):
        output_items = response.get("output")
    if isinstance(output_items, list):
        chunks: list[str] = []
        for item in output_items:
            content = getattr(item, "content", None)
            if content is None and isinstance(item, dict):
                content = item.get("content")
            if isinstance(content, list):
                for block in content:
                    text = getattr(block, "text", None)
                    if text is None and isinstance(block, dict):
                        text = block.get("text")
                    if isinstance(text, str) and text.strip():
                        chunks.append(text.strip())
        if chunks:
            return "\n".join(chunks).strip()
    return ""


@dataclass(frozen=True)
class TurnPair:
    """Single Q&A conversation turn pair."""

    question: str
    answer: str
    turn_number: int | None = None


@dataclass
class MemoryContextBundle:
    """Resolved short-term and long-term memory context for a conversation turn."""

    memory_mode: str
    short_term_turns: list[TurnPair]
    short_term_preview: list[dict[str, Any]]
    long_term_digest: str | None
    long_term_digest_used: bool
    workspace_anchors_count: int = 0
    total_prior_turns: int = 0
    long_term_digest_turn_count: int = 0
    workspace_anchors_summary: str | None = None
    extra_metadata: dict[str, Any] = field(default_factory=dict)


class ConversationMemoryService:
    """Unified Dual Memory Engine (Short-Term 5-turn window + Long-Term rolling digest)."""

    def __init__(self, ai_tracing: AITracingService | None = None) -> None:
        self.ai_tracing = ai_tracing

    def _get_tracing(self) -> AITracingService:
        return self.ai_tracing if self.ai_tracing is not None else get_ai_tracing_service()

    async def _get_thread_record(
        self,
        db: AsyncSession,
        *,
        workspace: str,
        thread_id: UUID,
    ) -> SessionThreadModel | ResearchSessionModel | None:
        ws = (workspace or "").strip().lower()
        if ws == "reading":
            res = await db.execute(
                select(SessionThreadModel).where(SessionThreadModel.id == thread_id)
            )
            row = res.scalar_one_or_none()
            if row is not None:
                return row
        res = await db.execute(
            select(ResearchSessionModel).where(ResearchSessionModel.id == thread_id)
        )
        return res.scalar_one_or_none()

    async def load_turn_memory(
        self,
        db: AsyncSession,
        *,
        workspace: str,
        thread_id: UUID,
        all_prior_turns: list[TurnPair],
        workspace_anchors_count: int = 0,
        workspace_anchors_summary: str | None = None,
    ) -> MemoryContextBundle:
        """Load verbatim short-term turns and pre-persisted long-term digest for Stage 1."""
        total_prior = len(all_prior_turns)
        short_term_turns = list(all_prior_turns[-SHORT_TERM_TURNS:]) if total_prior > 0 else []

        short_term_preview: list[dict[str, Any]] = []
        base_turn_offset = total_prior - len(short_term_turns)
        for idx, turn in enumerate(short_term_turns):
            turn_num = turn.turn_number or (base_turn_offset + idx + 1)
            short_term_preview.append(
                {
                    "turn": turn_num,
                    "question": _clip(turn.question, 220),
                    "answer": _clip(turn.answer, 280),
                }
            )

        record = await self._get_thread_record(db, workspace=workspace, thread_id=thread_id)
        persisted_summary = (
            (getattr(record, "memory_summary", None) or "").strip() if record is not None else ""
        )
        persisted_turn_count = (
            int(getattr(record, "memory_summary_turn_count", 0) or 0) if record is not None else 0
        )

        if total_prior == 0 and not persisted_summary:
            return MemoryContextBundle(
                memory_mode="first_turn",
                short_term_turns=[],
                short_term_preview=[],
                long_term_digest=None,
                long_term_digest_used=False,
                workspace_anchors_count=workspace_anchors_count,
                total_prior_turns=0,
                long_term_digest_turn_count=0,
                workspace_anchors_summary=workspace_anchors_summary,
            )

        if persisted_summary:
            return MemoryContextBundle(
                memory_mode="short_and_long_term",
                short_term_turns=short_term_turns,
                short_term_preview=short_term_preview,
                long_term_digest=persisted_summary,
                long_term_digest_used=True,
                workspace_anchors_count=workspace_anchors_count,
                total_prior_turns=total_prior,
                long_term_digest_turn_count=persisted_turn_count,
                workspace_anchors_summary=workspace_anchors_summary,
            )

        if total_prior > SHORT_TERM_TURNS:
            older_turns = all_prior_turns[:-SHORT_TERM_TURNS]
            fallback_digest = self._deterministic_compact(
                existing_summary=None,
                newly_aged_turns=older_turns,
            )
            return MemoryContextBundle(
                memory_mode="short_and_long_term" if fallback_digest else "short_term_only",
                short_term_turns=short_term_turns,
                short_term_preview=short_term_preview,
                long_term_digest=fallback_digest or None,
                long_term_digest_used=bool(fallback_digest),
                workspace_anchors_count=workspace_anchors_count,
                total_prior_turns=total_prior,
                long_term_digest_turn_count=len(older_turns) if fallback_digest else 0,
                workspace_anchors_summary=workspace_anchors_summary,
            )

        return MemoryContextBundle(
            memory_mode="short_term_only",
            short_term_turns=short_term_turns,
            short_term_preview=short_term_preview,
            long_term_digest=None,
            long_term_digest_used=False,
            workspace_anchors_count=workspace_anchors_count,
            total_prior_turns=total_prior,
            long_term_digest_turn_count=0,
            workspace_anchors_summary=workspace_anchors_summary,
        )

    def build_prompt_blocks(self, bundle: MemoryContextBundle) -> str:
        """Render memory in order: Long-Term Digest -> Anchors -> Short-Term Turns."""
        blocks: list[str] = []

        if bundle.long_term_digest_used and bundle.long_term_digest:
            blocks.append(f"### Long-Term Session Memory Digest\n{bundle.long_term_digest.strip()}")

        if bundle.workspace_anchors_summary and bundle.workspace_anchors_summary.strip():
            blocks.append(
                f"### Workspace Anchors ({bundle.workspace_anchors_count})\n"
                f"{bundle.workspace_anchors_summary.strip()}"
            )

        if bundle.short_term_turns:
            turn_lines: list[str] = []
            base_offset = bundle.total_prior_turns - len(bundle.short_term_turns)
            for idx, turn in enumerate(bundle.short_term_turns):
                turn_num = turn.turn_number or max(1, base_offset + idx + 1)
                turn_lines.append(
                    f"[Turn {turn_num}]\n"
                    f"User: {turn.question.strip()}\n"
                    f"Assistant: {turn.answer.strip()}"
                )
            short_count = len(bundle.short_term_turns)
            blocks.append(
                f"### Short-Term Verbatim Recent Turns (Last {short_count} Turns)\n"
                + "\n\n".join(turn_lines)
            )

        return "\n\n".join(blocks).strip()

    async def refresh_long_term_memory_if_needed(
        self,
        db: AsyncSession,
        *,
        workspace: str,
        thread_id: UUID,
        all_turns: list[TurnPair],
        openai_client: Any | None = None,
        model: str = "gpt-6-luna",
        trace_span: Any | None = None,
    ) -> bool:
        """Compact turns older than SHORT_TERM_TURNS into rolling 4-section digest in Stage 5."""
        if len(all_turns) <= SHORT_TERM_TURNS:
            return False

        older_turns = all_turns[:-SHORT_TERM_TURNS]
        target_turn_count = len(older_turns)

        record = await self._get_thread_record(db, workspace=workspace, thread_id=thread_id)
        if record is None:
            logger.warning(
                "memory_compaction_thread_not_found",
                workspace=workspace,
                thread_id=str(thread_id),
            )
            return False

        existing_summary = (getattr(record, "memory_summary", None) or "").strip() or None
        existing_turn_count = int(getattr(record, "memory_summary_turn_count", 0) or 0)

        if existing_turn_count >= target_turn_count and existing_summary:
            return False

        newly_aged_turns = (
            older_turns[existing_turn_count:]
            if (existing_turn_count > 0 and existing_summary)
            else older_turns
        )
        if not newly_aged_turns:
            return False

        new_digest: str | None = None
        if openai_client is not None:
            new_digest = await self._compact_with_openai(
                openai_client=openai_client,
                model=model,
                workspace=workspace,
                thread_id=thread_id,
                existing_summary=existing_summary,
                newly_aged_turns=newly_aged_turns,
                start_turn_index=existing_turn_count + 1,
                target_turn_count=target_turn_count,
                trace_span=trace_span,
            )

        if not new_digest:
            new_digest = self._deterministic_compact(
                existing_summary=existing_summary,
                newly_aged_turns=newly_aged_turns,
            )

        record.memory_summary = new_digest
        record.memory_summary_turn_count = target_turn_count
        await db.commit()
        return True

    async def _compact_with_openai(
        self,
        *,
        openai_client: Any,
        model: str,
        workspace: str,
        thread_id: UUID,
        existing_summary: str | None,
        newly_aged_turns: list[TurnPair],
        start_turn_index: int,
        target_turn_count: int,
        trace_span: Any | None = None,
    ) -> str | None:
        developer_prompt = (
            "You maintain the Long-Term Memory Digest for a scholarly AI research session.\n"
            "Merge [Existing Long-Term Memory] (if any) with [Newly Aged Turns] into a concise, "
            "factual 4-section digest using EXACTLY these four headers:\n"
            f"{SECTION_CONSTRAINTS}\n"
            f"{SECTION_FINDINGS}\n"
            f"{SECTION_SCOPE}\n"
            f"{SECTION_DIRECTION}\n\n"
            "CRITICAL REVISION & OVERWRITE POLICY:\n"
            "- If a later turn updates, revises, or overwrites an earlier constraint, preference, "
            "hardware/GPU/precision budget, notation, or target scope, SUPERSEDE and REMOVE the "
            "stale/obsolete value so ONLY the latest active value appears in "
            f"{SECTION_CONSTRAINTS}.\n"
            "- NEVER retain the superseded value alongside the updated value.\n"
            "- RETAIN all unchanged earlier constraints, findings, citations, and scope items "
            "that were not overwritten.\n"
            "- Preserve metrics, equations, file paths, paper titles, and citation tags verbatim."
        )
        turn_blocks: list[str] = []
        for idx, turn in enumerate(newly_aged_turns):
            turn_num = turn.turn_number or (start_turn_index + idx)
            turn_blocks.append(
                f"[Turn {turn_num}]\n"
                f"User: {turn.question.strip()}\n"
                f"Assistant: {turn.answer.strip()}"
            )
        user_payload = (
            f"[Existing Long-Term Memory]\n{existing_summary or 'None'}\n\n"
            f"[Newly Aged Turns]\n" + "\n\n".join(turn_blocks)
        )

        tracing = self._get_tracing()
        gen_meta: dict[str, Any] = {
            "workspace": workspace,
            "thread_id": str(thread_id),
            "newly_aged_turns": len(newly_aged_turns),
            "memory_summary_turn_count": target_turn_count,
        }
        if trace_span is not None and getattr(trace_span, "trace_id", None):
            gen_meta["parent_trace_id"] = trace_span.trace_id

        with tracing.generation(
            "llm.memory_compaction",
            model=model,
            prompt_ref=PromptRef.from_text("memory_compaction_digest", developer_prompt),
            input=user_payload,
            metadata=gen_meta,
            session_id=str(thread_id),
        ) as gen_span:
            try:
                req_kwargs: dict[str, Any] = {
                    "model": model,
                    "max_output_tokens": 700,
                    "input": [
                        {"role": "developer", "content": developer_prompt},
                        {"role": "user", "content": user_payload},
                    ],
                }
                reasoning_param = build_responses_reasoning_param(model, "none")
                if reasoning_param is not None:
                    req_kwargs["reasoning"] = reasoning_param

                create_fn = openai_client.responses.create
                if inspect.iscoroutinefunction(create_fn):
                    response = await create_fn(**req_kwargs)
                elif type(openai_client).__name__ == "OpenAI":
                    response = await asyncio.to_thread(create_fn, **req_kwargs)
                else:
                    maybe_resp = create_fn(**req_kwargs)
                    response = await maybe_resp if inspect.isawaitable(maybe_resp) else maybe_resp

                usage = extract_openai_usage(response)
                if hasattr(gen_span, "set_normalized_usage"):
                    gen_span.set_normalized_usage(usage)

                raw_text = _extract_response_text(response)
                normalized = self._normalize_llm_digest(raw_text)
                if normalized:
                    if hasattr(gen_span, "set_output"):
                        gen_span.set_output(normalized)
                    return normalized
                if hasattr(gen_span, "mark_fallback"):
                    gen_span.mark_fallback(
                        reason=(
                            "Empty or malformed compaction digest from model; "
                            "using deterministic fallback."
                        ),
                        error_code="EMPTY_COMPACTION_OUTPUT",
                        level="WARNING",
                    )
            except Exception as exc:
                diagnosis = classify_ai_pipeline_error(
                    exc,
                    stage=QC_STAGE_5_VERIFY_AND_SAVE,
                    component="ConversationMemoryService.refresh_long_term_memory_if_needed",
                )
                logger.warning(
                    "memory_compaction_llm_fallback",
                    workspace=workspace,
                    thread_id=str(thread_id),
                    qc_error_category=diagnosis.qc_error_category,
                    diagnosis=diagnosis.qc_human_diagnosis,
                )
                if hasattr(gen_span, "mark_fallback"):
                    gen_span.mark_fallback(
                        reason=diagnosis.qc_human_diagnosis,
                        error_code=diagnosis.qc_error_category,
                        level="WARNING",
                    )
                if hasattr(gen_span, "set_metadata"):
                    meta = diagnosis.to_metadata()
                    meta["qc_verdict"] = "WARN_DEGRADED"
                    meta["level"] = "WARNING"
                    meta["fallback_triggered"] = True
                    gen_span.set_metadata(meta)
        return None

    def _normalize_llm_digest(self, raw_text: str) -> str | None:
        cleaned = (raw_text or "").strip()
        if not cleaned:
            return None
        if all(header in cleaned for header in DIGEST_SECTIONS):
            return cleaned
        parsed = _parse_existing_digest(cleaned)
        if not any(parsed.values()):
            return None
        return self._render_digest(
            constraints=parsed[SECTION_CONSTRAINTS],
            findings=parsed[SECTION_FINDINGS],
            scope=parsed[SECTION_SCOPE],
            direction=parsed[SECTION_DIRECTION],
        )

    def _deterministic_compact(
        self,
        *,
        existing_summary: str | None,
        newly_aged_turns: list[TurnPair],
    ) -> str:
        parsed = _parse_existing_digest(existing_summary)

        slot_constraints: dict[str, str] = {}
        general_constraints: list[str] = []
        for bullet in parsed[SECTION_CONSTRAINTS]:
            slot = _detect_constraint_slot(bullet)
            if slot is not None:
                slot_constraints[slot] = _format_slot_bullet(slot, bullet)
            elif bullet not in general_constraints:
                general_constraints.append(bullet)

        findings: list[str] = list(parsed[SECTION_FINDINGS])
        scope_items: list[str] = list(parsed[SECTION_SCOPE])
        direction_items: list[str] = list(parsed[SECTION_DIRECTION])
        superseded_values: list[str] = []

        for turn in newly_aged_turns:
            q_text = (turn.question or "").strip()
            a_text = (turn.answer or "").strip()
            combined = f"{q_text}\n{a_text}"

            # 1. Detect explicit constraint revisions (e.g., "from FP16 24GB to INT8 16GB")
            turn_revisions: list[tuple[str, str]] = []
            for pat in _REVISION_PATTERNS:
                for match in pat.finditer(q_text):
                    old_val = match.group(1).strip().strip("\"'`.,;")
                    new_val = match.group(2).strip().strip("\"'`.,;")
                    if old_val and new_val and old_val.lower() != new_val.lower():
                        turn_revisions.append((old_val, new_val))

            for old_val, new_val in turn_revisions:
                superseded_values.append(old_val)
                general_constraints = [
                    c for c in general_constraints if not _contains_ci(c, old_val)
                ]
                findings = [f for f in findings if not _contains_ci(f, old_val)]
                for existing_slot in list(slot_constraints.keys()):
                    if _contains_ci(slot_constraints[existing_slot], old_val):
                        slot_constraints.pop(existing_slot, None)

                rev_slot = _detect_constraint_slot(f"{q_text} {old_val} {new_val}")
                if rev_slot is not None:
                    slot_constraints[rev_slot] = _format_slot_bullet(rev_slot, new_val)
                else:
                    new_bullet = f"Updated preference: {new_val}"
                    if new_bullet not in general_constraints:
                        general_constraints.append(new_bullet)

            # 2. Extract non-revision constraint clauses while respecting keep-unchanged references
            for clause in _split_clauses(q_text):
                if _KEEP_REFERENCE_RE.search(clause):
                    continue
                if any(pat.search(clause) for pat in _REVISION_PATTERNS):
                    continue
                if not _CONSTRAINT_CUE_RE.search(clause):
                    continue
                # Skip pure question clauses without constraint assignment
                if clause.rstrip().endswith("?") and not _detect_constraint_slot(clause):
                    continue

                slot = _detect_constraint_slot(clause)
                if slot is not None:
                    val = _extract_slot_value(slot, clause)
                    formatted = _format_slot_bullet(slot, val)
                    slot_constraints[slot] = formatted
                else:
                    cleaned_clause = _clip(clause.rstrip(".,;"), 160)
                    if cleaned_clause and cleaned_clause not in general_constraints:
                        general_constraints.append(cleaned_clause)

            # 3. Extract established findings, numbers, equations, and citations from answer
            for sent in re.split(r"(?<=[.!?])\s+|\n+", a_text):
                cand = sent.strip().lstrip("-•* ").strip()
                if not cand or len(cand) < 8:
                    continue
                if any(_contains_ci(cand, old_v) for old_v in superseded_values):
                    continue
                if _FINDING_CUE_RE.search(cand):
                    clipped = _clip(cand, 200)
                    if clipped not in findings:
                        findings.append(clipped)

            # 4. Extract target scope tokens (papers, files, arXiv IDs)
            for scope_match in _SCOPE_TOKEN_RE.finditer(combined):
                token = scope_match.group(0).strip()
                if token and not any(s.lower() == token.lower() for s in scope_items):
                    scope_items.append(token)

            # 5. Update open thread direction to the latest aged turn (scrubbing superseded old_val)
            if q_text:
                clean_direction = q_text
                for pat in _REVISION_PATTERNS:
                    clean_direction = pat.sub(r"updated to \2", clean_direction)
                for old_v, new_v in turn_revisions:
                    if _contains_ci(clean_direction, old_v):
                        clean_direction = re.sub(
                            re.escape(old_v),
                            new_v,
                            clean_direction,
                            flags=re.IGNORECASE,
                        )
                direction_items = [_clip(clean_direction, 200)]

        # Final purge pass for any stale superseded values across all sections
        if superseded_values:
            general_constraints = [
                c
                for c in general_constraints
                if not any(_contains_ci(c, old_v) for old_v in superseded_values)
            ]
            findings = [
                f
                for f in findings
                if not any(_contains_ci(f, old_v) for old_v in superseded_values)
            ]
            direction_items = [
                d
                for d in direction_items
                if not any(_contains_ci(d, old_v) for old_v in superseded_values)
            ]

        ordered_constraints = list(slot_constraints.values()) + general_constraints
        return self._render_digest(
            constraints=ordered_constraints[:8],
            findings=findings[-8:],
            scope=scope_items[:10],
            direction=direction_items[-2:],
        )

    def _render_digest(
        self,
        *,
        constraints: list[str],
        findings: list[str],
        scope: list[str],
        direction: list[str],
    ) -> str:
        def _fmt_section(header: str, items: list[str]) -> str:
            if not items:
                return f"{header}\n- None recorded yet."
            lines = "\n".join(f"- {item}" for item in items)
            return f"{header}\n{lines}"

        return "\n\n".join(
            [
                _fmt_section(SECTION_CONSTRAINTS, constraints),
                _fmt_section(SECTION_FINDINGS, findings),
                _fmt_section(SECTION_SCOPE, scope),
                _fmt_section(SECTION_DIRECTION, direction),
            ]
        )
