"""Application service for cross-paper Research Note synthesis & study digests."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from unittest.mock import Mock
from uuid import UUID, uuid4

import structlog
from api.adapters.mock_llm import (
    resolve_openai_key_for_user,
    should_use_mock_llm,
)
from api.agents.openai_reasoning import build_responses_reasoning_param
from api.core.config import get_openai_dispatch_params, resolve_openai_model, settings
from api.db.models.note import ResearchNoteModel
from api.schemas.note import (
    InteractiveBadgeResponse,
    NoteSynthesisResponse,
    SynthesizeNotesRequest,
)
from api.services.ai_tracing_service import (
    AITracingService,
    PromptRef,
    build_trace_tags,
    extract_openai_usage,
    get_ai_tracing_service,
)
from api.services.openai_client_factory import create_async_openai_client
from core.domain.exceptions import NoteNotFoundError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

logger = structlog.get_logger("api.services.note_synthesis")

_MODE_ALIASES: dict[str, str] = {
    "study_guide": "concept_lesson",
    "active_recall": "active_recall_quiz",
}

_MODE_RUBRICS: dict[str, str] = {
    "concept_lesson": (
        "Mode: concept_lesson (Concept Study Guide).\n"
        "- Synthesize the selected notes into a cohesive, crystal-clear conceptual lesson.\n"
        "- Unify mathematical notation and symbol definitions across papers.\n"
        "- Highlight core intuitions, mechanism flow, and practical takeaways.\n"
        "- Anchor every claim inline with [Badge:N]."
    ),
    "literature_review": (
        "Mode: literature_review (Cross-Paper Literature Review).\n"
        "- Organize chronologically and thematically across the cited sources.\n"
        "- Compare methodological choices, assumptions, and empirical trade-offs.\n"
        "- Produce scholarly prose suitable for a Related Work section, citing [Badge:N]."
    ),
    "research_gap": (
        "Mode: research_gap (Research Gaps & Open Questions).\n"
        "- Identify unresolved limitations, conflicting findings, scalability bottlenecks, "
        "and missing evaluation axes across the notes.\n"
        "- Propose concrete, verifiable hypotheses or follow-up directions anchored with [Badge:N]."
    ),
    "active_recall_quiz": (
        "Mode: active_recall_quiz (Active Recall Quiz).\n"
        "- Generate 3 to 5 deep conceptual active-recall questions testing first-principles "
        "understanding rather than rote memorization.\n"
        "- Put each reference answer inside a collapsible HTML <details><summary>...</summary>"
        "...</details> block strictly grounded in [Badge:N]."
    ),
    "lab_brief": (
        "Mode: lab_brief (3-Minute Lab Meeting Brief).\n"
        "- Deliver a crisp executive briefing readable in 3 minutes (Key Takeaways, "
        "Method Comparison, Action Items).\n"
        "- Include a ready-to-copy ```latex ... ``` snippet summarizing the core "
        "evidence with [Badge:N]."
    ),
}

_DEFAULT_TITLES_VI: dict[str, str] = {
    "concept_lesson": "Bài học Tổng hợp Tri thức",
    "literature_review": "Tổng quan Tài liệu Chuyên đề",
    "research_gap": "Phân tích Khoảng trống Nghiên cứu",
    "active_recall_quiz": "Bộ Câu hỏi Active Recall",
    "lab_brief": "Tóm tắt Thảo luận Lab (3 phút)",
}

_DEFAULT_TITLES_EN: dict[str, str] = {
    "concept_lesson": "Conceptual Study Guide",
    "literature_review": "Cross-Paper Literature Review",
    "research_gap": "Research Gaps & Open Questions",
    "active_recall_quiz": "Active Recall Practice Quiz",
    "lab_brief": "3-Minute Lab Meeting Brief",
}


def _get_configured_attr(obj: Any, attr: str) -> Any:
    """Inspect attribute on real objects or Mocks without mutating _mock_children."""
    if obj is None:
        return None
    if isinstance(obj, Mock):
        children = getattr(obj, "_mock_children", {})
        if attr in children:
            return children[attr]
        obj_dict = getattr(obj, "__dict__", {})
        if attr in obj_dict:
            return obj_dict[attr]
        return None
    return getattr(obj, attr, None)


def _normalize_mode(raw_mode: str) -> str:
    return _MODE_ALIASES.get(raw_mode, raw_mode)


def _build_static_developer_prompt(canonical_mode: str, language: str) -> str:
    """Build an immutable static developer prompt prefix keyed strictly by (mode, language)."""
    rubric = _MODE_RUBRICS.get(canonical_mode, _MODE_RUBRICS["concept_lesson"])
    lang_norm = language.strip().lower()
    if lang_norm.startswith("en"):
        lang_instruction = (
            "Write in clear, rigorous academic English. Preserve standard CS/AI terminology."
        )
    elif lang_norm.startswith("vi"):
        lang_instruction = (
            "Write in natural, clear Vietnamese academic prose while preserving standard "
            "international CS/AI terms (Transformer, Attention, LoRA, RAG, KV-Cache, PyTorch)."
        )
    else:
        lang_instruction = f"Write in language '{language}' with rigorous scholarly clarity."

    return (
        "You are VeriScholar's Academic Knowledge Synthesizer — a pedagogical tutor and causal "
        "memory mapper (never a nitpicking paper reviewer).\n"
        "Strict Grounding Rules:\n"
        "1. Rely strictly on the user-provided research notes and frozen evidence snapshots.\n"
        "2. Cite evidence inline using exact badge markers [Badge:1], [Badge:2], ..., [Badge:k] "
        "matching the numbered badges in the prompt.\n"
        "3. Never fabricate citations, equations, or experimental numbers absent from the notes.\n"
        "4. Output clean GitHub-Flavored Markdown.\n\n"
        f"{rubric}\n\n"
        f"Language Directive: {lang_instruction}"
    )


def _extract_note_source_meta(note: ResearchNoteModel) -> tuple[str, list[str], int | None]:
    """Extract document title, authors, and year from live document or frozen_snapshot."""
    snapshot = note.frozen_snapshot if isinstance(note.frozen_snapshot, dict) else {}
    doc = getattr(note, "document", None)

    doc_title: str | None = None
    authors: list[str] = []
    year: int | None = None

    if doc is not None:
        doc_title = getattr(doc, "title", None) or getattr(doc, "filename", None)
        authors = list(getattr(doc, "authors", None) or [])
        year = getattr(doc, "publication_year", None)

    if not doc_title:
        doc_title = (
            snapshot.get("document_title")
            or snapshot.get("paper_title")
            or "Untitled Research Source"
        )
    if not authors and isinstance(snapshot.get("authors"), list):
        authors = [str(a) for a in snapshot["authors"] if a]
    if year is None and snapshot.get("year") is not None:
        try:
            year = int(snapshot["year"])
        except (TypeError, ValueError):
            year = None

    return str(doc_title), authors, year


def _build_user_prompt(
    notes: list[ResearchNoteModel],
    badges: list[InteractiveBadgeResponse],
    target_title: str | None,
    canonical_mode: str,
) -> str:
    """Assemble per-request dynamic notes payload placed in input[1] (user message)."""
    lines: list[str] = [f"Synthesis Mode: {canonical_mode}"]
    if target_title and target_title.strip():
        lines.append(f"Requested Title: {target_title.strip()}")
    lines.append(f"Selected Evidence Notes ({len(notes)}):")

    for idx, (note, badge) in enumerate(zip(notes, badges, strict=True), start=1):
        doc_title, authors, year = _extract_note_source_meta(note)
        author_str = ", ".join(authors[:4]) if authors else "Unknown authors"
        year_str = str(year) if year is not None else "n.d."
        detached_tag = " [source_detached]" if badge.is_source_detached else ""
        tags_str = ", ".join(note.tags or []) or "none"

        lines.append(
            f"\n[Badge:{idx}] ({doc_title} | {author_str} | {year_str} "
            f"| p.{badge.page_number}{detached_tag})\n"
            f"- Quote: {badge.quote_text}\n"
            f"- Researcher Memo: {note.user_note or '(none)'}\n"
            f"- Tags: {tags_str}"
        )

    return "\n".join(lines)


def _build_fallback_markdown(
    canonical_mode: str,
    language: str,
    notes: list[ResearchNoteModel],
    badges: list[InteractiveBadgeResponse],
    title: str,
) -> str:
    """Produce deterministic, badge-grounded Markdown when offline or no LLM key is available."""
    is_en = language.strip().lower().startswith("en")
    evidence_bullets: list[str] = []
    for idx, (note, badge) in enumerate(zip(notes, badges, strict=True), start=1):
        doc_title, _authors, year = _extract_note_source_meta(note)
        year_part = f" ({year})" if year is not None else ""
        memo_text = note.user_note.strip() if note.user_note else ""
        memo_part = f" — {memo_text}" if memo_text else ""
        snippet = badge.quote_text.strip().replace("\n", " ")
        if len(snippet) > 220:
            snippet = snippet[:217] + "..."
        evidence_bullets.append(
            f"- **{doc_title}{year_part}, p.{badge.page_number}** "
            f'[Badge:{idx}]: "{snippet}"{memo_part}'
        )
    evidence_block = "\n".join(evidence_bullets)

    if canonical_mode == "active_recall_quiz":
        qa_blocks: list[str] = []
        for idx, (note, badge) in enumerate(zip(notes[:5], badges[:5], strict=True), start=1):
            doc_title, _authors, _year = _extract_note_source_meta(note)
            memo = note.user_note.strip() if note.user_note and note.user_note.strip() else ""
            if is_en:
                q_line = (
                    f"### Question {idx}: What core principle or mechanism from *{doc_title}* "
                    f"(p.{badge.page_number}) supports the selected evidence?"
                )
                summary_label = "Show reference answer"
                answer_body = f"{badge.quote_text.strip()} [Badge:{idx}]" + (
                    f"\n\n*Note:* {memo}" if memo else ""
                )
            else:
                q_line = (
                    f"### Câu hỏi {idx}: Nguyên lý hoặc cơ chế cốt lõi nào trong *{doc_title}* "
                    f"(trang {badge.page_number}) giải thích cho nhận định đã trích dẫn?"
                )
                summary_label = "Xem đáp án tham chiếu"
                answer_body = f"{badge.quote_text.strip()} [Badge:{idx}]" + (
                    f"\n\n*Ghi chú cá nhân:* {memo}" if memo else ""
                )
            qa_blocks.append(
                f"{q_line}\n\n<details>\n<summary>{summary_label}</summary>\n\n{answer_body}\n\n</details>"
            )
        header = f"## {title}\n\n"
        return header + "\n\n".join(qa_blocks)

    if canonical_mode == "lab_brief":
        cite_refs = " ".join(f"[Badge:{i}]" for i in range(1, len(badges) + 1))
        first_quote = badges[0].quote_text.strip().replace("\n", " ") if badges else ""
        if is_en:
            return (
                f"## {title}\n\n"
                f"### 3-Minute Executive Summary\n"
                f"Synthesized across {len(notes)} curated note(s) {cite_refs}.\n\n"
                f"### Grounded Evidence\n{evidence_block}\n\n"
                f"### Ready-to-Copy LaTeX Snippet\n"
                f"```latex\n"
                f"\\paragraph{{Key Observation.}} {first_quote}\n"
                f"```"
            )
        return (
            f"## {title}\n\n"
            f"### Tóm tắt nhanh (3 phút)\n"
            f"Tổng hợp từ {len(notes)} ghi chú nghiên cứu đã chọn {cite_refs}.\n\n"
            f"### Bằng chứng đối chiếu\n{evidence_block}\n\n"
            f"### Đoạn LaTeX sẵn sàng sao chép\n"
            f"```latex\n"
            f"\\paragraph{{Key Observation.}} {first_quote}\n"
            f"```"
        )

    if canonical_mode == "literature_review":
        cite_refs = " ".join(f"[Badge:{i}]" for i in range(1, len(badges) + 1))
        if is_en:
            return (
                f"## {title}\n\n"
                f"### Thematic Synthesis\n"
                f"Across the {len(notes)} selected evidence notes {cite_refs}, prior studies "
                f"establish complementary mechanisms and trade-offs.\n\n"
                f"### Cross-Paper Evidence Matrix\n{evidence_block}"
            )
        return (
            f"## {title}\n\n"
            f"### Tổng quan Theo Chủ đề\n"
            f"Đối chiếu qua {len(notes)} ghi chú dẫn chứng đã chọn {cite_refs} cho thấy các "
            f"hướng tiếp cận bổ trợ lẫn nhau về cơ chế và hiệu năng.\n\n"
            f"### Chi tiết Bằng chứng Liên bài báo\n{evidence_block}"
        )

    if canonical_mode == "research_gap":
        cite_refs = " ".join(f"[Badge:{i}]" for i in range(1, len(badges) + 1))
        if is_en:
            return (
                f"## {title}\n\n"
                f"### Identified Research Gaps & Open Questions\n"
                f"Based on the {len(notes)} annotated excerpts {cite_refs}, key open directions "
                f"center on assumptions, generalization, and empirical boundaries.\n\n"
                f"### Anchored Evidence\n{evidence_block}"
            )
        return (
            f"## {title}\n\n"
            f"### Khoảng trống Nghiên cứu & Câu hỏi Mở\n"
            f"Từ {len(notes)} trích dẫn và nhận xét cá nhân {cite_refs}, các hướng nghiên cứu "
            f"tiếp theo tập trung vào giới hạn giả định, chi phí tính toán và khả năng mở rộng.\n\n"
            f"### Dẫn chứng Neo\n{evidence_block}"
        )

    # concept_lesson (default)
    cite_refs = " ".join(f"[Badge:{i}]" for i in range(1, len(badges) + 1))
    if is_en:
        return (
            f"## {title}\n\n"
            f"### Core Concept Synthesis\n"
            f"Unified conceptual digest built from {len(notes)} selected note(s) {cite_refs}.\n\n"
            f"### Evidence & Intuitions\n{evidence_block}"
        )
    return (
        f"## {title}\n\n"
        f"### Tổng hợp Khái niệm Cốt lõi\n"
        f"Bài học hệ thống hóa từ {len(notes)} ghi chú nghiên cứu đã chọn {cite_refs}.\n\n"
        f"### Bằng chứng & Diễn giải Chi tiết\n{evidence_block}"
    )


class NoteSynthesisService:
    """Orchestrates cross-paper Research Note synthesis with GPT-6 Prompt Caching & Langfuse."""

    def __init__(
        self,
        db: AsyncSession,
        openai_client: Any = None,
        ai_tracing: AITracingService | None = None,
    ) -> None:
        self.db = db
        self.openai_client = openai_client
        self.ai_tracing = ai_tracing or get_ai_tracing_service()

    async def _resolve_client(self, user_id: UUID) -> Any:
        if self.openai_client is not None:
            return self.openai_client

        effective_key = await resolve_openai_key_for_user(user_id=user_id, db=self.db)
        if should_use_mock_llm(effective_key):
            return None

        if effective_key:
            is_test_dummy = getattr(settings, "ENVIRONMENT", "") == "test" and (
                effective_key == "sk-mock-key-for-unit-tests"
            )
            if not is_test_dummy:
                try:
                    return create_async_openai_client(
                        api_key=effective_key,
                        base_url=getattr(settings, "OPENAI_BASE_URL", None),
                    )
                except Exception as exc:
                    logger.warning(
                        "note_synthesis_openai_client_init_failed",
                        user_id=str(user_id),
                        error=str(exc),
                    )
        return None

    async def synthesize_notes(
        self,
        user_id: UUID,
        req: SynthesizeNotesRequest,
    ) -> NoteSynthesisResponse:
        """Synthesize selected user notes into a structured study artifact with citation badges."""
        canonical_mode = _normalize_mode(req.mode)
        language = (req.language or "vi").strip() or "vi"
        requested_ids = list(dict.fromkeys(req.note_ids))

        stmt = select(ResearchNoteModel).where(
            ResearchNoteModel.user_id == user_id,
            ResearchNoteModel.id.in_(requested_ids),
        )
        res = await self.db.execute(stmt)
        fetched_notes = list(res.scalars().all())
        if not fetched_notes:
            raise NoteNotFoundError(
                "Không tìm thấy ghi chú hợp lệ thuộc quyền sở hữu của bạn để tổng hợp."
            )

        by_id = {n.id: n for n in fetched_notes}
        ordered_notes: list[ResearchNoteModel] = [
            by_id[nid] for nid in requested_ids if nid in by_id
        ]
        for note in fetched_notes:
            if note not in ordered_notes:
                ordered_notes.append(note)

        badges: list[InteractiveBadgeResponse] = []
        for idx, note in enumerate(ordered_notes, start=1):
            snapshot = note.frozen_snapshot if isinstance(note.frozen_snapshot, dict) else {}
            bboxes = list(note.bounding_boxes or snapshot.get("bounding_boxes") or [])
            quote = note.selected_text or str(snapshot.get("selected_text") or "")
            page_num = note.page_number or int(snapshot.get("page_number") or 1)
            badges.append(
                InteractiveBadgeResponse(
                    badge_id=f"badge_{idx}",
                    note_id=note.id,
                    document_id=note.document_id,
                    citation_label=f"[{idx}]",
                    page_number=page_num,
                    bounding_boxes=bboxes,
                    quote_text=quote,
                    is_source_detached=bool(getattr(note, "is_source_detached", False)),
                )
            )

        is_en = language.lower().startswith("en")
        default_titles = _DEFAULT_TITLES_EN if is_en else _DEFAULT_TITLES_VI
        title = (
            req.target_title.strip()
            if req.target_title and req.target_title.strip()
            else default_titles.get(canonical_mode, default_titles["concept_lesson"])
        )

        effective_model = resolve_openai_model(req.model or getattr(settings, "OPENAI_MODEL", None))
        effective_effort = (
            req.reasoning_effort
            if req.reasoning_effort is not None
            else getattr(settings, "REASONING_EFFORT", None)
        )
        dispatch_params = get_openai_dispatch_params(
            effective_model,
            reasoning_effort=effective_effort,
        )
        static_prompt = _build_static_developer_prompt(canonical_mode, language)
        user_prompt = _build_user_prompt(ordered_notes, badges, title, canonical_mode)
        cache_key = f"verischolar:notes:{canonical_mode}:{language.lower()}"

        markdown_content = ""
        used_llm = False
        fallback_reason: str | None = None
        fallback_error_code: str | None = None

        with self.ai_tracing.trace(
            name="notes_synthesize",
            user_id=user_id,
            tags=build_trace_tags(workspace="notes", model=effective_model),
            metadata={
                "workspace": "notes",
                "feature": "notes_synthesize",
                "mode": canonical_mode,
                "language": language,
                "note_count": len(ordered_notes),
                "model": effective_model,
            },
            input={
                "note_ids": [str(n.id) for n in ordered_notes],
                "mode": canonical_mode,
                "language": language,
            },
        ) as root_trace:
            client = await self._resolve_client(user_id)
            if client is not None:
                resp_obj = _get_configured_attr(client, "responses")
                resp_create = _get_configured_attr(resp_obj, "create")
                has_responses = bool(
                    resp_obj is not None
                    and (
                        resp_create is not None
                        if isinstance(resp_obj, Mock)
                        else callable(resp_create)
                    )
                )

                create_chat_fn = None
                chat_obj = _get_configured_attr(client, "chat")
                comp_obj = _get_configured_attr(chat_obj, "completions")
                chat_create = _get_configured_attr(comp_obj, "create")
                if chat_create is not None and (
                    isinstance(comp_obj, Mock) or callable(chat_create)
                ):
                    create_chat_fn = chat_create
                else:
                    legacy_chat_create = _get_configured_attr(client, "chat_completions_create")
                    if legacy_chat_create is not None and (
                        isinstance(client, Mock) or callable(legacy_chat_create)
                    ):
                        create_chat_fn = legacy_chat_create

                if has_responses or create_chat_fn is not None:
                    with self.ai_tracing.generation(
                        name="notes.synthesize.generate",
                        model=effective_model,
                        prompt_ref=PromptRef.from_text(
                            f"notes_synthesize_{canonical_mode}",
                            static_prompt,
                        ),
                        input={
                            "mode": canonical_mode,
                            "language": language,
                            "note_count": len(ordered_notes),
                        },
                        metadata={
                            "workspace": "notes",
                            "feature": "notes_synthesize",
                            "mode": canonical_mode,
                            "language": language,
                        },
                    ) as gen_span:
                        try:
                            content: str | None = None
                            resp: Any = None
                            if has_responses:
                                resp_input = [
                                    {"role": "developer", "content": static_prompt},
                                    {"role": "user", "content": user_prompt},
                                ]
                                resp_kwargs: dict[str, Any] = {
                                    "model": effective_model,
                                    "input": resp_input,
                                    "prompt_cache_key": cache_key,
                                }
                                reasoning_param = build_responses_reasoning_param(
                                    effective_model, effective_effort
                                )
                                if reasoning_param is not None:
                                    resp_kwargs["reasoning"] = reasoning_param
                                elif "temperature" in dispatch_params:
                                    resp_kwargs["temperature"] = dispatch_params["temperature"]

                                resp = await resp_create(**resp_kwargs)
                                content = getattr(resp, "output_text", None)
                                if not content and isinstance(resp, dict):
                                    content = resp.get("output_text")
                            elif create_chat_fn is not None:
                                chat_kwargs: dict[str, Any] = {
                                    "model": effective_model,
                                    "messages": [
                                        {"role": "system", "content": static_prompt},
                                        {"role": "user", "content": user_prompt},
                                    ],
                                    **dispatch_params,
                                }
                                resp = await create_chat_fn(**chat_kwargs)
                                choices = getattr(resp, "choices", None) or (
                                    resp.get("choices") if isinstance(resp, dict) else []
                                )
                                if choices:
                                    first_choice = choices[0]
                                    c_msg = getattr(first_choice, "message", None) or (
                                        first_choice.get("message")
                                        if isinstance(first_choice, dict)
                                        else None
                                    )
                                    content = getattr(c_msg, "content", None) or (
                                        c_msg.get("content") if isinstance(c_msg, dict) else None
                                    )

                            if resp is not None:
                                usage = extract_openai_usage(resp)
                                if hasattr(gen_span, "set_normalized_usage"):
                                    gen_span.set_normalized_usage(usage)

                            if isinstance(content, str) and content.strip():
                                markdown_content = content.strip()
                                gen_span.set_output(markdown_content)
                                used_llm = True
                            else:
                                fallback_reason = "empty_llm_output"
                                fallback_error_code = "EMPTY_SYNTHESIS_OUTPUT"
                        except Exception as exc:
                            if hasattr(gen_span, "record_exception"):
                                gen_span.record_exception(exc)
                            logger.warning(
                                "note_synthesis_llm_failed_fallback",
                                user_id=str(user_id),
                                mode=canonical_mode,
                                error=str(exc),
                            )
                            fallback_reason = f"llm_call_failed: {type(exc).__name__}"
                            fallback_error_code = "LLM_SYNTHESIS_ERROR"
                else:
                    fallback_reason = "unsupported_client_interface"
                    fallback_error_code = "NO_LLM_INTERFACE"
            else:
                if (
                    getattr(settings, "ENVIRONMENT", "") != "production"
                    and str(getattr(settings, "LLM_PROVIDER", "")).lower() == "mock"
                ):
                    fallback_reason = "zero_key_mock_mode"
                    fallback_error_code = "ZERO_KEY_MOCK_MODE"
                else:
                    fallback_reason = "offline_or_missing_api_key"
                    fallback_error_code = "OFFLINE_FALLBACK"

            if not used_llm:
                if hasattr(root_trace, "mark_fallback"):
                    root_trace.mark_fallback(
                        reason=fallback_reason or "offline_fallback",
                        error_code=fallback_error_code,
                    )
                markdown_content = _build_fallback_markdown(
                    canonical_mode=canonical_mode,
                    language=language,
                    notes=ordered_notes,
                    badges=badges,
                    title=title,
                )

            root_trace.set_output(
                {
                    "title": title,
                    "mode": canonical_mode,
                    "badge_count": len(badges),
                    "used_llm": used_llm,
                }
            )

        now = datetime.now(timezone.utc)
        return NoteSynthesisResponse(
            id=uuid4(),
            title=title,
            mode=canonical_mode,
            language=language,
            markdown_content=markdown_content,
            interactive_badges=badges,
            source_note_ids=[n.id for n in ordered_notes],
            created_at=now,
            updated_at=now,
        )
