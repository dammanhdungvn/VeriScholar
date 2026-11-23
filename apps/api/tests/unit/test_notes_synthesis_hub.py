"""Tests for Task 5: Cross-folder Note listing & POST /api/v1/notes:synthesize."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from api import app
from api.core.config import settings
from api.db.models.document import DocumentModel
from api.db.models.folder import FolderModel
from api.db.models.note import ResearchNoteModel
from api.db.models.user import UserModel
from api.deps import get_note_synthesis_service
from api.schemas.note import CreateNoteRequest, NoteListItemResponse, SynthesizeNotesRequest
from api.services.ai_tracing_service import AITracingService
from api.services.auth_service import AuthService
from api.services.note_service import NoteService
from api.services.note_synthesis_service import NoteSynthesisService
from core.domain.exceptions import NoteNotFoundError
from httpx import AsyncClient
from pydantic import SecretStr, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession


@pytest_asyncio.fixture
async def current_user(auth_headers: dict[str, str], db_session: AsyncSession) -> UserModel:
    """Resolve UserModel for current test auth session."""
    token = auth_headers["Authorization"].split(" ")[1]
    claims = AuthService.decode_token(token)
    user_id = UUID(claims["sub"])
    user = await db_session.get(UserModel, user_id)
    assert user is not None
    return user


class _RecordingSpan:
    def __init__(self, kind: str, name: str, kwargs: dict) -> None:
        self.kind = kind
        self.name = name
        self.kwargs = kwargs
        self.outputs: list[object] = []
        self.metadata_updates: list[dict] = []
        self.usages: list[object] = []
        self.fallbacks: list[dict] = []
        self.exceptions: list[Exception] = []

    def __enter__(self) -> _RecordingSpan:
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> bool:
        return False

    def set_output(self, data: object) -> None:
        self.outputs.append(data)

    def set_metadata(self, metadata: dict) -> None:
        self.metadata_updates.append(metadata)

    def set_normalized_usage(self, usage: object) -> None:
        self.usages.append(usage)

    def mark_fallback(
        self,
        reason: str,
        error_code: str | None = None,
        level: str = "WARNING",
    ) -> None:
        self.fallbacks.append({"reason": reason, "error_code": error_code, "level": level})

    def record_exception(self, exc: Exception) -> None:
        self.exceptions.append(exc)


class _RecordingTracing:
    def __init__(self) -> None:
        self.traces: list[_RecordingSpan] = []
        self.generations: list[_RecordingSpan] = []

    def trace(self, name: str, **kwargs) -> _RecordingSpan:
        span = _RecordingSpan("trace", name, kwargs)
        self.traces.append(span)
        return span

    def generation(self, name: str, **kwargs) -> _RecordingSpan:
        span = _RecordingSpan("generation", name, kwargs)
        self.generations.append(span)
        return span


# ==============================================================================
# 1. Cross-Folder & Detached Note Listing (DB + Endpoint)
# ==============================================================================


@pytest.mark.asyncio
async def test_list_notes_returns_bbox_folder_id_and_filters_descendants_and_detached(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """GET /api/v1/notes returns bounding_boxes & folder_id, traverses subfolders, and keeps detached notes."""
    parent_folder = FolderModel(id=uuid4(), user_id=current_user.id, name="LLM Systems")
    child_folder = FolderModel(
        id=uuid4(),
        user_id=current_user.id,
        name="Attention Kernels",
        parent_id=parent_folder.id,
    )
    other_folder = FolderModel(id=uuid4(), user_id=current_user.id, name="Unrelated Bio")

    doc_parent = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        folder_id=parent_folder.id,
        filename="vaswani2017.pdf",
        title="Attention Is All You Need",
        authors=["Ashish Vaswani"],
        publication_year=2017,
        content_hash=f"h_{uuid4().hex[:8]}",
        file_size_bytes=1000,
        status="ready",
        is_persistent=True,
    )
    doc_child = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        folder_id=child_folder.id,
        filename="flashattention.pdf",
        title="FlashAttention",
        authors=["Tri Dao"],
        publication_year=2022,
        content_hash=f"h_{uuid4().hex[:8]}",
        file_size_bytes=2000,
        status="ready",
        is_persistent=True,
    )
    doc_other = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        folder_id=other_folder.id,
        filename="alphafold.pdf",
        title="AlphaFold",
        content_hash=f"h_{uuid4().hex[:8]}",
        file_size_bytes=1500,
        status="ready",
        is_persistent=True,
    )

    db_session.add_all(
        [parent_folder, child_folder, other_folder, doc_parent, doc_child, doc_other]
    )
    await db_session.commit()

    note_svc = NoteService(db=db_session)
    bbox_parent = [[0.1, 0.2, 0.4, 0.3, 4]]
    bbox_child = [[0.15, 0.25, 0.5, 0.35, 2]]

    n_parent = await note_svc.create_note(
        user_id=current_user.id,
        req=CreateNoteRequest(
            document_id=doc_parent.id,
            selected_text="Scaled Dot-Product Attention",
            bounding_boxes=bbox_parent,
            page_number=4,
            user_note="Core formula",
            tags=["attention"],
        ),
    )
    assert n_parent.frozen_snapshot.get("folder_id") == str(parent_folder.id)

    n_child = await note_svc.create_note(
        user_id=current_user.id,
        req=CreateNoteRequest(
            document_id=doc_child.id,
            selected_text="IO-aware tiling avoids HBM round-trips",
            bounding_boxes=bbox_child,
            page_number=2,
            user_note="Memory hierarchy optimization",
            tags=["tiling"],
        ),
    )
    assert n_child.frozen_snapshot.get("folder_id") == str(child_folder.id)

    n_other = await note_svc.create_note(
        user_id=current_user.id,
        req=CreateNoteRequest(
            document_id=doc_other.id,
            selected_text="Protein structure prediction",
            bounding_boxes=[[0.1, 0.1, 0.2, 0.2, 1]],
            page_number=1,
            tags=["bio"],
        ),
    )

    # Create a detached note that originally lived in child_folder (document deleted -> document_id=None)
    detached_note = ResearchNoteModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=None,
        selected_text="Detached legacy kernel insight",
        bounding_boxes=[[0.3, 0.3, 0.6, 0.4, 5]],
        page_number=5,
        user_note="Preserved after paper deletion",
        tags=["legacy-kernel"],
        frozen_snapshot={
            "document_title": "Deleted Kernel Paper",
            "folder_id": str(child_folder.id),
            "year": 2021,
            "page_number": 5,
            "bounding_boxes": [[0.3, 0.3, 0.6, 0.4, 5]],
        },
        is_source_detached=True,
        version=1,
    )
    db_session.add(detached_note)
    await db_session.commit()

    # Query parent_folder -> should include parent doc note, child doc note, AND detached child note,
    # while excluding doc_other!
    resp = await async_client.get(
        f"/api/v1/notes?folder_id={parent_folder.id}",
        headers=auth_headers,
    )
    assert resp.status_code == 200, resp.text
    payload = resp.json()
    items = payload["data"]
    returned_ids = {item["id"] for item in items}

    assert str(n_parent.id) in returned_ids
    assert str(n_child.id) in returned_ids
    assert str(detached_note.id) in returned_ids
    assert str(n_other.id) not in returned_ids

    by_id = {item["id"]: item for item in items}
    assert by_id[str(n_parent.id)]["bounding_boxes"] == bbox_parent
    assert by_id[str(n_parent.id)]["folder_id"] == str(parent_folder.id)
    assert by_id[str(n_child.id)]["folder_id"] == str(child_folder.id)
    assert by_id[str(detached_note.id)]["bounding_boxes"] == [[0.3, 0.3, 0.6, 0.4, 5]]
    assert by_id[str(detached_note.id)]["folder_id"] == str(child_folder.id)
    assert by_id[str(detached_note.id)]["is_source_detached"] is True

    # Validate NoteListItemResponse schema defaults remain backwards-compatible
    parsed_item = NoteListItemResponse.model_validate(by_id[str(n_parent.id)])
    assert parsed_item.bounding_boxes == bbox_parent
    assert parsed_item.folder_id == parent_folder.id


# ==============================================================================
# 2. NoteSynthesisService: GPT-6 Prompt Caching, Params, Modes, Langfuse, Fallback
# ==============================================================================


@pytest.mark.asyncio
async def test_note_synthesis_gpt6_responses_api_prompt_caching_and_no_temperature(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """NoteSynthesisService puts static developer prompt at input[0], sets prompt_cache_key, and omits temperature on gpt-6-luna."""
    monkeypatch.setattr(settings, "OPENAI_MODEL", "gpt-6-luna")
    monkeypatch.setattr(settings, "OPENAI_API_KEY", SecretStr("sk-test-key"))

    user_id = uuid4()
    doc_id = uuid4()
    n1_id = uuid4()
    n2_id = uuid4()

    note1 = ResearchNoteModel(
        id=n1_id,
        user_id=user_id,
        document_id=doc_id,
        selected_text="Attention(Q, K, V) = softmax(QK^T / sqrt(d_k))V",
        bounding_boxes=[[0.1, 0.2, 0.4, 0.5, 4]],
        page_number=4,
        user_note="Core scaled dot-product equation",
        tags=["attention", "formula"],
        frozen_snapshot={
            "document_title": "Attention Is All You Need",
            "authors": ["Vaswani et al."],
            "year": 2017,
            "folder_id": str(uuid4()),
        },
        is_source_detached=False,
        version=1,
    )
    note2 = ResearchNoteModel(
        id=n2_id,
        user_id=user_id,
        document_id=None,
        selected_text="Tiling reduces HBM memory reads from O(N^2) to O(N^2 / M).",
        bounding_boxes=[[0.2, 0.3, 0.6, 0.7, 3]],
        page_number=3,
        user_note="IO complexity advantage",
        tags=["flashattention"],
        frozen_snapshot={
            "document_title": "FlashAttention (Detached)",
            "authors": ["Tri Dao"],
            "year": 2022,
            "bounding_boxes": [[0.2, 0.3, 0.6, 0.7, 3]],
        },
        is_source_detached=True,
        version=1,
    )

    mock_db = AsyncMock()
    exec_res = MagicMock()
    exec_res.scalars.return_value.all.return_value = [note2, note1]  # reversed DB order
    mock_db.execute = AsyncMock(return_value=exec_res)

    captured_calls: list[dict] = []

    async def _mock_responses_create(**kwargs):
        captured_calls.append(kwargs)
        return SimpleNamespace(
            id="resp_notes_001",
            output_text=(
                "## Tổng hợp Khái niệm Attention\n\n"
                "Cơ chế Scaled Dot-Product Attention [Badge:1] kết hợp với kỹ thuật tiling IO-aware "
                "giúp tối ưu băng thông bộ nhớ HBM [Badge:2]."
            ),
            usage={
                "input_tokens": 220,
                "input_tokens_details": {"cached_tokens": 128},
                "output_tokens": 85,
                "output_tokens_details": {"reasoning_tokens": 24},
                "total_tokens": 305,
            },
        )

    mock_client = MagicMock()
    mock_client.responses = MagicMock()
    mock_client.responses.create = AsyncMock(side_effect=_mock_responses_create)

    tracing = _RecordingTracing()
    service = NoteSynthesisService(db=mock_db, openai_client=mock_client, ai_tracing=tracing)

    result = await service.synthesize_notes(
        user_id=user_id,
        req=SynthesizeNotesRequest(
            note_ids=[n1_id, n2_id],
            mode="study_guide",  # alias -> concept_lesson
            language="vi",
            target_title="Attention & Tiling Study Guide",
            model="gpt-6-luna",
        ),
    )

    assert result.mode == "concept_lesson"
    assert result.title == "Attention & Tiling Study Guide"
    assert result.language == "vi"
    assert result.source_note_ids == [n1_id, n2_id]
    assert "[Badge:1]" in result.markdown_content
    assert "[Badge:2]" in result.markdown_content

    assert len(result.interactive_badges) == 2
    b1, b2 = result.interactive_badges
    assert b1.badge_id == "badge_1"
    assert b1.note_id == n1_id
    assert b1.document_id == doc_id
    assert b1.citation_label == "[1]"
    assert b1.page_number == 4
    assert b1.bounding_boxes == [[0.1, 0.2, 0.4, 0.5, 4]]
    assert b1.is_source_detached is False

    assert b2.badge_id == "badge_2"
    assert b2.note_id == n2_id
    assert b2.document_id is None
    assert b2.citation_label == "[2]"
    assert b2.is_source_detached is True
    assert "HBM memory reads" in b2.quote_text
    assert b2.bounding_boxes == [[0.2, 0.3, 0.6, 0.7, 3]]

    # Verify GPT-6 Responses API contract
    assert len(captured_calls) == 1
    call = captured_calls[0]
    assert call["model"] == "gpt-6-luna"
    assert "temperature" not in call
    assert call["prompt_cache_key"] == "verischolar:notes:concept_lesson:vi"
    assert isinstance(call["input"], list) and len(call["input"]) == 2
    assert call["input"][0]["role"] == "developer"
    assert call["input"][1]["role"] == "user"
    # Static prefix must NOT embed note-specific content or target_title
    assert "Attention & Tiling Study Guide" not in call["input"][0]["content"]
    assert str(n1_id) not in call["input"][0]["content"]
    assert "Attention(Q, K, V)" in call["input"][1]["content"]
    # Ensure mock_client._mock_children was not polluted by probing `chat`
    assert "chat" not in getattr(mock_client, "_mock_children", {})

    # Verify Langfuse trace + generation spans & usage accounting
    assert len(tracing.traces) == 1
    assert tracing.traces[0].name == "notes_synthesize"
    assert tracing.traces[0].fallbacks == []
    assert len(tracing.generations) == 1
    assert tracing.generations[0].name == "notes.synthesize.generate"
    assert len(tracing.generations[0].usages) == 1
    assert tracing.generations[0].usages[0].cached_input_tokens == 128


@pytest.mark.asyncio
async def test_note_synthesis_all_modes_and_aliases_offline_fallback() -> None:
    """Offline fallback marks fallback on Langfuse trace and produces structured [Badge:N]-grounded output for every mode."""
    user_id = uuid4()
    n1_id = uuid4()
    note = ResearchNoteModel(
        id=n1_id,
        user_id=user_id,
        document_id=uuid4(),
        selected_text="Sparse mixture-of-experts routes each token to top-k experts.",
        bounding_boxes=[[0.1, 0.1, 0.5, 0.5, 2]],
        page_number=2,
        user_note="Reduces active FLOPs per token",
        tags=["moe", "routing"],
        frozen_snapshot={"document_title": "Switch Transformers", "year": 2021},
        is_source_detached=False,
        version=1,
    )

    mode_expectations = [
        ("concept_lesson", "concept_lesson"),
        ("study_guide", "concept_lesson"),
        ("literature_review", "literature_review"),
        ("research_gap", "research_gap"),
        ("active_recall_quiz", "active_recall_quiz"),
        ("active_recall", "active_recall_quiz"),
        ("lab_brief", "lab_brief"),
    ]

    for req_mode, canonical_mode in mode_expectations:
        mock_db = AsyncMock()
        exec_res = MagicMock()
        exec_res.scalars.return_value.all.return_value = [note]
        mock_db.execute = AsyncMock(return_value=exec_res)

        tracing = _RecordingTracing()
        service = NoteSynthesisService(db=mock_db, openai_client=None, ai_tracing=tracing)

        res = await service.synthesize_notes(
            user_id=user_id,
            req=SynthesizeNotesRequest(note_ids=[n1_id], mode=req_mode, language="vi"),
        )
        assert res.mode == canonical_mode
        assert "[Badge:1]" in res.markdown_content
        assert len(res.interactive_badges) == 1
        assert len(tracing.traces) == 1
        assert len(tracing.traces[0].fallbacks) == 1
        if canonical_mode == "active_recall_quiz":
            assert "<details>" in res.markdown_content
        if canonical_mode == "lab_brief":
            assert "```latex" in res.markdown_content


@pytest.mark.asyncio
async def test_note_synthesis_raises_404_when_no_owned_notes_and_validates_empty_note_ids() -> None:
    """Missing/unowned notes raise NoteNotFoundError; empty note_ids fails Pydantic validation."""
    with pytest.raises(ValidationError):
        SynthesizeNotesRequest(note_ids=[])

    mock_db = AsyncMock()
    exec_res = MagicMock()
    exec_res.scalars.return_value.all.return_value = []
    mock_db.execute = AsyncMock(return_value=exec_res)

    service = NoteSynthesisService(db=mock_db, ai_tracing=AITracingService(enabled=False))
    with pytest.raises(NoteNotFoundError):
        await service.synthesize_notes(
            user_id=uuid4(),
            req=SynthesizeNotesRequest(note_ids=[uuid4()], mode="research_gap"),
        )


# ==============================================================================
# 3. Endpoint Integration Tests: POST /api/v1/notes:synthesize
# ==============================================================================


@pytest.mark.asyncio
async def test_synthesize_notes_endpoint_integration_and_error_cases(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """POST /api/v1/notes:synthesize enforces auth, 422 on empty note_ids, 404 on foreign notes, and 200 on owned notes."""
    # Unauthenticated -> 401
    unauth_resp = await async_client.post(
        "/api/v1/notes:synthesize",
        json={"note_ids": [str(uuid4())], "mode": "concept_lesson"},
    )
    assert unauth_resp.status_code == 401

    # Empty note_ids -> 422
    empty_resp = await async_client.post(
        "/api/v1/notes:synthesize",
        headers=auth_headers,
        json={"note_ids": [], "mode": "concept_lesson"},
    )
    assert empty_resp.status_code == 422

    # Non-existent / unowned note_id -> 404 NOTE_NOT_FOUND
    missing_resp = await async_client.post(
        "/api/v1/notes:synthesize",
        headers=auth_headers,
        json={"note_ids": [str(uuid4())], "mode": "research_gap"},
    )
    assert missing_resp.status_code == 404
    assert missing_resp.json()["error"]["code"] == "NOTE_NOT_FOUND"

    # Foreign user note isolation -> 404 NOTE_NOT_FOUND
    other_user = UserModel(
        id=uuid4(),
        email=f"other_{uuid4().hex[:8]}@vnu.edu.vn",
        full_name="Other Scholar",
        hashed_password="x",
        is_active=True,
    )
    foreign_note = ResearchNoteModel(
        id=uuid4(),
        user_id=other_user.id,
        selected_text="Private foreign note",
        page_number=1,
        tags=[],
        frozen_snapshot={},
        version=1,
    )
    db_session.add(other_user)
    await db_session.flush()
    db_session.add(foreign_note)
    await db_session.commit()

    foreign_resp = await async_client.post(
        "/api/v1/notes:synthesize",
        headers=auth_headers,
        json={"note_ids": [str(foreign_note.id)], "mode": "concept_lesson"},
    )
    assert foreign_resp.status_code == 404
    assert foreign_resp.json()["error"]["code"] == "NOTE_NOT_FOUND"

    # Owned detached + live notes in real PostgreSQL db_session -> 200 OK
    doc = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        filename="lora.pdf",
        title="LoRA: Low-Rank Adaptation",
        publication_year=2021,
        content_hash=f"h_{uuid4().hex[:8]}",
        file_size_bytes=1200,
        status="ready",
        is_persistent=True,
    )
    db_session.add(doc)
    await db_session.commit()

    note_live = ResearchNoteModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc.id,
        selected_text="W_0 + BA where B in R^{d x r}, A in R^{r x k}",
        bounding_boxes=[[0.1, 0.2, 0.5, 0.3, 3]],
        page_number=3,
        user_note="Rank r << min(d, k)",
        tags=["lora"],
        frozen_snapshot={"document_title": "LoRA: Low-Rank Adaptation", "year": 2021},
        is_source_detached=False,
        version=1,
    )
    note_detached = ResearchNoteModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=None,
        selected_text="Adapter weights merge cleanly at inference with zero latency overhead.",
        bounding_boxes=[[0.2, 0.3, 0.6, 0.4, 6]],
        page_number=6,
        user_note="Deployment advantage",
        tags=["lora", "inference"],
        frozen_snapshot={
            "document_title": "LoRA (Archived)",
            "year": 2021,
            "bounding_boxes": [[0.2, 0.3, 0.6, 0.4, 6]],
        },
        is_source_detached=True,
        version=1,
    )
    db_session.add_all([note_live, note_detached])
    await db_session.commit()

    ok_resp = await async_client.post(
        "/api/v1/notes:synthesize",
        headers=auth_headers,
        json={
            "note_ids": [str(note_live.id), str(note_detached.id)],
            "mode": "literature_review",
            "language": "vi",
        },
    )
    assert ok_resp.status_code == 200, ok_resp.text
    body = ok_resp.json()
    assert body["success"] is True
    data = body["data"]
    assert data["mode"] == "literature_review"
    assert data["language"] == "vi"
    assert data["source_note_ids"] == [str(note_live.id), str(note_detached.id)]
    assert len(data["interactive_badges"]) == 2
    assert data["interactive_badges"][0]["badge_id"] == "badge_1"
    assert data["interactive_badges"][1]["is_source_detached"] is True
    assert "[Badge:1]" in data["markdown_content"]
    assert "[Badge:2]" in data["markdown_content"]


@pytest.mark.asyncio
async def test_note_synthesis_chat_completions_double_and_endpoint_di_override(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """NoteSynthesisService supports chat.completions doubles and endpoint DI override cleanly."""
    monkeypatch.setattr(settings, "OPENAI_MODEL", "gpt-6-luna")

    doc = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        filename="rag.pdf",
        title="Retrieval-Augmented Generation",
        publication_year=2020,
        content_hash=f"h_{uuid4().hex[:8]}",
        file_size_bytes=900,
        status="ready",
        is_persistent=True,
    )
    db_session.add(doc)
    await db_session.commit()

    note = ResearchNoteModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc.id,
        selected_text="RAG combines parametric memory with non-parametric dense retrieval.",
        bounding_boxes=[[0.1, 0.2, 0.4, 0.3, 1]],
        page_number=1,
        user_note="Hybrid memory design",
        tags=["rag"],
        frozen_snapshot={"document_title": "Retrieval-Augmented Generation", "year": 2020},
        is_source_detached=False,
        version=1,
    )
    db_session.add(note)
    await db_session.commit()

    chat_calls: list[dict] = []

    async def _mock_chat_create(**kwargs):
        chat_calls.append(kwargs)
        return SimpleNamespace(
            id="chatcmpl_notes_1",
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content="## RAG Study Guide\n\nHybrid memory reduces hallucination [Badge:1]."
                    )
                )
            ],
            usage={"prompt_tokens": 90, "completion_tokens": 30, "total_tokens": 120},
        )

    mock_client = MagicMock()
    mock_client.chat = MagicMock()
    mock_client.chat.completions = MagicMock()
    mock_client.chat.completions.create = AsyncMock(side_effect=_mock_chat_create)

    tracing = _RecordingTracing()
    app.dependency_overrides[get_note_synthesis_service] = lambda: NoteSynthesisService(
        db=db_session,
        openai_client=mock_client,
        ai_tracing=tracing,
    )
    try:
        resp = await async_client.post(
            "/api/v1/notes:synthesize",
            headers=auth_headers,
            json={
                "note_ids": [str(note.id)],
                "mode": "concept_lesson",
                "language": "en",
                "model": "gpt-6-luna",
            },
        )
    finally:
        app.dependency_overrides.pop(get_note_synthesis_service, None)

    assert resp.status_code == 200, resp.text
    payload = resp.json()["data"]
    assert "Hybrid memory reduces hallucination [Badge:1]" in payload["markdown_content"]
    assert len(chat_calls) == 1
    assert chat_calls[0]["messages"][0]["role"] == "system"
    assert len(tracing.generations) == 1
    assert tracing.generations[0].usages[0].input_tokens == 90


@pytest.mark.asyncio
async def test_list_notes_uses_live_document_folder_after_move(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """When a live document moves to another folder, list_notes uses live DocumentModel.folder_id rather than stale snapshot."""
    folder_a = FolderModel(id=uuid4(), user_id=current_user.id, name="Folder A")
    folder_b = FolderModel(id=uuid4(), user_id=current_user.id, name="Folder B")
    doc = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        folder_id=folder_a.id,
        filename="movable.pdf",
        title="Movable Paper",
        content_hash=f"h_{uuid4().hex[:8]}",
        file_size_bytes=500,
        status="ready",
        is_persistent=True,
    )
    db_session.add_all([folder_a, folder_b, doc])
    await db_session.commit()

    note_svc = NoteService(db=db_session)
    created = await note_svc.create_note(
        user_id=current_user.id,
        req=CreateNoteRequest(
            document_id=doc.id,
            selected_text="Movable quote",
            page_number=1,
        ),
    )

    # Move live document from folder_a to folder_b
    doc.folder_id = folder_b.id
    await db_session.commit()

    resp_a = await async_client.get(f"/api/v1/notes?folder_id={folder_a.id}", headers=auth_headers)
    assert resp_a.status_code == 200
    assert all(item["id"] != str(created.id) for item in resp_a.json()["data"])

    resp_b = await async_client.get(f"/api/v1/notes?folder_id={folder_b.id}", headers=auth_headers)
    assert resp_b.status_code == 200
    b_items = [item for item in resp_b.json()["data"] if item["id"] == str(created.id)]
    assert len(b_items) == 1
    assert b_items[0]["folder_id"] == str(folder_b.id)


@pytest.mark.asyncio
async def test_note_synthesis_zero_key_mock_provider_uses_badge_grounded_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When LLM_PROVIDER=mock and OPENAI_API_KEY is unset, NoteSynthesisService uses deterministic [Badge:N] fallback instead of unrelated LocalMockOpenAIClient boilerplate."""
    monkeypatch.setattr(settings, "ENVIRONMENT", "development")
    monkeypatch.setattr(settings, "LLM_PROVIDER", "mock")
    monkeypatch.setattr(settings, "OPENAI_API_KEY", None)

    user_id = uuid4()
    note_id = uuid4()
    quote = "FlashAttention-2 improves work partitioning across thread blocks to reach 73% of theoretical max FLOPs."
    note = ResearchNoteModel(
        id=note_id,
        user_id=user_id,
        document_id=uuid4(),
        selected_text=quote,
        bounding_boxes=[[0.12, 0.22, 0.55, 0.34, 4]],
        page_number=4,
        user_note="Thread-block scheduling reduces non-matmul FLOPs",
        tags=["flashattention-2", "cuda"],
        frozen_snapshot={"document_title": "FlashAttention-2", "year": 2023},
        is_source_detached=False,
        version=1,
    )

    for mode in (
        "lab_brief",
        "active_recall_quiz",
        "concept_lesson",
        "literature_review",
        "research_gap",
    ):
        mock_db = AsyncMock()
        exec_res = MagicMock()
        exec_res.scalars.return_value.all.return_value = [note]
        mock_db.execute = AsyncMock(return_value=exec_res)

        tracing = _RecordingTracing()
        service = NoteSynthesisService(db=mock_db, openai_client=None, ai_tracing=tracing)

        res = await service.synthesize_notes(
            user_id=user_id,
            req=SynthesizeNotesRequest(note_ids=[note_id], mode=mode, language="vi"),
        )

        assert res.mode == mode
        assert "[Badge:1]" in res.markdown_content
        assert "FlashAttention-2 improves work partitioning" in res.markdown_content
        assert "[Cite: p.1, Abstract]" not in res.markdown_content
        assert "vaswani" not in res.markdown_content.lower()
        assert "tab:mock_benchmark" not in res.markdown_content
        if mode == "active_recall_quiz":
            assert "<details>" in res.markdown_content
        if mode == "lab_brief":
            assert "```latex" in res.markdown_content

        assert len(tracing.traces) == 1
        assert tracing.traces[0].fallbacks == [
            {
                "reason": "zero_key_mock_mode",
                "error_code": "ZERO_KEY_MOCK_MODE",
                "level": "WARNING",
            }
        ]


@pytest.mark.asyncio
async def test_note_synthesis_records_exception_on_generation_span_and_falls_back() -> None:
    """When OpenAI raises inside NoteSynthesisService.synthesize_notes, gen_span.record_exception is called and fallback succeeds."""
    user_id = uuid4()
    note_id = uuid4()
    note = ResearchNoteModel(
        id=note_id,
        user_id=user_id,
        document_id=uuid4(),
        selected_text="Ring Attention distributes blockwise self-attention across hosts.",
        bounding_boxes=[[0.1, 0.2, 0.6, 0.3, 2]],
        page_number=2,
        user_note="Distributed context scaling",
        tags=["ring-attention"],
        frozen_snapshot={"document_title": "Ring Attention", "year": 2023},
        is_source_detached=False,
        version=1,
    )

    mock_db = AsyncMock()
    exec_res = MagicMock()
    exec_res.scalars.return_value.all.return_value = [note]
    mock_db.execute = AsyncMock(return_value=exec_res)

    mock_client = MagicMock()
    mock_client.responses = MagicMock()
    mock_client.responses.create = AsyncMock(side_effect=RuntimeError("upstream 503"))

    tracing = _RecordingTracing()
    service = NoteSynthesisService(db=mock_db, openai_client=mock_client, ai_tracing=tracing)

    res = await service.synthesize_notes(
        user_id=user_id,
        req=SynthesizeNotesRequest(note_ids=[note_id], mode="concept_lesson", language="EN"),
    )

    assert "[Badge:1]" in res.markdown_content
    assert len(tracing.generations) == 1
    assert len(tracing.generations[0].exceptions) == 1
    assert "upstream 503" in str(tracing.generations[0].exceptions[0])
    assert tracing.traces[0].fallbacks[0]["error_code"] == "LLM_SYNTHESIS_ERROR"
