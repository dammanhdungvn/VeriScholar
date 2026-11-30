"""TDD regression tests for AI Notes ('notes') in /sessions Hub and /graph deep-link routes."""

from __future__ import annotations

from uuid import uuid4

import pytest
from api.db.models.document import DocumentModel
from api.db.models.graph_message import GraphMessageModel
from api.db.models.note import ResearchNoteModel
from api.db.models.session import ResearchSessionModel
from api.db.models.study import StudyMessageModel
from api.db.models.user import UserModel
from api.services.session_service import SessionService
from sqlalchemy.ext.asyncio import AsyncSession


@pytest.mark.asyncio
async def test_sessions_hub_includes_notes_studio_and_graph_latest_thread_route(
    db_session: AsyncSession,
) -> None:
    """Verify GET /sessions/hub returns Study Studio ('notes') threads and routes Graph
    buckets directly to their latest thread (?folder=...&thread=...) so Assistant opens."""
    user = UserModel(
        id=uuid4(),
        email=f"hub-fix-{uuid4().hex[:8]}@verischolar.test",
        hashed_password="x",
        full_name="Hub Researcher",
        is_verified=True,
    )
    db_session.add(user)
    await db_session.flush()

    doc = DocumentModel(
        id=uuid4(),
        user_id=user.id,
        filename="lora.pdf",
        title="LoRA: Low-Rank Adaptation",
        authors=["Edward Hu"],
        publication_year=2021,
        content_hash="c" * 64,
        file_size_bytes=2048,
        status="ready",
        stage="completed",
    )
    db_session.add(doc)
    await db_session.flush()

    note = ResearchNoteModel(
        id=uuid4(),
        user_id=user.id,
        document_id=doc.id,
        page_number=2,
        selected_text="Low-rank adaptation freezes pretrained weights.",
        user_note="Check r=8 memory savings.",
    )
    notes_thread = ResearchSessionModel(
        id=uuid4(),
        user_id=user.id,
        workspace_type="notes",
        title="LoRA Study Guide Synthesis",
    )
    graph_thread = ResearchSessionModel(
        id=uuid4(),
        user_id=user.id,
        workspace_type="graph",
        folder_id=None,
        title="Cross-Paper KV-Cache Lineage",
    )
    db_session.add_all([note, notes_thread, graph_thread])
    await db_session.flush()

    db_session.add_all(
        [
            StudyMessageModel(
                id=uuid4(),
                user_id=user.id,
                thread_id=notes_thread.id,
                role="user",
                content="Synthesize my LoRA note.",
            ),
            StudyMessageModel(
                id=uuid4(),
                user_id=user.id,
                thread_id=notes_thread.id,
                role="assistant",
                content="LoRA freezes W_0 and trains BA [1].",
            ),
            GraphMessageModel(
                id=uuid4(),
                user_id=user.id,
                thread_id=graph_thread.id,
                role="user",
                content="Map KV-cache papers.",
            ),
            GraphMessageModel(
                id=uuid4(),
                user_id=user.id,
                thread_id=graph_thread.id,
                role="assistant",
                content="PagedAttention introduces virtual KV blocks.",
            ),
        ]
    )
    await db_session.flush()

    svc = SessionService(db=db_session)

    # 1. Hub ('all') includes BOTH 'notes' (Study Studio) and 'graph' (with ?thread=... route)
    hub_all, total_all = await svc.list_sessions_hub(user_id=user.id, workspace_type="all")
    assert total_all == 2
    by_ws = {item.workspace_type: item for item in hub_all}
    assert "notes" in by_ws
    assert "graph" in by_ws

    notes_hub = by_ws["notes"]
    assert notes_hub.title == "Study Studio"
    assert notes_hub.note_count == 1
    assert notes_hub.paper_count == 1
    assert notes_hub.thread_count == 1
    assert notes_hub.target_route == f"/notes?thread={notes_thread.id}"
    assert len(notes_hub.threads) == 1
    assert notes_hub.threads[0].id == notes_thread.id
    assert notes_hub.threads[0].turn_count == 2
    assert notes_hub.threads[0].target_route == f"/notes?thread={notes_thread.id}"

    graph_hub = by_ws["graph"]
    assert graph_hub.target_route == f"/graph?folder=all&thread={graph_thread.id}"
    assert graph_hub.threads[0].version == 1
    assert notes_hub.threads[0].version == 1

    # 1b. Searching Hub by Graph last_message_preview ('PagedAttention') matches Graph bucket
    hub_preview_q, total_preview_q = await svc.list_sessions_hub(
        user_id=user.id, workspace_type="all", query="PagedAttention"
    )
    assert total_preview_q == 1
    assert hub_preview_q[0].workspace_type == "graph"

    # 2. Hub filtered to workspace_type='notes' returns only the Study Studio bucket
    hub_notes, total_notes = await svc.list_sessions_hub(user_id=user.id, workspace_type="notes")
    assert total_notes == 1
    assert hub_notes[0].workspace_type == "notes"

    # 3. list_sessions & get_session_detail count StudyMessageModel and accept 'notes'
    flat_notes, flat_total = await svc.list_sessions(
        user_id=user.id, workspace_type="notes", top_level_only=False
    )
    assert flat_total == 1
    assert flat_notes[0].message_count == 2
    assert flat_notes[0].target_route == f"/notes?thread={notes_thread.id}"

    detail = await svc.get_session_detail(session_id=notes_thread.id, user_id=user.id)
    assert detail.workspace_type == "notes"
    assert detail.message_count == 2
    assert detail.target_route == f"/notes?thread={notes_thread.id}"

    # 3b. top_level_only=True in 'all' mode includes 1 representative 'notes' session (excluding 'graph')
    older_notes_thread = ResearchSessionModel(
        id=uuid4(),
        user_id=user.id,
        workspace_type="notes",
        title="Older Notes Draft",
    )
    db_session.add(older_notes_thread)
    await db_session.flush()

    top_items, top_total = await svc.list_sessions(
        user_id=user.id, workspace_type="all", top_level_only=True
    )
    assert top_total == 1
    assert len(top_items) == 1
    assert top_items[0].workspace_type == "notes"
    assert top_items[0].thread_count == 2
    assert all(i.workspace_type != "graph" for i in top_items)
    await svc.delete_session(session_id=older_notes_thread.id, user_id=user.id)

    # 4. Deleting the notes session cleans up StudyMessageModel rows cleanly
    await svc.delete_session(session_id=notes_thread.id, user_id=user.id)
    after_notes, after_total = await svc.list_sessions_hub(user_id=user.id, workspace_type="notes")
    assert after_total == 0
    assert after_notes == []
