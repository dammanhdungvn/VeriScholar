"""TDD tests for Study Studio unified [1..N] note citation indexing and developer prompt rubrics."""

from __future__ import annotations

from uuid import uuid4

import pytest
from api.db.models.chunk import DocumentChunkModel
from api.db.models.document import DocumentModel
from api.db.models.note import ResearchNoteModel
from api.db.models.user import UserModel
from api.schemas.study import SynthesisConfigRequest
from api.services.study_assistant_service import (
    _FORMAT_RUBRICS,
    StudyAssistantService,
    _build_developer_prompt,
    _build_user_turn_content,
)
from sqlalchemy.ext.asyncio import AsyncSession


@pytest.mark.asyncio
async def test_build_user_turn_content_numbers_notes_1_to_n_and_passages_n_plus_1(
    db_session: AsyncSession,
) -> None:
    """Layer 1 notes are [1]..[3] (research_note) and Layer 2 passages are [4]..[7] (library_pdf)."""
    user = UserModel(
        id=uuid4(),
        email=f"notes_idx_{uuid4().hex[:8]}@vnu.edu.vn",
        hashed_password="pw",
        full_name="Notes Alignment Scholar",
        role="scholar",
        is_active=True,
    )
    db_session.add(user)
    await db_session.flush()

    doc = DocumentModel(
        id=uuid4(),
        user_id=user.id,
        filename="graph_ml_survey.pdf",
        title="Graph Neural Networks Foundations",
        authors=["Thomas Kipf", "Petar Veličković", "Keyulu Xu"],
        publication_year=2019,
        content_hash=f"notes_align_{uuid4().hex[:10]}",
        file_size_bytes=4096,
        status="ready",
        is_persistent=True,
    )
    db_session.add(doc)
    await db_session.flush()

    chunks = [
        DocumentChunkModel(
            id=uuid4(),
            user_id=user.id,
            document_id=doc.id,
            chunk_index=i,
            page_number=i + 1,
            content=(
                f"Graph passage {i + 1}: spectral renormalization, masked attention, and 1-WL sum+MLP "
                "neighborhood aggregation properties."
            ),
            bounding_boxes=[[50.0, 100.0 + i * 20, 500.0, 140.0 + i * 20]],
            token_count=24,
        )
        for i in range(4)
    ]
    db_session.add_all(chunks)

    notes = [
        ResearchNoteModel(
            id=uuid4(),
            user_id=user.id,
            document_id=doc.id,
            chunk_id=chunks[idx].id,
            selected_text=f"Selected excerpt {idx + 1} about graph aggregation.",
            user_note=f"Researcher memo {idx + 1} on WL expressivity.",
            page_number=idx + 1,
            bounding_boxes=[[50.0, 100.0, 500.0, 130.0]],
            tags=[f"tag-{idx + 1}"],
            frozen_snapshot={
                "document_title": doc.title,
                "authors": doc.authors,
                "year": 2019,
            },
            is_source_detached=False,
        )
        for idx in range(3)
    ]
    db_session.add_all(notes)
    await db_session.commit()

    service = StudyAssistantService(db=db_session)
    context = await service._retrieve_dual_layer_context(
        db=db_session,
        user_id=user.id,
        query="Create 3 quiz questions covering spectral renormalization, attention, and 1-WL",
        selected_note_ids=[str(n.id) for n in notes],
        top_k=4,
    )

    assert len(context.notes) == 3
    assert len(context.chunks) >= 4

    # Verify source_attributions indices 1..3 are research_note and 4..7 are library_pdf
    assert [a["index"] for a in context.source_attributions[:7]] == [1, 2, 3, 4, 5, 6, 7]
    for idx in range(3):
        assert context.source_attributions[idx]["source_type"] == "research_note"
        assert context.source_attributions[idx]["note_id"] == str(notes[idx].id)
    for idx in range(3, 7):
        assert context.source_attributions[idx]["source_type"] == "library_pdf"
        assert context.source_attributions[idx]["chunk_id"]

    prompt_text = _build_user_turn_content("Synthesize quiz questions", context)
    assert "[1] (Selected Note 1 — Graph Neural Networks Foundations" in prompt_text
    assert "[2] (Selected Note 2 — Graph Neural Networks Foundations" in prompt_text
    assert "[3] (Selected Note 3 — Graph Neural Networks Foundations" in prompt_text
    assert "[Note 1]" not in prompt_text

    assert "[4] (Supporting PDF Passage — Graph Neural Networks Foundations" in prompt_text
    assert "[5] (Supporting PDF Passage — Graph Neural Networks Foundations" in prompt_text
    assert "[6] (Supporting PDF Passage — Graph Neural Networks Foundations" in prompt_text
    assert "[7] (Supporting PDF Passage — Graph Neural Networks Foundations" in prompt_text


def test_study_developer_prompt_enforces_note_citations_memo_detached_and_exact_quiz_count() -> (
    None
):
    """Developer prompt & rubrics enforce [1]..[N] citations, Memo reading, accurate confirmation, detached notice, and exact K counts."""
    conv_prompt = _build_developer_prompt(None)
    quiz_cfg = SynthesisConfigRequest(
        format_type="active_recall",
        depth="balanced",
        language="en",
    )
    quiz_prompt = _build_developer_prompt(quiz_cfg)

    for prompt in (conv_prompt, quiz_prompt):
        assert "[1]..[N]" in prompt
        assert "[N+1]..[N+M]" in prompt
        assert "Researcher Memo" in prompt
        assert "Verbatim Quote" in prompt
        assert "[source_detached]" in prompt
        lower = prompt.lower()
        assert "confirm" in lower and ("nitpick" in lower or "false" in lower)
        assert "detached" in lower and ("unavailable" in lower or "uncached" in lower)
        assert "exact" in lower and ("count" in lower or "k " in lower)

    assert "quiz" in _FORMAT_RUBRICS
    assert "exact" in _FORMAT_RUBRICS["quiz"].lower()
    assert "[1]..[N]" in _FORMAT_RUBRICS["quiz"]
    assert "exact" in _FORMAT_RUBRICS["active_recall"].lower()


@pytest.mark.asyncio
async def test_detached_note_attribution_gets_index_1_without_pdf_chunks(
    db_session: AsyncSession,
) -> None:
    """Detached notes (document_id=None) get [1] research_note attribution and [source_detached]."""
    user = UserModel(
        id=uuid4(),
        email=f"notes_det_{uuid4().hex[:8]}@vnu.edu.vn",
        hashed_password="pw",
        full_name="Detached Scholar",
        role="scholar",
        is_active=True,
    )
    db_session.add(user)
    await db_session.flush()

    note = ResearchNoteModel(
        id=uuid4(),
        user_id=user.id,
        document_id=None,
        chunk_id=None,
        selected_text="DDPM parameterizes the reverse process by predicting epsilon_theta(x_t, t).",
        user_note="Frozen snapshot note on U-Net noise prediction.",
        page_number=4,
        bounding_boxes=[],
        tags=["ddpm"],
        frozen_snapshot={
            "document_title": "Denoising Diffusion Probabilistic Models",
            "authors": ["Jonathan Ho"],
            "year": 2020,
        },
        is_source_detached=True,
    )
    db_session.add(note)
    await db_session.commit()

    service = StudyAssistantService(db=db_session)
    context = await service._retrieve_dual_layer_context(
        db=db_session,
        user_id=user.id,
        query="What loss parameterization does DDPM record?",
        selected_note_ids=[str(note.id)],
    )

    assert len(context.notes) == 1
    assert len(context.chunks) == 0
    assert len(context.source_attributions) == 1
    attr = context.source_attributions[0]
    assert attr["index"] == 1
    assert attr["source_type"] == "research_note"
    assert attr["is_source_detached"] is True
    assert attr["document_title"] == "Denoising Diffusion Probabilistic Models"

    user_turn = _build_user_turn_content("What loss parameterization does DDPM record?", context)
    assert "[1] (Selected Note 1 — Denoising Diffusion Probabilistic Models" in user_turn
    assert "[source_detached]" in user_turn
