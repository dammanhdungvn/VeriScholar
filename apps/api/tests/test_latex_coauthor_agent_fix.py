"""Tests verifying fixes for LatexCoauthorAgent, DraftService, and deps.py.

Covers:
1. deps.py SecretStr handling and graph_rag_service injection.
2. LatexCoauthorAgent.reason_and_plan context memory (main_tex, bib_content, steps).
3. Multi-tool chaining: query_library_graph_rag -> edit main.tex -> edit references.bib -> citation_grounding_verifier -> compile.
4. citation_grounding_verifier grounds missing citations from RAG context into references.bib.
5. DraftService.stream_chat_assist includes version and previous_snapshot in done SSE event.
6. DraftService.assist_draft invokes real LLM completions wrapped in Langfuse trace.
"""

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from api.agents.latex_agent import (
    LatexCoauthorAgent,
    OpenAIChatCompletionsAdapter,
    citation_grounding_verifier,
    reason_and_plan,
    tool_execution,
)
from api.core.config import settings
from api.deps import get_draft_service, get_graph_rag_service
from api.services.draft_service import DraftService
from core.domain.entities.draft import DraftRole
from pydantic import SecretStr


@pytest.mark.asyncio
async def test_deps_extracts_secret_str_and_injects_graph_rag() -> None:
    """Verify deps.get_draft_service unwraps SecretStr and injects GraphRAGService."""
    mock_db = MagicMock()
    mock_tracing = MagicMock()
    mock_graph_rag = MagicMock()
    mock_embed = MagicMock()

    with patch.object(settings, "OPENAI_API_KEY", SecretStr("sk-test-secret-key-12345")):
        with patch.object(settings, "ENVIRONMENT", "production"):
            service = get_draft_service(
                db=mock_db,
                ai_tracing=mock_tracing,
                graph_rag_service=mock_graph_rag,
            )

    assert service.graph_rag_service is mock_graph_rag
    assert service.ai_tracing is mock_tracing
    assert service.openai_client is not None
    # Verify the plain text secret key was passed, NOT '**********'
    assert service.openai_client.api_key == "sk-test-secret-key-12345"
    assert "******" not in service.openai_client.api_key

    # Also verify get_graph_rag_service does not overwrite mock_tracing or mock_embed
    graph_rag = get_graph_rag_service(embedding_service=mock_embed, ai_tracing=mock_tracing)
    assert graph_rag.ai_tracing is mock_tracing
    assert graph_rag.embedding_service is mock_embed


@pytest.mark.asyncio
async def test_latex_coauthor_agent_receives_main_tex_and_bib_context() -> None:
    """Verify reason_and_plan includes main_tex, bib_content, and steps history in prompt_messages."""
    mock_client = MagicMock()
    mock_client.chat = MagicMock()
    mock_client.chat.completions = MagicMock()

    # Configure return value
    tool_call_obj = MagicMock()
    tool_call_obj.function.name = "list_project_files"
    tool_call_obj.function.arguments = "{}"
    choice = MagicMock()
    choice.message.tool_calls = [tool_call_obj]
    choice.message.content = None
    mock_client.chat.completions.create = AsyncMock(return_value=MagicMock(choices=[choice]))

    state = {
        "draft_id": uuid4(),
        "user_id": uuid4(),
        "message": "Kiểm tra lại toàn bộ bài viết",
        "main_tex": "\\documentclass{article}\n\\title{Sample Paper}\n\\begin{document}\nSample content\n\\end{document}",
        "bib_content": "@article{sample2024, author={Author}, title={Paper}, year={2024}}",
        "steps": [
            {
                "tool": "query_library_graph_rag",
                "input": {"query": "sample query"},
                "output": {"answer": "Found 1 paper"},
            }
        ],
        "openai_client": mock_client,
    }

    await reason_and_plan(state)

    assert mock_client.chat.completions.create.called
    kwargs = mock_client.chat.completions.create.call_args.kwargs
    messages = kwargs.get("messages", [])

    # Flatten all message contents into one string for inspection
    all_content = " ".join(str(m.get("content", "")) for m in messages)

    # Must contain main_tex snippet
    assert "Sample Paper" in all_content or "Sample content" in all_content
    # Must contain bib_content snippet
    assert "sample2024" in all_content
    # Must contain previous step history
    assert "query_library_graph_rag" in all_content


@pytest.mark.asyncio
async def test_latex_coauthor_chains_rag_then_edits_both_tex_and_bib_and_verifies() -> None:
    """Verify agent chains query_library_graph_rag -> edit main.tex -> edit references.bib -> verifier -> compile."""
    mock_compiler = MagicMock()
    mock_compiler.compile = AsyncMock(
        return_value={
            "success": True,
            "pdf_path": "/tmp/test.pdf",
            "synctex_path": "/tmp/test.synctex",
            "diagnostics": [],
        }
    )

    mock_graph_rag = MagicMock()
    mock_graph_rag.query_graph = AsyncMock(
        return_value={
            "answer": "GraphRAG synthesis: Attention is effective.",
            "evidence_chunks": [
                {
                    "title": "Attention Mechanism in Transformers",
                    "author": "Vaswani, A.",
                    "year": 2017,
                    "text": "Self-attention mechanism captures global dependencies.",
                }
            ],
        }
    )

    # Client returns sequence of tool calls:
    # 1. query_library_graph_rag
    # 2. edit_latex_files (main.tex)
    # 3. edit_latex_files (references.bib)
    # 4. compile_latex_e2b
    tc1 = MagicMock()
    tc1.function.name = "query_library_graph_rag"
    tc1.function.arguments = '{"query": "Transformer attention"}'

    tc2 = MagicMock()
    tc2.function.name = "edit_latex_files"
    tc2.function.arguments = '{"target_file": "main.tex", "content": "\\\\documentclass{article}\\\\begin{document}\\\\cite{vaswani2017}\\\\end{document}"}'

    tc3 = MagicMock()
    tc3.function.name = "edit_latex_files"
    tc3.function.arguments = '{"target_file": "references.bib", "content": "@article{vaswani2017, author={Vaswani}, title={Attention}, year={2017}}"}'

    tc4 = MagicMock()
    tc4.function.name = "compile_latex_e2b"
    tc4.function.arguments = '{"clear_cache": false}'

    mock_client = MagicMock()
    mock_client.chat = MagicMock()
    mock_client.chat.completions = MagicMock()
    mock_client.chat.completions.create = AsyncMock(
        side_effect=[
            MagicMock(choices=[MagicMock(message=MagicMock(tool_calls=[tc1]))]),
            MagicMock(choices=[MagicMock(message=MagicMock(tool_calls=[tc2]))]),
            MagicMock(choices=[MagicMock(message=MagicMock(tool_calls=[tc3]))]),
            MagicMock(choices=[MagicMock(message=MagicMock(tool_calls=[tc4]))]),
        ]
    )

    agent = LatexCoauthorAgent(
        compiler=mock_compiler,
        graph_rag_service=mock_graph_rag,
        openai_client=mock_client,
    )

    events = []
    async for ev in agent.run_stream(
        draft_id=uuid4(),
        user_id=uuid4(),
        message="Bổ sung nghiên cứu Transformer và cập nhật cả file bib",
        main_tex="\\documentclass{article}\n\\begin{document}\n\\end{document}",
        bib_content="",
    ):
        events.append(ev)

    event_types = [e.get("type") or e.get("event") for e in events]
    assert "done" in event_types

    # Find content updates
    content_updates = [e for e in events if (e.get("type") or e.get("event")) == "content_update"]
    updated_targets = [u.get("data", {}).get("target_file") for u in content_updates]

    # Verify both main.tex and references.bib were updated before completion
    assert "main.tex" in updated_targets
    assert "references.bib" in updated_targets

    # Verify compiler was invoked
    assert mock_compiler.compile.called


def test_citation_grounding_verifier_auto_grounds_missing_citations() -> None:
    """Verify citation_grounding_verifier detects missing cite keys and adds bib entries."""
    main_tex = (
        "\\documentclass{article}\n"
        "\\begin{document}\n"
        "As established in \\cite{vaswani2017attention} and \\cite{devlin2018bert}.\n"
        "\\end{document}"
    )
    bib_content = (
        "@article{vaswani2017attention,\n"
        "  author = {Vaswani, A.},\n"
        "  title = {Attention Is All You Need},\n"
        "  year = {2017}\n"
        "}"
    )
    rag_context = {
        "evidence_chunks": [
            {
                "title": "BERT: Pre-training of Deep Bidirectional Transformers",
                "author": "Devlin, Jacob",
                "year": 2018,
                "text": "We introduce BERT...",
            }
        ]
    }

    res = citation_grounding_verifier(
        main_tex=main_tex,
        bib_content=bib_content,
        rag_context=rag_context,
    )

    assert res["grounded"] is True
    assert "devlin2018bert" in res["missing_keys"]
    assert "@article{devlin2018bert" in res["bib_content"]
    assert "Devlin" in res["bib_content"]


@pytest.mark.asyncio
async def test_draft_service_stream_chat_assist_done_event_includes_version_and_snapshot() -> None:
    """Verify stream_chat_assist includes version and previous_snapshot in the done SSE event."""
    mock_db = MagicMock()
    mock_db.add = MagicMock()
    mock_db.refresh = AsyncMock()

    # Mock transaction context manager
    class MockTx:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc_val, exc_tb):
            pass

    draft_id = uuid4()
    mock_draft = MagicMock()
    mock_draft.id = draft_id
    mock_draft.content = "Initial content"
    mock_draft.bib_content = ""
    mock_draft.version = 5
    mock_draft.previous_snapshot = None

    service = DraftService(db=mock_db)
    service.get_user_draft_role = AsyncMock(return_value=(mock_draft, DraftRole.OWNER))
    service._transaction = MagicMock(return_value=MockTx())

    # Mock agent.run
    agent_events = [
        {
            "event": "content_update",
            "type": "content_update",
            "data": {"target_file": "main.tex", "content": "Modified content"},
        },
        {
            "event": "done",
            "type": "done",
            "data": {
                "final_answer": "Complete",
                "main_tex": "Modified content",
                "bib_content": "",
            },
        },
    ]

    async def _mock_run(*args: Any, **kwargs: Any):
        for ev in agent_events:
            yield ev

    with patch("api.agents.latex_agent.LatexCoauthorAgent.run", side_effect=_mock_run):
        events = []
        async for ev in service.stream_chat_assist(
            user_id=uuid4(),
            draft_id=draft_id,
            message="Improve this draft",
        ):
            events.append(ev)

    done_event = next((e for e in events if (e.get("type") or e.get("event")) == "done"), None)
    assert done_event is not None
    done_data = done_event["data"]

    # Verify OCC version and snapshot are present in done SSE event
    assert done_data.get("version") == 6
    assert done_data.get("previous_snapshot") is not None
    assert done_data.get("main_tex") == "Modified content"


@pytest.mark.asyncio
async def test_draft_service_assist_draft_calls_real_llm_with_langfuse_trace() -> None:
    """Verify assist_draft calls openai_client with hierarchical Langfuse trace."""
    mock_db = MagicMock()
    mock_tracing = MagicMock()

    mock_client = MagicMock()
    mock_client.chat = MagicMock()
    mock_client.chat.completions = MagicMock()

    choice = MagicMock()
    choice.message.content = "Academic rewrite with \\cite{vaswani2017attention}."
    mock_client.chat.completions.create = AsyncMock(return_value=MagicMock(choices=[choice]))

    service = DraftService(
        db=mock_db,
        ai_tracing=mock_tracing,
        openai_client=mock_client,
    )

    draft_id = uuid4()
    mock_draft = MagicMock()
    mock_draft.id = draft_id
    mock_draft.content = "Original draft text"
    mock_draft.bib_content = ""
    service.get_user_draft_role = AsyncMock(return_value=(mock_draft, DraftRole.OWNER))

    orig, suggested, explanation, score, citations = await service.assist_draft(
        user_id=uuid4(),
        draft_id=draft_id,
        action="polish",
        target_selection="Original draft text",
    )

    assert mock_client.chat.completions.create.called
    assert "Academic rewrite" in suggested
    assert "vaswani2017attention" in citations
    # Verify Langfuse trace was opened
    assert mock_tracing.trace.called
    trace_kwargs = mock_tracing.trace.call_args.kwargs
    assert trace_kwargs.get("name") == "latex_coauthor"


@pytest.mark.asyncio
async def test_adapter_forwards_temperature_and_kwargs() -> None:
    """Verify OpenAIChatCompletionsAdapter forwards temperature and other kwargs into payload."""
    adapter = OpenAIChatCompletionsAdapter(
        api_key="sk-test-key", base_url="https://api.openai.com/v1"
    )

    with patch("httpx.AsyncClient.post") as mock_post:
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "choices": [{"message": {"role": "assistant", "content": "test completion"}}]
        }
        mock_post.return_value = mock_resp

        res = await adapter.chat_completions_create(
            model="gpt-4o",
            messages=[{"role": "user", "content": "Write latex"}],
            temperature=0.7,
            max_tokens=1500,
        )

        assert mock_post.called
        post_kwargs = mock_post.call_args.kwargs
        json_payload = post_kwargs.get("json", {})
        assert json_payload.get("temperature") == 0.7
        assert json_payload.get("max_tokens") == 1500
        assert json_payload.get("model") == "gpt-4o"
        assert res["choices"][0]["message"]["content"] == "test completion"


@pytest.mark.asyncio
async def test_tool_execution_compile_preserves_bib_content() -> None:
    """Verify tool_execution includes bib_content and main_tex in returned dict for compile."""
    state = {
        "tool_to_call": "compile_latex_e2b",
        "tool_input": {},
        "main_tex": "\\documentclass{article}\\begin{document}\\cite{ref1}\\end{document}",
        "bib_content": "@article{ref1, author={Test}, title={Test Paper}, year={2024}}",
        "steps": [],
        "new_events": [],
    }

    with patch("api.agents.latex_agent.compile_latex_e2b", new_callable=AsyncMock) as mock_compile:
        mock_compile.return_value = {"success": True, "diagnostics": []}
        res = await tool_execution(state)

        assert res["last_tool"] == "compile_latex_e2b"
        assert "bib_content" in res
        assert "@article{ref1" in res["bib_content"]
        assert "main_tex" in res
        assert "\\documentclass{article}" in res["main_tex"]


@pytest.mark.asyncio
async def test_latex_coauthor_author_edits_add_and_replace() -> None:
    """Verify natural Vietnamese edit requests add or replace author cleanly."""
    mock_compiler = MagicMock()
    mock_compiler.compile = AsyncMock(
        return_value={
            "success": True,
            "pdf_path": "/tmp/test.pdf",
            "synctex_path": "/tmp/test.synctex",
            "diagnostics": [],
        }
    )

    agent = LatexCoauthorAgent(compiler=mock_compiler)

    # 1. Test adding author 'Đàm Mạnh Dũng' into paper with existing author
    initial_main_tex = (
        "\\documentclass{article}\n"
        "\\title{Deep Learning for Scientific Discovery}\n"
        "\\author{\n"
        "  \\textbf{Nguyen Van A} \\\\\n"
        "}\n"
        "\\begin{document}\n"
        "\\maketitle\n"
        "Content\n"
        "\\end{document}"
    )

    events = []
    async for ev in agent.run_stream(
        draft_id=uuid4(),
        user_id=uuid4(),
        message="Thêm tên tác giả 'Đàm Mạnh Dũng' vào paper",
        main_tex=initial_main_tex,
        bib_content="",
    ):
        events.append(ev)

    content_updates = [e for e in events if (e.get("type") or e.get("event")) == "content_update"]
    assert len(content_updates) > 0
    updated_tex = content_updates[0]["data"]["content"]

    # Must contain both original author and new author
    assert "Đàm Mạnh Dũng" in updated_tex
    assert "Nguyen Van A" in updated_tex
    assert "\\author{" in updated_tex

    # Verify done event and compiler
    done_ev = next(e for e in events if (e.get("type") or e.get("event")) == "done")
    assert done_ev["data"]["success"] is True
    assert "cập nhật thành công" in done_ev["data"]["final_answer"]

    # 2. Test replacing author: 'Đổi tên tác giả thành Trần Thị B'
    events2 = []
    async for ev in agent.run_stream(
        draft_id=uuid4(),
        user_id=uuid4(),
        message="Đổi tên tác giả thành Trần Thị B",
        main_tex=initial_main_tex,
        bib_content="",
    ):
        events2.append(ev)

    content_updates2 = [e for e in events2 if (e.get("type") or e.get("event")) == "content_update"]
    assert len(content_updates2) > 0
    updated_tex2 = content_updates2[0]["data"]["content"]
    assert "Trần Thị B" in updated_tex2
    assert "Nguyen Van A" not in updated_tex2

    # 3. Test nested braces in author block preserves valid brace balance
    nested_braces_tex = (
        "\\documentclass{article}\n"
        "\\author{\\textbf{Học giả VeriScholar}^{1,2} \\\\}\n"
        "\\begin{document}\n"
        "\\maketitle\n"
        "Content\n"
        "\\end{document}"
    )
    events3 = []
    async for ev in agent.run_stream(
        draft_id=uuid4(),
        user_id=uuid4(),
        message="Thêm tác giả Đàm Mạnh Dũng",
        main_tex=nested_braces_tex,
        bib_content="",
    ):
        events3.append(ev)

    content_updates3 = [e for e in events3 if (e.get("type") or e.get("event")) == "content_update"]
    assert len(content_updates3) > 0
    updated_tex3 = content_updates3[0]["data"]["content"]
    assert "Đàm Mạnh Dũng" in updated_tex3
    assert "Học giả VeriScholar" in updated_tex3
    assert updated_tex3.count("{") == updated_tex3.count("}")


@pytest.mark.asyncio
async def test_latex_coauthor_section_and_abstract_edits() -> None:
    """Verify natural section and abstract edits mutate main.tex and emit content_update."""
    mock_compiler = MagicMock()
    mock_compiler.compile = AsyncMock(
        return_value={
            "success": True,
            "pdf_path": "/tmp/test.pdf",
            "synctex_path": "/tmp/test.synctex",
            "diagnostics": [],
        }
    )
    agent = LatexCoauthorAgent(compiler=mock_compiler)

    main_tex = (
        "\\documentclass{article}\n"
        "\\title{Scientific Paper}\n"
        "\\author{Author}\n"
        "\\begin{document}\n"
        "\\begin{abstract}\n"
        "Old abstract text.\n"
        "\\end{abstract}\n"
        "\\section{Giới thiệu}\n"
        "Intro text.\n"
        "\\end{document}"
    )

    # 1. Section edit: Thêm section Kết luận (Conclusion) vào bài báo
    events_section = []
    async for ev in agent.run_stream(
        draft_id=uuid4(),
        user_id=uuid4(),
        message="Thêm section Kết luận (Conclusion) vào bài báo",
        main_tex=main_tex,
        bib_content="",
    ):
        events_section.append(ev)

    section_updates = [
        e for e in events_section if (e.get("type") or e.get("event")) == "content_update"
    ]
    assert len(section_updates) > 0
    new_tex = section_updates[0]["data"]["content"]
    assert (
        "\\section{Kết luận" in new_tex
        or "\\section{Conclusion" in new_tex
        or "Kết luận" in new_tex
    )

    # 2. Abstract edit: Cập nhật abstract: Nghiên cứu này đề xuất giải pháp đột phá...
    events_abstract = []
    async for ev in agent.run_stream(
        draft_id=uuid4(),
        user_id=uuid4(),
        message="Cập nhật abstract: Nghiên cứu này đề xuất giải pháp đột phá về trí tuệ nhân tạo.",
        main_tex=main_tex,
        bib_content="",
    ):
        events_abstract.append(ev)

    abstract_updates = [
        e for e in events_abstract if (e.get("type") or e.get("event")) == "content_update"
    ]
    assert len(abstract_updates) > 0
    new_tex2 = abstract_updates[0]["data"]["content"]
    assert "giải pháp đột phá về trí tuệ nhân tạo" in new_tex2
    assert "Old abstract text" not in new_tex2


@pytest.mark.asyncio
async def test_latex_coauthor_modification_guard_no_false_success() -> None:
    """Modification guard: if no file was modified, final answer MUST NOT claim 'cập nhật thành công'."""
    mock_compiler = MagicMock()
    mock_compiler.compile = AsyncMock(
        return_value={
            "success": True,
            "pdf_path": "/tmp/test.pdf",
            "synctex_path": "/tmp/test.synctex",
            "diagnostics": [],
        }
    )
    agent = LatexCoauthorAgent(compiler=mock_compiler)

    main_tex = (
        "\\documentclass{article}\n"
        "\\title{Scientific Paper}\n"
        "\\author{Author}\n"
        "\\begin{document}\n"
        "Content\n"
        "\\end{document}"
    )

    # Message that only queries/inspects or does not modify files
    events = []
    async for ev in agent.run_stream(
        draft_id=uuid4(),
        user_id=uuid4(),
        message="Kiểm tra cấu trúc và biên dịch thử nghiệm",
        main_tex=main_tex,
        bib_content="",
    ):
        events.append(ev)

    content_updates = [e for e in events if (e.get("type") or e.get("event")) == "content_update"]
    assert len(content_updates) == 0

    done_ev = next(e for e in events if (e.get("type") or e.get("event")) == "done")
    final_ans = done_ev["data"]["final_answer"]

    # MUST NOT claim updated
    assert "cập nhật thành công" not in final_ans.lower()
    # Should explain what was done (e.g. biên dịch ra PDF)
    assert "biên dịch" in final_ans.lower() or "hoàn tất" in final_ans.lower()


@pytest.mark.asyncio
async def test_latex_coauthor_yields_reasoning_trace_events() -> None:
    """Verify LatexCoauthorAgent yields structured reasoning trace events across ReAct nodes."""
    mock_compiler = MagicMock()
    mock_compiler.compile = AsyncMock(
        return_value={
            "success": True,
            "pdf_path": "/tmp/test.pdf",
            "synctex_path": "/tmp/test.synctex",
            "diagnostics": [],
        }
    )
    agent = LatexCoauthorAgent(compiler=mock_compiler)

    events = []
    async for ev in agent.run_stream(
        draft_id=uuid4(),
        user_id=uuid4(),
        message="Thêm tên tác giả 'Đàm Mạnh Dũng' vào paper",
        main_tex="\\documentclass{article}\\author{Nguyen Van A}\\begin{document}Hello\\end{document}",
        bib_content="",
    ):
        events.append(ev)

    reasoning_events = [
        e for e in events if (e.get("type") or e.get("event")) in ("reasoning", "thought")
    ]
    assert len(reasoning_events) >= 3

    # Check that events have reasoning text / trace steps
    all_trace = " ".join(
        (e.get("text") or e.get("data", {}).get("text") or e.get("data", {}).get("message") or "")
        for e in reasoning_events
    )
    assert len(all_trace) > 0


@pytest.mark.asyncio
async def test_latex_coauthor_reasoning_effort_guarded_by_model() -> None:
    """Verify non-reasoning models (e.g. gpt-4o-mini) do NOT receive reasoning_effort in call_kwargs."""
    captured_kwargs: list[dict[str, Any]] = []

    mock_client = MagicMock()

    async def _mock_create(**kwargs: Any):
        captured_kwargs.append(kwargs)
        mock_choice = MagicMock()
        mock_choice.message = MagicMock(content="Phân tích hoàn tất", tool_calls=None)
        return MagicMock(choices=[mock_choice])

    mock_client.chat = MagicMock()
    mock_client.chat.completions = MagicMock()
    mock_client.chat.completions.create = AsyncMock(side_effect=_mock_create)

    # 1. Non-reasoning model (gpt-4o-mini) should strip/omit reasoning_effort
    agent_non_reasoning = LatexCoauthorAgent(openai_client=mock_client)
    async for _ in agent_non_reasoning.run_stream(
        draft_id=uuid4(),
        user_id=uuid4(),
        message="Kiểm tra phân tích phong cách bài báo",
        main_tex="\\documentclass{article}\n\\begin{document}\nTest\n\\end{document}",
        bib_content="",
        model="gpt-4o-mini",
        reasoning_effort="high",
    ):
        pass

    assert len(captured_kwargs) > 0
    assert "reasoning_effort" not in captured_kwargs[0]

    # 2. Reasoning model (o3-mini) should receive mapped reasoning_effort
    captured_kwargs.clear()
    agent_reasoning = LatexCoauthorAgent(openai_client=mock_client)
    async for _ in agent_reasoning.run_stream(
        draft_id=uuid4(),
        user_id=uuid4(),
        message="Kiểm tra phân tích phong cách bài báo",
        main_tex="\\documentclass{article}\n\\begin{document}\nTest\n\\end{document}",
        bib_content="",
        model="o3-mini",
        reasoning_effort="high",
    ):
        pass

    assert len(captured_kwargs) > 0
    assert captured_kwargs[0].get("reasoning_effort") == "high"
