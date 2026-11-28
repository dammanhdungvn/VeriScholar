"""Unit tests for /library/graph projection, versioned Redis cache, invalidation hooks, and private Cache-Control."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import contextmanager
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from api.db.models.document import DocumentModel
from api.db.models.folder import FolderModel
from api.db.models.graph import GraphEdgeModel, GraphNodeModel
from api.db.models.reference import ReferenceItemModel
from api.db.models.user import UserModel
from api.schemas.folder import FolderUpdateRequest
from api.services.auth_service import AuthService
from api.services.document_service import DocumentService
from api.services.folder_service import FolderService
from httpx import AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession


class FakeAsyncRedis:
    """In-memory async Redis double tracking get, set, and incr operations."""

    def __init__(self) -> None:
        self.store: dict[str, str] = {}
        self.get_calls: list[str] = []
        self.set_calls: list[tuple[str, str, int | None]] = []
        self.incr_calls: list[str] = []

    async def get(self, key: str) -> str | None:
        self.get_calls.append(key)
        return self.store.get(key)

    async def set(self, key: str, value: str, ex: int | None = None) -> bool:
        self.set_calls.append((key, value, ex))
        self.store[key] = value
        return True

    async def incr(self, key: str) -> int:
        self.incr_calls.append(key)
        next_val = int(self.store.get(key, "0")) + 1
        self.store[key] = str(next_val)
        return next_val


class BrokenAsyncRedis:
    """Async Redis double that raises ConnectionError on every operation."""

    async def get(self, key: str) -> str | None:
        raise ConnectionError(f"Redis connection failed on get({key})")

    async def set(self, key: str, value: str, ex: int | None = None) -> bool:
        raise ConnectionError(f"Redis connection failed on set({key})")

    async def incr(self, key: str) -> int:
        raise ConnectionError(f"Redis connection failed on incr({key})")


@pytest_asyncio.fixture
async def current_user(auth_headers: dict[str, str], db_session: AsyncSession) -> UserModel:
    """Resolve UserModel for current test auth session."""
    token = auth_headers["Authorization"].split(" ")[1]
    claims = AuthService.decode_token(token)
    user_id = UUID(claims["sub"])
    user = await db_session.get(UserModel, user_id)
    assert user is not None
    return user


@contextmanager
def capture_sql_statements(session: AsyncSession) -> Any:
    """Record SQL statements executed on the session's underlying sync engine."""
    statements: list[str] = []
    sync_engine = session.bind.sync_engine if hasattr(session.bind, "sync_engine") else session.bind

    def _before_cursor_execute(
        conn: Any, cursor: Any, statement: str, parameters: Any, context: Any, executemany: bool
    ) -> None:
        statements.append(statement)

    event.listen(sync_engine, "before_cursor_execute", _before_cursor_execute)
    try:
        yield statements
    finally:
        event.remove(sync_engine, "before_cursor_execute", _before_cursor_execute)


@pytest.mark.asyncio
async def test_library_graph_projection_excludes_embedding_and_uses_redis_cache(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify GraphNodeModel projection omits embedding, caches in Redis, and respects version invalidation."""
    from api.services import graph_cache_service as gcs_mod
    from api.services.graph_cache_service import GraphCacheService, invalidate_user_graph_cache
    from api.v1.endpoints import library as library_ep

    fake_redis = FakeAsyncRedis()
    cache_svc = GraphCacheService(redis_client=fake_redis)
    monkeypatch.setattr(gcs_mod, "_graph_cache_service", cache_svc)
    monkeypatch.setattr(library_ep, "get_graph_cache_service", lambda: cache_svc)

    doc = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        title="Graph Projection Paper",
        filename="projection.pdf",
        status="ready",
        content_hash=f"hash_{uuid4().hex[:8]}",
        file_size_bytes=2048,
        is_persistent=True,
    )
    node_paper = GraphNodeModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc.id,
        node_type="Paper",
        canonical_name="graph_projection_paper",
        display_name="Graph Projection Paper",
        embedding=[0.123] * 1536,
    )
    node_method = GraphNodeModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc.id,
        node_type="Method",
        canonical_name="sparse_projection",
        display_name="Sparse Projection",
        embedding=[0.456] * 1536,
    )
    edge = GraphEdgeModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc.id,
        source_node_id=node_paper.id,
        target_node_id=node_method.id,
        edge_type="PROPOSES",
        weight=1.0,
    )
    db_session.add(doc)
    await db_session.flush()
    db_session.add_all([node_paper, node_method])
    await db_session.flush()
    db_session.add(edge)
    await db_session.commit()

    # 1. First request: DB query runs, GraphNodeModel SELECT omits embedding, payload is cached
    with capture_sql_statements(db_session) as stmts_first:
        resp1 = await async_client.get("/api/v1/library/graph", headers=auth_headers)

    assert resp1.status_code == 200, resp1.text
    data1 = resp1.json()["data"]
    assert data1["total_nodes"] == 2
    assert data1["total_edges"] == 1

    graph_node_selects = [s for s in stmts_first if "FROM graph_nodes" in s]
    assert graph_node_selects, "Expected a SQL SELECT from graph_nodes on cache miss"
    for sql in graph_node_selects:
        select_clause = sql.split("FROM graph_nodes", 1)[0]
        assert "embedding" not in select_clause.lower(), (
            f"GraphNodeModel projection must NOT select embedding column: {sql}"
        )

    expected_v0_key = f"verischolar:graph:{current_user.id}:v0:all:1:0"
    assert any(k == expected_v0_key and ex == 300 for k, _, ex in fake_redis.set_calls)

    # 2. Second request: served from Redis without querying documents/graph_nodes/graph_edges
    with capture_sql_statements(db_session) as stmts_second:
        resp2 = await async_client.get("/api/v1/library/graph", headers=auth_headers)

    assert resp2.status_code == 200, resp2.text
    assert resp2.json()["data"] == data1
    graph_db_queries = [
        s
        for s in stmts_second
        if any(tbl in s for tbl in ("FROM documents", "FROM graph_nodes", "FROM graph_edges"))
    ]
    assert graph_db_queries == [], f"Expected Redis cache hit, but SQL ran: {graph_db_queries}"

    # 3. Invalidate cache -> version increments -> next request recomputes from DB
    await invalidate_user_graph_cache(current_user.id)
    assert f"verischolar:graph_ver:{current_user.id}" in fake_redis.incr_calls

    doc2 = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        title="Fresh Second Paper",
        filename="fresh.pdf",
        status="ready",
        content_hash=f"hash_{uuid4().hex[:8]}",
        file_size_bytes=1024,
        is_persistent=True,
    )
    db_session.add(doc2)
    await db_session.commit()

    with capture_sql_statements(db_session) as stmts_third:
        resp3 = await async_client.get("/api/v1/library/graph", headers=auth_headers)

    assert resp3.status_code == 200, resp3.text
    data3 = resp3.json()["data"]
    assert data3["total_nodes"] == 3
    assert any("FROM documents" in s for s in stmts_third)
    expected_v1_key = f"verischolar:graph:{current_user.id}:v1:all:1:0"
    assert any(k == expected_v1_key and ex == 300 for k, _, ex in fake_redis.set_calls)


@pytest.mark.asyncio
async def test_library_graph_handles_redis_failure_gracefully(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify GET /api/v1/library/graph still returns 200 when Redis raises ConnectionError."""
    from api.services.graph_cache_service import GraphCacheService
    from api.v1.endpoints import library as library_ep

    broken_cache = GraphCacheService(redis_client=BrokenAsyncRedis())
    monkeypatch.setattr(library_ep, "get_graph_cache_service", lambda: broken_cache)

    doc = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        title="Resilient Fallback Paper",
        filename="resilient.pdf",
        status="ready",
        content_hash=f"hash_{uuid4().hex[:8]}",
        file_size_bytes=1024,
        is_persistent=True,
    )
    db_session.add(doc)
    await db_session.commit()

    resp = await async_client.get("/api/v1/library/graph", headers=auth_headers)
    assert resp.status_code == 200, resp.text
    payload = resp.json()["data"]
    assert payload["total_nodes"] >= 1
    assert any(n["label"] == "Resilient Fallback Paper" for n in payload["nodes"])


@pytest.mark.asyncio
async def test_folder_and_document_mutations_invalidate_graph_cache(
    db_session: AsyncSession,
    current_user: UserModel,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify FolderService and documents.py mutations invoke invalidate_user_graph_cache(user_id)."""
    from api.services import folder_service as folder_svc_mod
    from api.v1.endpoints import documents as docs_ep

    folder_inv_spy = AsyncMock()
    docs_inv_spy = AsyncMock()
    monkeypatch.setattr(folder_svc_mod, "invalidate_user_graph_cache", folder_inv_spy)
    monkeypatch.setattr(docs_ep, "invalidate_user_graph_cache", docs_inv_spy)

    # --- FolderService mutations ---
    parent_folder = FolderModel(id=uuid4(), user_id=current_user.id, name="Parent")
    child_folder = FolderModel(id=uuid4(), user_id=current_user.id, name="Child")
    doc = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        title="Folder Test Paper",
        filename="folder_test.pdf",
        status="completed",
        content_hash=f"hash_{uuid4().hex[:8]}",
        file_size_bytes=1024,
        is_persistent=True,
    )
    db_session.add_all([parent_folder, child_folder, doc])
    await db_session.commit()

    folder_svc = FolderService(db_session)
    monkeypatch.setattr(folder_svc, "_refresh_community_summaries", AsyncMock())

    await folder_svc.assign_documents(current_user.id, child_folder.id, [doc.id])
    assert folder_inv_spy.await_count == 1
    folder_inv_spy.assert_awaited_with(current_user.id)

    await folder_svc.update_folder(
        current_user.id,
        child_folder.id,
        FolderUpdateRequest(name="Renamed Child", parent_id=parent_folder.id),
    )
    assert folder_inv_spy.await_count == 2

    await folder_svc.remove_documents(current_user.id, child_folder.id, [doc.id])
    assert folder_inv_spy.await_count == 3

    await folder_svc.delete_folder(current_user.id, child_folder.id)
    assert folder_inv_spy.await_count == 4

    # --- documents.py mutations ---
    # 1. toggle_star_document
    mock_graph_ext = MagicMock()
    mock_graph_ext.extract_paper_entities = AsyncMock(return_value={"nodes": [], "edges": []})
    mock_graph_ext.ingest_paper_graph = AsyncMock()
    mock_graph_ext.prune_document_graph = AsyncMock()

    await docs_ep.toggle_star_document(
        document_id=doc.id,
        payload=None,
        current_user=current_user,
        db=db_session,
        graph_extraction_service=mock_graph_ext,
    )
    assert docs_inv_spy.await_count == 1
    docs_inv_spy.assert_awaited_with(current_user.id)

    # 2. toggle_star_reference (unstar branch for deterministic DB test)
    ref_target_doc = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        title="Referenced Starred Paper",
        filename="ref.pdf",
        status="completed",
        content_hash=f"hash_{uuid4().hex[:8]}",
        file_size_bytes=512,
        is_persistent=True,
        is_starred=True,
    )
    db_session.add(ref_target_doc)
    await db_session.flush()
    ref_item = ReferenceItemModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc.id,
        ref_index=1,
        raw_text="Ref 1",
        parsed_title="Referenced Starred Paper",
        resolved_document_id=ref_target_doc.id,
    )
    db_session.add(ref_item)
    await db_session.commit()

    await docs_ep.toggle_star_reference(
        document_id=doc.id,
        ref_index=1,
        current_user=current_user,
        db=db_session,
        doc_service=MagicMock(),
        resolver=MagicMock(),
        graph_extraction_service=mock_graph_ext,
    )
    assert docs_inv_spy.await_count == 2

    # 3. delete_document
    mock_doc_svc = MagicMock()
    mock_doc_svc.delete_document = AsyncMock(return_value=True)
    await docs_ep.delete_document(
        document_id=doc.id,
        current_user=current_user,
        db=db_session,
        service=mock_doc_svc,
    )
    assert docs_inv_spy.await_count == 3

    # 4. run_graph_extraction_background & run_graph_prune_background
    bg_doc = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        title="BG Extraction Doc",
        filename="bg.pdf",
        status="completed",
        content_hash=f"hash_{uuid4().hex[:8]}",
        file_size_bytes=512,
        is_persistent=True,
    )
    from api.db.models.chunk import DocumentChunkModel

    db_session.add(bg_doc)
    await db_session.flush()
    bg_chunk = DocumentChunkModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=bg_doc.id,
        chunk_index=0,
        page_number=1,
        content="Sample text for graph extraction.",
    )
    db_session.add(bg_chunk)
    await db_session.commit()

    class _SessionCtx:
        def __init__(self, sess: AsyncSession) -> None:
            self._sess = sess

        async def __aenter__(self) -> AsyncSession:
            return self._sess

        async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
            return None

    mock_rag_svc = MagicMock()
    mock_rag_svc.refresh_folder_community_summary = AsyncMock()
    with (
        patch("api.db.session.AsyncSessionLocal", return_value=_SessionCtx(db_session)),
        patch("api.services.graph_rag_service.GraphRAGService", return_value=mock_rag_svc),
        patch("api.deps.get_embedding_service", return_value=MagicMock()),
    ):
        await docs_ep.run_graph_extraction_background(
            document_id=bg_doc.id,
            user_id=current_user.id,
            graph_extraction_service=mock_graph_ext,
        )
        assert docs_inv_spy.await_count == 4

        await docs_ep.run_graph_prune_background(
            document_id=bg_doc.id,
            user_id=current_user.id,
            graph_extraction_service=mock_graph_ext,
        )
        assert docs_inv_spy.await_count == 5


@pytest.mark.asyncio
async def test_stream_document_file_uses_private_cache_control_and_vary_authorization(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
    current_user: UserModel,
) -> None:
    """Verify PDF streaming returns private Cache-Control and Vary: Authorization."""
    pdf_bytes = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF"
    doc = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        title="Private Security PDF",
        filename="private_paper.pdf",
        status="completed",
        content_hash="abc123def456",
        file_size_bytes=len(pdf_bytes),
        access_status="open_access_pdf",
    )
    db_session.add(doc)
    await db_session.commit()

    async def _fake_stream(*args: Any, **kwargs: Any) -> AsyncIterator[bytes]:
        yield pdf_bytes

    mock_storage = MagicMock()
    mock_storage.blob_exists = AsyncMock(return_value=True)
    mock_storage.stream_blob_range = _fake_stream

    service = DocumentService(storage=mock_storage)
    _, headers, status_code = await service.get_document_file_stream(
        document_id=doc.id,
        user_id=current_user.id,
        db=db_session,
    )
    assert status_code == 200
    assert headers["Cache-Control"] == "private, max-age=86400, immutable"
    assert "public" not in headers["Cache-Control"]
    assert headers.get("Vary") == "Authorization"

    from api import app
    from api.deps import get_document_service

    app.dependency_overrides[get_document_service] = lambda: service
    try:
        resp = await async_client.get(
            f"/api/v1/documents/{doc.id}/file",
            headers=auth_headers,
        )
        assert resp.status_code == 200
        assert resp.headers["cache-control"] == "private, max-age=86400, immutable"
        assert "public" not in resp.headers["cache-control"]
        assert resp.headers.get("vary") == "Authorization"
    finally:
        app.dependency_overrides.pop(get_document_service, None)


@pytest.mark.asyncio
async def test_upload_and_star_document_commit_before_returning(
    current_user: UserModel,
) -> None:
    """Live E2E regression: upload_document and star_document commit DB before queueing bg tasks."""
    from datetime import UTC, datetime

    from api.schemas.document import (
        DocumentLinks,
        DocumentStarResponseData,
        DocumentUploadResponseData,
    )
    from api.v1.endpoints import documents as docs_ep
    from fastapi import BackgroundTasks

    doc_id = uuid4()
    now = datetime.now(UTC)

    mock_db = MagicMock()
    mock_db.commit = AsyncMock()

    mock_service = MagicMock()
    mock_service.upload_document = AsyncMock(
        return_value=DocumentUploadResponseData(
            id=doc_id,
            filename="paper.pdf",
            title="Paper",
            file_size_bytes=100,
            content_hash="deadbeef",
            status="uploaded",
            stage="queued",
            progress=0,
            is_persistent=True,
            created_at=now,
            links=DocumentLinks(
                self_url=f"/api/v1/documents/{doc_id}",
                status_url=f"/api/v1/documents/{doc_id}/status",
                file_url=f"/api/v1/documents/{doc_id}/file",
                parse_url=f"/api/v1/documents/{doc_id}:parse",
            ),
        )
    )
    mock_service.star_document = AsyncMock(
        return_value=DocumentStarResponseData(
            id=doc_id,
            filename="paper.pdf",
            title="Paper",
            status="uploaded",
            is_persistent=True,
            is_starred=True,
            starred_at=now,
            updated_at=now,
        )
    )

    bg_tasks = BackgroundTasks()
    mock_graph_ext = MagicMock()

    with patch(
        "api.v1.endpoints.documents.invalidate_user_graph_cache",
        new_callable=AsyncMock,
    ):
        await docs_ep.upload_document(
            background_tasks=bg_tasks,
            file=MagicMock(),
            session_id=None,
            folder_id=None,
            current_user=current_user,
            db=mock_db,
            service=mock_service,
            graph_extraction_service=mock_graph_ext,
        )
        assert mock_db.commit.await_count == 1

        await docs_ep.star_document(
            document_id=doc_id,
            payload=None,
            toggle=False,
            background_tasks=bg_tasks,
            current_user=current_user,
            db=mock_db,
            service=mock_service,
            graph_extraction_service=mock_graph_ext,
        )
        assert mock_db.commit.await_count == 2
