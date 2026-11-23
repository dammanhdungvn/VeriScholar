"""Tests for private chat image attachments, turn metadata columns, and follow-up suggestions."""

from __future__ import annotations

import base64
from pathlib import Path
from uuid import uuid4

import pytest
from api.core.config import settings
from api.db.init_db import ensure_database_schema
from api.db.models import (
    ChatAttachmentModel,
    DraftMessageModel,
    DraftModel,
    GraphMessageModel,
    ResearchSessionModel,
    SessionTurnModel,
    UserModel,
)
from api.db.session import engine
from api.services.chat_attachment_service import (
    MAX_ATTACHMENT_BYTES,
    build_current_turn_image_inputs,
    format_history_attachments_summary,
    get_owned_attachment_bytes,
    validate_and_store_image,
)
from api.services.follow_up_service import build_follow_up_suggestions
from fastapi import HTTPException
from httpx import AsyncClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

PNG_BYTES = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
JPEG_BYTES = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"
WEBP_BYTES = b"RIFF\x18\x00\x00\x00WEBPvp8 \x0c\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00"


async def _register_user_headers(async_client: AsyncClient) -> tuple[dict[str, str], str]:
    email = f"attach.{uuid4().hex[:8]}@vnu.edu.vn"
    res = await async_client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "Password123!",
            "full_name": "Attachment Tester",
        },
    )
    assert res.status_code in (200, 201)
    body = res.json()
    data = body.get("data", body)
    token = data.get("access_token") or data.get("tokens", {}).get("access_token", "")
    user_id = str(data.get("user", {}).get("id") or data.get("id", ""))
    return {"Authorization": f"Bearer {token}"}, user_id


@pytest.mark.asyncio
async def test_upload_valid_png_jpeg_webp_and_private_fetch_isolation(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Valid PNG/JPEG/WEBP uploads succeed, store privately, and isolate across users (404)."""
    monkeypatch.setattr(settings, "STORAGE_DIR", tmp_path / "blobs")

    # 1. Upload PNG
    res_png = await async_client.post(
        "/api/v1/attachments:upload",
        headers=auth_headers,
        data={"workspace_type": "reading"},
        files={"file": ("figure1.png", PNG_BYTES, "image/png")},
    )
    assert res_png.status_code == 201, res_png.text
    png_payload = res_png.json()["data"]
    assert png_payload["filename"] == "figure1.png"
    assert png_payload["mime_type"] == "image/png"
    assert png_payload["size_bytes"] == len(PNG_BYTES)
    assert png_payload["url"] == f"/api/v1/attachments/{png_payload['id']}"
    assert "text_summary" in png_payload

    # Verify private file path on disk (outside blobs, inside chat_attachments/{user_id}/)
    att_row = (
        await db_session.execute(
            select(ChatAttachmentModel).where(ChatAttachmentModel.id == png_payload["id"])
        )
    ).scalar_one()
    expected_root = (tmp_path / "chat_attachments").resolve()
    stored_path = Path(att_row.storage_path).resolve()
    assert stored_path.is_relative_to(expected_root)
    assert stored_path.exists()
    assert stored_path.read_bytes() == PNG_BYTES

    # 2. Upload JPEG & WEBP
    res_jpg = await async_client.post(
        "/api/v1/attachments:upload",
        headers=auth_headers,
        data={"workspace_type": "graph"},
        files={"file": ("scan.jpg", JPEG_BYTES, "application/octet-stream")},
    )
    assert res_jpg.status_code == 201
    assert res_jpg.json()["data"]["mime_type"] == "image/jpeg"

    res_webp = await async_client.post(
        "/api/v1/attachments:upload",
        headers=auth_headers,
        data={"workspace_type": "writing"},
        files={"file": ("chart.webp", WEBP_BYTES, "image/webp")},
    )
    assert res_webp.status_code == 201
    assert res_webp.json()["data"]["mime_type"] == "image/webp"

    # 3. Owner can fetch raw image bytes with private cache header
    get_own = await async_client.get(png_payload["url"], headers=auth_headers)
    assert get_own.status_code == 200
    assert get_own.content == PNG_BYTES
    assert get_own.headers["content-type"].startswith("image/png")
    assert "private" in get_own.headers.get("cache-control", "")

    # 4. Different user gets 404 (not 403)
    other_headers, _ = await _register_user_headers(async_client)
    get_other = await async_client.get(png_payload["url"], headers=other_headers)
    assert get_other.status_code == 404

    # 5. Unauthenticated request gets 401
    get_anon = await async_client.get(png_payload["url"])
    assert get_anon.status_code == 401


@pytest.mark.asyncio
async def test_upload_rejects_spoofed_empty_and_oversized_files(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reject spoofed HTML/non-image with 400, empty with 400, and >10MB with 413."""
    monkeypatch.setattr(settings, "STORAGE_DIR", tmp_path / "blobs")

    # Spoofed HTML claiming to be image/png
    res_spoof = await async_client.post(
        "/api/v1/attachments:upload",
        headers=auth_headers,
        files={"file": ("evil.png", b"<html><script>alert(1)</script></html>", "image/png")},
    )
    assert res_spoof.status_code == 400
    assert res_spoof.json()["error"]["code"] == "INVALID_IMAGE_TYPE"

    # Empty file
    res_empty = await async_client.post(
        "/api/v1/attachments:upload",
        headers=auth_headers,
        files={"file": ("empty.png", b"", "image/png")},
    )
    assert res_empty.status_code == 400

    # Oversized (> 10MB)
    oversized = PNG_BYTES + (b"\x00" * (MAX_ATTACHMENT_BYTES + 1 - len(PNG_BYTES)))
    res_large = await async_client.post(
        "/api/v1/attachments:upload",
        headers=auth_headers,
        files={"file": ("huge.png", oversized, "image/png")},
    )
    assert res_large.status_code == 413
    assert res_large.json()["error"]["code"] == "FILE_TOO_LARGE"


@pytest.mark.asyncio
async def test_service_image_inputs_history_summary_and_path_traversal_guard(
    db_session: AsyncSession,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify build_current_turn_image_inputs, format_history_attachments_summary, and path guard."""
    monkeypatch.setattr(settings, "STORAGE_DIR", tmp_path / "blobs")

    user = UserModel(
        id=uuid4(),
        email=f"svc.{uuid4().hex[:8]}@vnu.edu.vn",
        full_name="Service User",
        hashed_password="x",
    )
    other_user = UserModel(
        id=uuid4(),
        email=f"other.{uuid4().hex[:8]}@vnu.edu.vn",
        full_name="Other User",
        hashed_password="x",
    )
    db_session.add_all([user, other_user])
    await db_session.flush()

    att = await validate_and_store_image(
        db_session,
        user_id=user.id,
        workspace_type="reading",
        filename="../nested/architecture.png",
        content_bytes=PNG_BYTES,
        declared_content_type="image/png",
    )
    assert att.filename == "architecture.png"
    assert att.mime_type == "image/png"

    att.text_summary = "Transformer encoder-decoder block diagram"
    await db_session.flush()

    blocks, meta = await build_current_turn_image_inputs(db_session, user.id, [att.id])
    assert len(blocks) == 1
    expected_b64 = base64.b64encode(PNG_BYTES).decode("ascii")
    assert blocks[0] == {
        "type": "input_image",
        "image_url": f"data:image/png;base64,{expected_b64}",
    }
    assert len(meta) == 1
    assert meta[0] == {
        "id": str(att.id),
        "filename": "architecture.png",
        "mime_type": "image/png",
        "size_bytes": len(PNG_BYTES),
        "url": f"/api/v1/attachments/{att.id}",
        "text_summary": "Transformer encoder-decoder block diagram",
    }

    # Cross-user build_current_turn_image_inputs must raise 404
    with pytest.raises(HTTPException) as exc_info:
        await build_current_turn_image_inputs(db_session, other_user.id, [att.id])
    assert exc_info.value.status_code == 404

    # History summary formatting: empty vs populated, never contains base64
    assert format_history_attachments_summary([]) == ""
    assert format_history_attachments_summary(None) == ""
    summary_text = format_history_attachments_summary(meta)
    assert "[Attached Image Summary:" in summary_text
    assert "architecture.png" in summary_text
    assert "Transformer encoder-decoder block diagram" in summary_text
    assert "base64" not in summary_text
    assert expected_b64 not in summary_text

    # Tampered storage_path outside base_root must be rejected
    outside_file = tmp_path / "secret.txt"
    outside_file.write_bytes(b"secret")
    att.storage_path = str(outside_file)
    await db_session.flush()
    with pytest.raises(HTTPException) as path_exc:
        await get_owned_attachment_bytes(db_session, user.id, att.id)
    assert path_exc.value.status_code in (400, 404)


@pytest.mark.asyncio
async def test_turn_metadata_columns_and_idempotent_schema(db_session: AsyncSession) -> None:
    """Verify SessionTurnModel, GraphMessageModel, DraftMessageModel persist new metadata columns."""
    async with engine.begin() as conn:
        await ensure_database_schema(conn)
        res = await conn.execute(
            text(
                """
                SELECT table_name, column_name
                FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND table_name IN ('chat_attachments', 'session_turns', 'graph_messages', 'draft_messages')
                """
            )
        )
        cols_by_table: dict[str, set[str]] = {}
        for tbl, col in res.fetchall():
            cols_by_table.setdefault(tbl, set()).add(col)

    assert {
        "id",
        "user_id",
        "workspace_type",
        "filename",
        "mime_type",
        "size_bytes",
        "storage_path",
        "text_summary",
    }.issubset(cols_by_table.get("chat_attachments", set()))
    for tbl in ("session_turns", "graph_messages", "draft_messages"):
        assert {"quotes_metadata", "attachments_metadata", "follow_up_suggestions"}.issubset(
            cols_by_table.get(tbl, set())
        )

    user = UserModel(
        id=uuid4(),
        email=f"cols.{uuid4().hex[:8]}@vnu.edu.vn",
        full_name="Columns Tester",
        hashed_password="x",
    )
    db_session.add(user)
    await db_session.flush()

    session = ResearchSessionModel(id=uuid4(), user_id=user.id, title="Reading Thread")
    draft = DraftModel(id=uuid4(), user_id=user.id, title="Draft Thread")
    db_session.add_all([session, draft])
    await db_session.flush()

    quotes = [{"text": "Attention is all you need", "page": 1}]
    attachments = [
        {"id": str(uuid4()), "filename": "fig.png", "mime_type": "image/png", "size_bytes": 10}
    ]
    followups = ["How does scaled dot-product attention scale?", "Compare with RNN complexity?"]

    turn = SessionTurnModel(
        user_id=user.id,
        session_id=session.id,
        question="Explain attention",
        answer="Attention weights values.",
        quotes_metadata=quotes,
        attachments_metadata=attachments,
        follow_up_suggestions=followups,
    )
    graph_msg = GraphMessageModel(
        user_id=user.id,
        thread_id=session.id,
        role="assistant",
        content="Graph insight",
        quotes_metadata=quotes,
        attachments_metadata=attachments,
        follow_up_suggestions=followups,
    )
    draft_msg = DraftMessageModel(
        user_id=user.id,
        draft_id=draft.id,
        thread_id=session.id,
        role="assistant",
        content="Draft insight",
        quotes_metadata=quotes,
        attachments_metadata=attachments,
        follow_up_suggestions=followups,
    )
    db_session.add_all([turn, graph_msg, draft_msg])
    await db_session.flush()

    assert turn.quotes_metadata == quotes
    assert graph_msg.attachments_metadata == attachments
    assert draft_msg.follow_up_suggestions == followups


def test_build_follow_up_suggestions_strips_cites_and_is_bounded() -> None:
    """Follow-up generator returns 2-3 concise grounded prompts with zero [Cite:...] tags."""
    question = "How does FlashAttention reduce HBM memory I/O compared to standard Attention?"
    answer = (
        "FlashAttention uses tiling and online softmax recomputation to keep intermediate "
        "matrices in SRAM [Cite: Dao et al., 2022, p. 4] rather than writing to HBM [Cite: chunk_12]."
    )
    for ws in ("reading", "graph", "writing"):
        suggestions = build_follow_up_suggestions(question, answer, workspace_type=ws)
        assert 2 <= len(suggestions) <= 3
        for s in suggestions:
            assert isinstance(s, str) and len(s.strip()) > 0
            assert len(s) <= 90
            assert "[Cite:" not in s
            assert "[cite:" not in s
            assert "]" not in s

    # Determinism check
    assert build_follow_up_suggestions(question, answer, "reading") == build_follow_up_suggestions(
        question, answer, "reading"
    )

    # Minimal/empty input safety
    fallback = build_follow_up_suggestions("", "")
    assert 2 <= len(fallback) <= 3
    assert all(0 < len(s) <= 90 for s in fallback)

    # Vietnamese input safety & [Cite:...] stripping
    vi_suggestions = build_follow_up_suggestions(
        "Cơ chế Self-Attention hoạt động như thế nào?",
        "Self-Attention tính điểm tương đồng giữa Query và Key [Cite: Vaswani et al., p. 3].",
        workspace_type="reading",
    )
    assert 2 <= len(vi_suggestions) <= 3
    assert all(0 < len(s) <= 90 and "[Cite:" not in s and "]" not in s for s in vi_suggestions)
