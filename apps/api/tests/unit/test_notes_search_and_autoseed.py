"""TDD unit & endpoint tests for Notes full-text `q` search and `POST /api/v1/notes:auto-seed`."""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from api.db.models.chunk import DocumentChunkModel
from api.db.models.document import DocumentModel
from api.db.models.folder import FolderModel
from api.db.models.note import ResearchNoteModel
from api.db.models.user import UserModel
from api.schemas.note import AutoSeedNotesRequest, CreateNoteRequest
from api.services.auth_service import AuthService
from api.services.note_service import NoteService
from httpx import AsyncClient
from sqlalchemy import select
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


@pytest.mark.asyncio
async def test_list_notes_q_matches_selected_text_user_note_title_and_tags_case_insensitively(
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """list_notes(q=...) matches selected_text, user_note, document_title, and tags case-insensitively."""
    folder_a = FolderModel(id=uuid4(), user_id=current_user.id, name="Kernel Optimization")
    folder_b = FolderModel(id=uuid4(), user_id=current_user.id, name="Decoding Systems")

    doc_a = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        folder_id=folder_a.id,
        filename="flash2.pdf",
        title="FlashAttention-2 Hardware Scaling",
        authors=["Tri Dao"],
        publication_year=2023,
        content_hash=f"h_{uuid4().hex[:8]}",
        file_size_bytes=1200,
        status="ready",
        is_persistent=True,
    )
    doc_b = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        folder_id=folder_b.id,
        filename="speculative.pdf",
        title="Speculative Decoding Survey",
        authors=["Yaniv Leviathan"],
        publication_year=2023,
        content_hash=f"h_{uuid4().hex[:8]}",
        file_size_bytes=1300,
        status="ready",
        is_persistent=True,
    )
    db_session.add_all([folder_a, folder_b, doc_a, doc_b])
    await db_session.commit()

    note_svc = NoteService(db=db_session)
    n1 = await note_svc.create_note(
        user_id=current_user.id,
        req=CreateNoteRequest(
            document_id=doc_a.id,
            selected_text="Warp-level matrix tiling reduces shared memory traffic.",
            page_number=2,
            user_note="Memory hierarchy observation",
            tags=["gpu-kernel"],
        ),
    )
    n2 = await note_svc.create_note(
        user_id=current_user.id,
        req=CreateNoteRequest(
            document_id=doc_a.id,
            selected_text="Standard softmax denominator rescaling.",
            page_number=4,
            user_note="Crucial KV-Cache Bottleneck analysis",
            tags=["inference"],
        ),
    )
    n3 = await note_svc.create_note(
        user_id=current_user.id,
        req=CreateNoteRequest(
            document_id=doc_a.id,
            selected_text="Generic online reduction proof.",
            page_number=6,
            user_note="Proof details",
            tags=["quantization"],
        ),
    )
    n4 = await note_svc.create_note(
        user_id=current_user.id,
        req=CreateNoteRequest(
            document_id=doc_b.id,
            selected_text="Draft model verification step.",
            page_number=3,
            user_note="Speculative memo",
            tags=["latency-bound"],
        ),
    )

    # Match selected_text case-insensitively
    items_sel, total_sel = await note_svc.list_notes(current_user.id, q="WARP-LEVEL")
    assert total_sel == 1
    assert [item.id for item in items_sel] == [n1.id]

    # Match user_note case-insensitively
    items_memo, total_memo = await note_svc.list_notes(current_user.id, q="kv-cache bottleneck")
    assert total_memo == 1
    assert [item.id for item in items_memo] == [n2.id]

    # Match frozen_snapshot["document_title"] case-insensitively
    items_title, total_title = await note_svc.list_notes(current_user.id, q="hardware scaling")
    assert total_title == 3
    assert {item.id for item in items_title} == {n1.id, n2.id, n3.id}

    # Match tags case-insensitively (dialect-safe cast)
    items_tag, total_tag = await note_svc.list_notes(current_user.id, q="LATENCY-BOUND")
    assert total_tag == 1
    assert [item.id for item in items_tag] == [n4.id]

    # Whitespace-only q acts as no-op
    items_blank, total_blank = await note_svc.list_notes(current_user.id, q="   ")
    assert total_blank == 4
    assert len(items_blank) == 4

    # Compose q with folder_id and document_id
    items_composed, total_composed = await note_svc.list_notes(
        current_user.id, folder_id=folder_a.id, q="generic"
    )
    assert total_composed == 1
    assert [item.id for item in items_composed] == [n3.id]

    items_mismatch, total_mismatch = await note_svc.list_notes(
        current_user.id, document_id=doc_b.id, q="hardware"
    )
    assert total_mismatch == 0
    assert items_mismatch == []


@pytest.mark.asyncio
async def test_auto_seed_notes_creates_grounded_notes_from_real_chunks(
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """auto_seed_notes seeds <= max_notes_per_paper notes from real chunks of persistent docs only."""
    folder = FolderModel(id=uuid4(), user_id=current_user.id, name="LLM Systems")

    doc1 = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        folder_id=folder.id,
        filename="attention.pdf",
        title="Attention Is All You Need",
        authors=["Ashish Vaswani", "Noam Shazeer"],
        publication_year=2017,
        doi="10.5555/3295222.3295349",
        parsed_metadata={"arxiv_id": "1706.03762"},
        content_hash=f"h_{uuid4().hex[:8]}",
        file_size_bytes=5000,
        status="ready",
        is_persistent=True,
    )
    doc2 = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        folder_id=folder.id,
        filename="short_abstract.pdf",
        title="Compact Sparse Routing",
        authors=["Alex Researcher"],
        publication_year=2024,
        content_hash=f"h_{uuid4().hex[:8]}",
        file_size_bytes=2000,
        status="ready",
        is_persistent=True,
    )
    doc_ephemeral = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        folder_id=folder.id,
        filename="temp_session.pdf",
        title="Temporary Reading Session Paper",
        publication_year=2025,
        content_hash=f"h_{uuid4().hex[:8]}",
        file_size_bytes=1500,
        status="ready",
        is_persistent=False,
    )
    db_session.add_all([folder, doc1, doc2, doc_ephemeral])
    await db_session.commit()

    # doc1: 3 chunks — chunk 0 is appendix/noise, chunk 1 is Abstract, chunk 2 is Methodology
    c1_0 = DocumentChunkModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc1.id,
        chunk_index=0,
        page_number=9,
        content=(
            "Appendix A. Additional hyperparameter sweeps across learning rates and warmup steps "
            "are provided in Table 5 for completeness of reproducibility across clusters. "
            "These runs confirm stability over extended training schedules."
        ),
        bounding_boxes=[[0.1, 0.1, 0.8, 0.2, 9]],
    )
    c1_1 = DocumentChunkModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc1.id,
        chunk_index=1,
        page_number=1,
        content=(
            "Abstract\n"
            "The dominant sequence transduction models are based on complex recurrent or "
            "convolutional neural networks that include an encoder and a decoder. "
            "We propose a new simple network architecture, the Transformer, based solely on "
            "attention mechanisms, dispensing with recurrence and convolutions entirely. "
            "Experiments on two machine translation tasks show these models to be superior in "
            "quality while being more parallelizable and requiring significantly less time to train."
        ),
        bounding_boxes=[[0.12, 0.2, 0.88, 0.45, 1]],
    )
    c1_2 = DocumentChunkModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc1.id,
        chunk_index=2,
        page_number=4,
        content=(
            "3.2 Scaled Dot-Product Attention\n"
            "We compute the dot products of the query with all keys, divide each by square root "
            "of dimension dk, and apply a softmax function to obtain the weights on the values. "
            "In practice, we compute the attention function on a set of queries simultaneously, "
            "packed together into a matrix Q for hardware efficiency."
        ),
        bounding_boxes=[[0.1, 0.3, 0.9, 0.5, 4]],
    )
    # doc2: short >= 30 char abstract chunk (tests graceful short chunk handling)
    c2_0 = DocumentChunkModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc2.id,
        chunk_index=0,
        page_number=1,
        content="We introduce dynamic token routing with zero auxiliary load-balancing loss.",
        bounding_boxes=[[0.15, 0.2, 0.85, 0.3, 1]],
    )
    # doc_ephemeral chunk (must NOT be seeded)
    c_eph = DocumentChunkModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc_ephemeral.id,
        chunk_index=0,
        page_number=1,
        content=(
            "Abstract\n"
            "This ephemeral document belongs only to a temporary reading session and must not "
            "be auto-seeded into the user's persistent research notebook."
        ),
        bounding_boxes=[[0.1, 0.1, 0.9, 0.2, 1]],
    )
    db_session.add_all([c1_0, c1_1, c1_2, c2_0, c_eph])
    await db_session.commit()

    note_svc = NoteService(db=db_session)
    res = await note_svc.auto_seed_notes(
        user_id=current_user.id,
        req=AutoSeedNotesRequest(max_notes_per_paper=2, skip_papers_with_notes=True),
    )

    assert res.processed_papers == 2
    assert res.skipped_papers == 0
    assert res.created_count == 3

    notes_stmt = select(ResearchNoteModel).where(ResearchNoteModel.user_id == current_user.id)
    notes = list((await db_session.execute(notes_stmt)).scalars().all())
    assert len(notes) == 3

    doc1_notes = [n for n in notes if n.document_id == doc1.id]
    doc2_notes = [n for n in notes if n.document_id == doc2.id]
    eph_notes = [n for n in notes if n.document_id == doc_ephemeral.id]
    assert len(doc1_notes) == 2
    assert len(doc2_notes) == 1
    assert len(eph_notes) == 0

    # Priority heading chunk (Abstract -> c1_1) must be included for doc1
    assert c1_1.id in {n.chunk_id for n in doc1_notes}

    expected_snapshot_keys = {
        "document_id",
        "document_title",
        "folder_id",
        "authors",
        "year",
        "doi",
        "arxiv_id",
        "source_filename",
        "chunk_id",
        "chunk_section",
        "page_number",
        "selected_text",
        "bounding_boxes",
        "captured_at",
    }
    for note in notes:
        assert note.chunk_id is not None
        assert note.page_number >= 1
        assert len(note.bounding_boxes) >= 1
        assert 30 <= len(note.selected_text) <= 420
        assert note.user_note and note.user_note.startswith("Key excerpt from ")
        assert "auto-seeded" not in note.tags
        assert "need" not in note.tags
        assert "llm-systems" in note.tags
        assert all(t == t.lower() for t in note.tags)
        assert len(note.tags) == len(set(note.tags))
        assert expected_snapshot_keys.issubset(set(note.frozen_snapshot.keys()))

    doc1_first = next(n for n in doc1_notes if n.chunk_id == c1_1.id)
    assert doc1_first.frozen_snapshot["arxiv_id"] == "1706.03762"
    assert doc1_first.frozen_snapshot["doi"] == "10.5555/3295222.3295349"
    assert doc1_first.frozen_snapshot["authors"] == ["Ashish Vaswani", "Noam Shazeer"]
    assert doc1_first.user_note == "Key excerpt from Attention Is All You Need (2017)"


@pytest.mark.asyncio
async def test_auto_seed_notes_idempotent_and_skips_empty_chunks(
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """Running auto_seed_notes twice with skip_papers_with_notes=True is idempotent and skips empty chunks."""
    doc_valid = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        filename="valid.pdf",
        title="Grounded Memory Mechanisms",
        publication_year=2024,
        content_hash=f"h_{uuid4().hex[:8]}",
        file_size_bytes=1000,
        status="ready",
        is_persistent=True,
    )
    doc_empty = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        filename="empty_chunks.pdf",
        title="Blank Scan Paper",
        publication_year=2024,
        content_hash=f"h_{uuid4().hex[:8]}",
        file_size_bytes=1000,
        status="ready",
        is_persistent=True,
    )
    db_session.add_all([doc_valid, doc_empty])
    await db_session.commit()

    db_session.add_all(
        [
            DocumentChunkModel(
                id=uuid4(),
                user_id=current_user.id,
                document_id=doc_valid.id,
                chunk_index=0,
                page_number=1,
                content=(
                    "Introduction\n"
                    "External episodic memory enables language models to retain long-horizon "
                    "factual context across multi-turn reasoning tasks without quadratic attention cost."
                ),
                bounding_boxes=[[0.1, 0.1, 0.9, 0.3, 1]],
            ),
            DocumentChunkModel(
                id=uuid4(),
                user_id=current_user.id,
                document_id=doc_empty.id,
                chunk_index=0,
                page_number=1,
                content="   \n\t   \n  ",
                bounding_boxes=[[0.0, 0.0, 0.1, 0.1, 1]],
            ),
            DocumentChunkModel(
                id=uuid4(),
                user_id=current_user.id,
                document_id=doc_empty.id,
                chunk_index=1,
                page_number=2,
                content="Short stub",
                bounding_boxes=[[0.0, 0.0, 0.1, 0.1, 2]],
            ),
        ]
    )
    await db_session.commit()

    note_svc = NoteService(db=db_session)

    # First run: seeds doc_valid, cleanly skips doc_empty without aborting
    first = await note_svc.auto_seed_notes(
        user_id=current_user.id,
        req=AutoSeedNotesRequest(max_notes_per_paper=2, skip_papers_with_notes=True),
    )
    assert first.created_count == 1
    assert first.processed_papers == 1
    assert first.skipped_papers == 1

    # Second run: idempotent — skips already-noted doc_valid and empty doc_empty
    second = await note_svc.auto_seed_notes(
        user_id=current_user.id,
        req=AutoSeedNotesRequest(max_notes_per_paper=2, skip_papers_with_notes=True),
    )
    assert second.created_count == 0
    assert second.processed_papers == 0
    assert second.skipped_papers >= 2


@pytest.mark.asyncio
async def test_auto_seed_notes_folder_scope_and_user_isolation(
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """auto_seed_notes restricts to folder + descendants and never touches another user's docs."""
    parent_folder = FolderModel(id=uuid4(), user_id=current_user.id, name="Agents")
    child_folder = FolderModel(
        id=uuid4(), user_id=current_user.id, name="Memory", parent_id=parent_folder.id
    )
    other_folder = FolderModel(id=uuid4(), user_id=current_user.id, name="Biology")

    other_user = UserModel(
        id=uuid4(),
        email=f"other_{uuid4().hex[:8]}@vnu.edu.vn",
        full_name="Other Scholar",
        hashed_password="x",
        is_active=True,
    )
    other_user_folder = FolderModel(id=uuid4(), user_id=other_user.id, name="Foreign Agents")
    db_session.add_all([parent_folder, child_folder, other_folder, other_user, other_user_folder])
    await db_session.commit()

    doc_child = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        folder_id=child_folder.id,
        filename="mem_agent.pdf",
        title="Episodic Agent Memory",
        publication_year=2024,
        content_hash=f"h_{uuid4().hex[:8]}",
        file_size_bytes=1200,
        status="ready",
        is_persistent=True,
    )
    doc_other = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        folder_id=other_folder.id,
        filename="protein.pdf",
        title="Protein Folding Dynamics",
        publication_year=2024,
        content_hash=f"h_{uuid4().hex[:8]}",
        file_size_bytes=1200,
        status="ready",
        is_persistent=True,
    )
    doc_foreign = DocumentModel(
        id=uuid4(),
        user_id=other_user.id,
        folder_id=other_user_folder.id,
        filename="foreign.pdf",
        title="Foreign User Paper",
        publication_year=2024,
        content_hash=f"h_{uuid4().hex[:8]}",
        file_size_bytes=1200,
        status="ready",
        is_persistent=True,
    )
    db_session.add_all([doc_child, doc_other, doc_foreign])
    await db_session.commit()

    for doc in (doc_child, doc_other, doc_foreign):
        db_session.add(
            DocumentChunkModel(
                id=uuid4(),
                user_id=doc.user_id,
                document_id=doc.id,
                chunk_index=0,
                page_number=1,
                content=(
                    f"Methodology section for {doc.title}: we evaluate multi-step retrieval "
                    "accuracy and latency across standard academic benchmarks."
                ),
                bounding_boxes=[[0.1, 0.1, 0.8, 0.25, 1]],
            )
        )
    await db_session.commit()

    note_svc = NoteService(db=db_session)
    res = await note_svc.auto_seed_notes(
        user_id=current_user.id,
        req=AutoSeedNotesRequest(folder_id=parent_folder.id, max_notes_per_paper=2),
    )

    assert res.processed_papers == 1
    assert res.created_count == 1

    all_notes = list(
        (
            await db_session.execute(
                select(ResearchNoteModel).where(
                    ResearchNoteModel.user_id.in_([current_user.id, other_user.id])
                )
            )
        )
        .scalars()
        .all()
    )
    seeded_doc_ids = {n.document_id for n in all_notes}
    assert seeded_doc_ids == {doc_child.id}


@pytest.mark.asyncio
async def test_notes_endpoints_q_and_auto_seed_route_order(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
) -> None:
    """POST /api/v1/notes:auto-seed is not shadowed by /{id} and GET /api/v1/notes?q= filters results."""
    # Auth required
    unauth_resp = await async_client.post("/api/v1/notes:auto-seed", json={})
    assert unauth_resp.status_code == 401

    folder = FolderModel(id=uuid4(), user_id=current_user.id, name="Retrieval Systems")
    doc = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        folder_id=folder.id,
        filename="rag.pdf",
        title="Retrieval-Augmented Generation for Knowledge-Intensive NLP",
        authors=["Patrick Lewis"],
        publication_year=2020,
        content_hash=f"h_{uuid4().hex[:8]}",
        file_size_bytes=3000,
        status="ready",
        is_persistent=True,
    )
    db_session.add_all([folder, doc])
    await db_session.commit()

    db_session.add(
        DocumentChunkModel(
            id=uuid4(),
            user_id=current_user.id,
            document_id=doc.id,
            chunk_index=0,
            page_number=1,
            content=(
                "Abstract\n"
                "We explore a general-purpose fine-tuning recipe for retrieval-augmented "
                "generation models combining parametric and non-parametric memory for "
                "open-domain question answering with grounded provenance."
            ),
            bounding_boxes=[[0.1, 0.15, 0.9, 0.35, 1]],
        )
    )
    await db_session.commit()

    # Validation check on max_notes_per_paper bounds (1..3)
    bad_resp = await async_client.post(
        "/api/v1/notes:auto-seed",
        headers=auth_headers,
        json={"max_notes_per_paper": 5},
    )
    assert bad_resp.status_code == 422

    # Valid POST /api/v1/notes:auto-seed must hit auto-seed (200), not /{id} (422 UUID parse error)
    seed_resp = await async_client.post(
        "/api/v1/notes:auto-seed",
        headers=auth_headers,
        json={
            "folder_id": str(folder.id),
            "max_notes_per_paper": 2,
            "skip_papers_with_notes": True,
        },
    )
    assert seed_resp.status_code == 200, seed_resp.text
    seed_data = seed_resp.json()["data"]
    assert seed_data["created_count"] == 1
    assert seed_data["processed_papers"] == 1
    assert seed_data["skipped_papers"] == 0

    # GET /api/v1/notes?q=... returns seeded note matching query
    list_resp = await async_client.get(
        "/api/v1/notes",
        params={"q": "non-parametric memory"},
        headers=auth_headers,
    )
    assert list_resp.status_code == 200, list_resp.text
    list_payload = list_resp.json()
    assert list_payload["meta"]["total"] == 1
    assert len(list_payload["data"]) == 1
    assert list_payload["data"][0]["document_id"] == str(doc.id)

    # Non-matching query returns empty list cleanly
    miss_resp = await async_client.get(
        "/api/v1/notes",
        params={"q": "nonexistent-quantum-foobar"},
        headers=auth_headers,
    )
    assert miss_resp.status_code == 200
    assert miss_resp.json()["meta"]["total"] == 0
    assert miss_resp.json()["data"] == []
