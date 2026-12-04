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


def test_build_follow_up_suggestions_avoids_garbage_terms_and_internal_names() -> None:
    """Follow-ups never slot prompt verbs, partial titles, compiler names, or platform names."""
    # Case 1: Reading summary prompt ("summary paper") must never suggest "của Summary?" or "Attention Is"
    reading_sugs = build_follow_up_suggestions(
        "summary paper",
        "Tóm tắt: Attention Is All You Need\n"
        "Bài báo đề xuất Transformer với cơ chế self-attention và Multi-Head Attention, "
        "đạt 28.4 BLEU trên WMT 2014.",
        workspace_type="reading",
    )
    assert 2 <= len(reading_sugs) <= 3
    joined_reading = " ".join(reading_sugs)
    assert "Summary" not in joined_reading
    assert "Attention Is" not in joined_reading

    # Case 2: Writing cleanup/compile turn must never suggest "CLSILatexCompiler và PDF"
    writing_sugs = build_follow_up_suggestions(
        "xóa bỏ những file và thư mục thừa",
        "Đã xóa thư mục images/ và file references.bib. "
        "Đã kiểm tra bằng CLSILatexCompiler: biên dịch thành công với pdfLaTeX, "
        "cảnh báo Overfull \\hbox ở dòng 25-28.",
        workspace_type="writing",
    )
    assert 2 <= len(writing_sugs) <= 3
    joined_writing = " ".join(writing_sugs)
    assert "CLSILatexCompiler" not in joined_writing
    assert "So sánh" not in joined_writing

    # Case 3 & 4: Graph abstention must never leak VeriScholar or Vietnamese fragment "truy"
    graph_sugs = build_follow_up_suggestions(
        "tìm ở toàn bộ paper đi",
        "Mình đã tìm trên toàn bộ phạm vi có thể truy cập, nhưng phiên này đang bị "
        "giới hạn ở folder Computer Vision (VeriScholar). Kết quả hiện có không chứa bằng chứng.",
        workspace_type="graph",
    )
    assert 2 <= len(graph_sugs) <= 3
    joined_graph = " ".join(graph_sugs)
    assert "VeriScholar" not in joined_graph
    assert " truy " not in f" {joined_graph} "
    assert "So sánh Computer Vision" not in joined_graph


@pytest.mark.asyncio
async def test_generate_follow_up_suggestions_uses_llm_and_falls_back_on_error() -> None:
    """Async LLM follow-up generator returns sanitized LLM prompts and falls back cleanly on error."""
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from api.services.ai_tracing_service import AITracingService
    from api.services.follow_up_service import generate_follow_up_suggestions

    fake_response = SimpleNamespace(
        output_text=(
            '{"suggestions": ['
            '"Cơ chế Multi-Head Attention cải thiện biểu diễn ngữ cảnh ra sao?",'
            '"So sánh độ phức tạp Self-Attention với RNN trên chuỗi dài?",'
            '"Hỏi thêm về VeriScholar hybrid search?"'
            "]}"
        ),
        usage=SimpleNamespace(input_tokens=120, output_tokens=45, total_tokens=165),
    )
    mock_client = SimpleNamespace(
        responses=SimpleNamespace(create=AsyncMock(return_value=fake_response))
    )
    tracer = AITracingService(enabled=False)

    sugs = await generate_follow_up_suggestions(
        "summary paper",
        "Tóm tắt Attention Is All You Need: Transformer dùng Multi-Head Attention.",
        workspace_type="reading",
        ai_tracing=tracer,
        client=mock_client,
    )
    assert len(sugs) == 2
    assert "Multi-Head Attention" in sugs[0]
    assert all("VeriScholar" not in s and "hybrid search" not in s.lower() for s in sugs)
    mock_client.responses.create.assert_awaited_once()
    call_kwargs = mock_client.responses.create.await_args.kwargs
    # OpenAI Responses API requires 'json' in input when text.format.type == 'json_object'
    assert "json" in str(call_kwargs.get("input", "")).lower()

    # Error fallback returns deterministic safe suggestions
    failing_client = SimpleNamespace(
        responses=SimpleNamespace(create=AsyncMock(side_effect=RuntimeError("timeout")))
    )
    fallback_sugs = await generate_follow_up_suggestions(
        "summary paper",
        "Tóm tắt Attention Is All You Need: Transformer dùng Multi-Head Attention.",
        workspace_type="reading",
        ai_tracing=tracer,
        client=failing_client,
    )
    assert 2 <= len(fallback_sugs) <= 3
    assert all("Summary" not in s for s in fallback_sugs)


def test_build_follow_up_suggestions_rejects_unaccented_vietnamese_starters_like_hai() -> None:
    """Vietnamese sentence starters without diacritics (Hai, Ba, Tuy, Theo, Layer) must never become terms."""
    from api.services.follow_up_service import build_follow_up_suggestions

    sugs = build_follow_up_suggestions(
        "nếu không có paper này thì sao?",
        (
            "Nếu ý bạn là nếu không có hai bài báo này thì sao, cần phân biệt giữa không có bài báo "
            "và không có phương pháp. Hai khả năng không giống nhau: Transformer dùng Self-Attention "
            "còn Layer normalization chuẩn hóa tín hiệu bên trong layer."
        ),
        workspace_type="reading",
    )
    joined = " | ".join(sugs)
    assert "Hai" not in joined
    assert "với Layer " not in joined
    assert any("Transformer" in s or "Self-Attention" in s for s in sugs)

    # Any plain TitleCase sentence-start Vietnamese word (e.g. 'Xin' in 'Xin lỗi...') must be
    # rejected automatically even without a custom stopword entry, preserving real terms like RotatE.
    graph_sugs = build_follow_up_suggestions(
        "sao tôi không thấy 2 paper đó phát sáng",
        (
            "Xin lỗi, lúc trước tôi chỉ gợi ý tên bài mà chưa làm chúng phát sáng trên đồ thị. "
            "Tôi đã làm nổi bật cả RotatE: Knowledge Graph Embedding và GraphRAG."
        ),
        workspace_type="graph",
    )
    graph_joined = " | ".join(graph_sugs)
    assert "Xin" not in graph_joined
    assert "RotatE" in graph_joined or "GraphRAG" in graph_joined


def test_clsi_ensure_vector_t1_font_prevents_bitmap_pk_fonts() -> None:
    """CLSI injects lmodern on the same line when [T1]{fontenc} has no vector font package."""
    from api.services.clsi_latex_compiler import CLSILatexCompiler

    tex_bitmap = (
        "\\documentclass{article}\n\\usepackage[T1]{fontenc}\n\\begin{document}Hi\\end{document}\n"
    )
    fixed = CLSILatexCompiler._ensure_vector_t1_font(tex_bitmap)
    assert "\\usepackage[T1]{fontenc}\\usepackage{lmodern}" in fixed
    # Line count must stay identical so SyncTeX coordinates never drift
    assert fixed.count("\n") == tex_bitmap.count("\n")

    tex_with_lmodern = (
        "\\documentclass{article}\n"
        "\\usepackage[T1]{fontenc}\n"
        "\\usepackage{lmodern}\n"
        "\\begin{document}Hi\\end{document}\n"
    )
    assert CLSILatexCompiler._ensure_vector_t1_font(tex_with_lmodern) == tex_with_lmodern


def test_inline_followup_stream_filter_hides_trailer_and_extracts_followups() -> None:
    """InlineFollowUpStreamFilter streams normal math ('n < d') immediately and hides trailer."""
    from api.services.follow_up_service import (
        InlineFollowUpStreamFilter,
        strip_inline_follow_ups,
    )

    flt = InlineFollowUpStreamFilter()
    chunks = [
        "Self-attention nhanh hơn khi $n < d$. ",
        "Kết luận ngắn gọn.\n<<",
        "<FOLLOW_UP",
        'S>>>["So sánh Self-Attention với RNN về độ phức tạp?", ',
        '"LayerNorm đặt trước hay sau attention hiệu quả hơn?", ',
        '"Hỏi về VeriScholar hybrid search?"]<<<END_FOLL',
        "OW_UPS>>>",
    ]
    visible_parts = [flt.feed(c) for c in chunks]
    rem, follow_ups = flt.finalize()
    visible_parts.append(rem)
    visible = "".join(visible_parts).rstrip()

    assert visible == "Self-attention nhanh hơn khi $n < d$. Kết luận ngắn gọn."
    assert "<<<FOLLOW_UPS>>>" not in visible
    assert follow_ups == [
        "So sánh Self-Attention với RNN về độ phức tạp?",
        "LayerNorm đặt trước hay sau attention hiệu quả hơn?",
    ]

    clean, extracted = strip_inline_follow_ups(
        'Câu trả lời đầy đủ.\n<<<FOLLOW_UPS>>>["So sánh ResNet với ViT?", '
        '"Hạn chế chính của Swin?", "3DGS dùng khi nào?"]<<<END_FOLLOW_UPS>>>'
    )
    assert clean == "Câu trả lời đầy đủ."
    assert extracted == [
        "So sánh ResNet với ViT?",
        "Hạn chế chính của Swin?",
        "3DGS dùng khi nào?",
    ]


@pytest.mark.asyncio
async def test_speculative_followup_runner_zero_freeze_when_ready_or_pending() -> None:
    """SpeculativeFollowUpRunner returns immediately if ready and never blocks event:done."""
    import asyncio
    from types import SimpleNamespace

    from api.services.follow_up_service import SpeculativeFollowUpRunner

    # Case 1: Speculative task finishes BEFORE stream ends -> immediate 0ms result, no pending task
    class _FastMockClient:
        class _Responses:
            async def create(self, **kwargs):
                return SimpleNamespace(
                    output_text=(
                        '{"suggestions": ["So sánh ResNet với ViT khi ít dữ liệu?", '
                        '"Swin Transformer giảm chi phí thế nào?", '
                        '"Khi nào nên chọn CNN thay vì ViT?"]}'
                    )
                )

        responses = _Responses()

    fast_runner = SpeculativeFollowUpRunner(
        "So sánh ResNet, ViT và Swin",
        "graph",
        defer=True,
        client=_FastMockClient(),
        min_chars=40,
    )
    fast_runner.feed("ResNet có inductive bias mạnh về tính cục bộ và tương đương dịch chuyển. ")
    await asyncio.sleep(0.02)
    immediate, pending = await fast_runner.resolve_for_done("Full final answer.")
    assert pending is None
    assert len(immediate) == 3

    # Case 2: Speculative task still running at stream end -> returns [] + pending task (0ms block)
    gate = asyncio.Event()

    class _SlowMockClient:
        class _Responses:
            async def create(self, **kwargs):
                await gate.wait()
                return SimpleNamespace(
                    output_text=(
                        '{"suggestions": ["Phân tích thêm về Swin?", '
                        '"So sánh độ phức tạp ViT và ResNet?"]}'
                    )
                )

        responses = _Responses()

    slow_runner = SpeculativeFollowUpRunner(
        "So sánh ResNet và Swin",
        "reading",
        defer=True,
        client=_SlowMockClient(),
        min_chars=20,
    )
    slow_runner.feed("ResNet dùng tích chập cục bộ còn Swin dùng cửa sổ trượt.")
    immediate2, pending2 = await slow_runner.resolve_for_done("Full answer.")
    assert immediate2 == []
    assert pending2 is not None and not pending2.done()
    gate.set()
    resolved = await pending2
    assert len(resolved) == 2
