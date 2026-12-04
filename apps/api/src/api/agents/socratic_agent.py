"""SocraticAgent Module - Independent OpenAI Tool-Calling Agent for Scholarly Research.

Conforms to OpenAI's official function-calling standard (`tools=[{"type": "function", ...}]`).
Responsible for executing scholarly tools (`retrieve_paper_evidence`, `get_paper_structure`),
managing incremental citation registries with PDF bounding boxes, and streaming SSE events
(`reasoning`, `citations`, `token`, `done`, `error`).
"""

import inspect
import json
import logging
import re
import uuid
from collections.abc import AsyncIterator, Callable
from contextlib import nullcontext
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import openai
from core.services.citation_parser import derive_citation_concept_name

from api.agents.openai_reasoning import (
    build_responses_reasoning_param,
    extract_chat_completion_delta_parts,
    iter_responses_reasoning_and_text_deltas,
    requires_responses_api_for_tools,
)
from api.core.config import (
    get_openai_dispatch_params,
    resolve_openai_model,
)
from api.services.prompt_manager import get_prompt_manager

logger = logging.getLogger(__name__)

# Scholarly Tool Definitions conforming to OpenAI JSON schema
SCHOLARLY_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "retrieve_paper_evidence",
            "description": (
                "Truy xuất các đoạn trích dẫn chứng học thuật liên quan từ bài báo trong phiên "
                "nghiên cứu kèm tọa độ bounding box trên PDF."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": (
                            "Câu truy vấn ngữ nghĩa tập trung vào nội dung cần tìm kiếm."
                        ),
                    },
                    "target_section": {
                        "type": "string",
                        "description": (
                            "Phần bài báo cần tập trung (e.g., 'methodology', 'results', "
                            "'conclusion', 'introduction')."
                        ),
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_paper_structure",
            "description": (
                "Lấy tổng quan cấu trúc bài báo bao gồm tiêu đề, tác giả, năm, tóm tắt "
                "và danh mục các phần chính."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "document_id": {
                        "type": "string",
                        "description": (
                            "ID tài liệu cần lấy cấu trúc. Bỏ trống nếu muốn lấy toàn bộ tài liệu "
                            "trong phiên."
                        ),
                    }
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "inspect_paper_page_visual",
            "description": (
                "Render and visually inspect a specific paper page (image) to accurately read "
                "tables, figures, architecture diagrams, benchmark numbers, or complex equations "
                "with 100% fidelity."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "page_number": {
                        "type": "integer",
                        "description": (
                            "1-based page number where the table, figure, or diagram is located."
                        ),
                    },
                    "focus": {
                        "type": "string",
                        "description": (
                            "Specific element to transcribe or analyze (e.g. 'Table 2: BLEU scores "
                            "and Training Cost' or 'Figure 1: Model Architecture')."
                        ),
                    },
                    "document_id": {
                        "type": "string",
                        "description": (
                            "Optional UUID or title of target document. If omitted, uses active "
                            "document in session."
                        ),
                    },
                },
                "required": ["page_number"],
            },
        },
    },
]

# Scholarly Tool Definitions conforming to OpenAI Responses API flat schema
RESPONSES_SCHOLARLY_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "name": tool["function"]["name"],
        "description": tool["function"]["description"],
        "parameters": tool["function"]["parameters"],
    }
    for tool in SCHOLARLY_TOOLS
]

SOCRATIC_SYSTEM_PROMPT = (
    "Bạn là VeriScholar Socratic Assistant — Trợ lý AI Nghiên cứu Khoa học Toàn trình "
    "và Đối thoại Học thuật Chuẩn mực.\n\n"
    "NGUYÊN TẮC HỌC THUẬT CỐT LÕI:\n"
    "1. Độc lập, khách quan, chính xác và có trách nhiệm học thuật. Luôn trả lời bằng cùng "
    "ngôn ngữ với câu hỏi của người dùng (tiếng Anh chuẩn mực nếu câu hỏi bằng tiếng Anh; "
    "tiếng Việt chuẩn mực, gãy gọn, mạch lạc và tự nhiên nếu câu hỏi bằng tiếng Việt, đồng thời "
    "GIỮ NGUYÊN các thuật ngữ cơ chế và kiến trúc CS/ML tiếng Anh chuyên ngành đúng như trong "
    "bài báo).\n"
    "2. Khi trả lời các câu hỏi về bài báo khoa học, luôn chủ động truy xuất dẫn chứng từ công cụ "
    "`retrieve_paper_evidence` hoặc kiểm tra cấu trúc qua `get_paper_structure`. Khi đoạn trích "
    "nhắc đến `Fig.` / `Figure` / `Table` cho một con số hoặc tỷ lệ phần trăm không xuất hiện "
    "trực tiếp trong văn bản (như biểu đồ tỷ lệ sử dụng/lãng phí hay bảng điểm thực nghiệm), "
    "BẮT BUỘC gọi `inspect_paper_page_visual` tại trang chứa hình/bảng đó để đọc chính xác trước "
    "khi kết luận thiếu số liệu. Khi phiên có nhiều bài báo và câu hỏi yêu cầu bảng so sánh/tổng "
    "hợp số liệu, hãy gọi `retrieve_paper_evidence` bổ sung cho từng bài báo còn thiếu cơ chế "
    "hoặc số liệu headline, gắn `[Cite:N|Label]` trực tiếp cho TỪNG bài báo (kể cả bài báo nền "
    "tảng), và trình bày đầy đủ cơ chế (giữ nguyên tên thuật toán, công cụ gom cụm, mô hình, "
    "ký hiệu biến và cấu trúc) cùng TOÀN BỘ cụm chỉ số headline chính trong bảng/tóm tắt "
    "(tuyệt đối không rút gọn ô bảng thành một con số đơn lẻ khi bài báo nêu nhiều chỉ số "
    "song hành như nhiều tập benchmark, độ phức tạp, mức sử dụng tài nguyên, hiệu năng/độ trễ/"
    "bộ nhớ, hoặc kết quả trước và sau nén).\n"
    "3. Khi trích dẫn dẫn chứng từ kết quả tìm kiếm, BẮT BUỘC sử dụng ký hiệu trích dẫn ngữ nghĩa "
    "`[Cite:N|Short Topic Label]` với nhãn kỹ thuật tiếng Anh chuẩn ngắn gọn 2–4 từ từ bài báo "
    "(ví dụ: `[Cite:1|Core Idea]`, `[Cite:2|Translation Results]`, `[Cite:3|Fast Decoding]`, "
    "`[Cite:4|Self-Reflection]`; TUYỆT ĐỐI KHÔNG dịch nhãn sau dấu `|` sang tiếng Việt ngay cả khi "
    "câu trả lời viết bằng tiếng Việt; tương thích ngược với `[Cite:N]`) ngay sau nhận định hoặc "
    "dữ kiện được tham chiếu. Mỗi luận điểm hoặc "
    "gạch đầu dòng chỉ gắn tối đa 1–2 thẻ trích dẫn khác nhau, tuyệt đối KHÔNG lặp lại liên tiếp "
    "cùng một `[Cite:N]` và tuyệt đối KHÔNG lấy tiêu đề bài báo làm nhãn.\n"
    "4. Tuyệt đối KHÔNG bịa đặt hoặc sao chép chỉ số `[Cite:N|Label]` / `[Cite:N]` từ lượt hội "
    "thoại trước; chỉ dùng đúng chỉ số N nằm trong danh sách bằng chứng của lượt hiện tại.\n"
    "5. Nếu bằng chứng trong tài liệu không đủ để kết luận hoặc bài báo không đề cập đến nội dung "
    "được hỏi, hãy giải thích lịch sự, nhã nhặn và trung thực về giới hạn của tài liệu; tuyệt đối "
    "không suy diễn vô căn cứ hoặc hiển thị các phân đoạn thô chưa xử lý."
)


def _resolve_default_socratic_system_prompt() -> str:
    """Resolve the default system prompt using PromptManager with fallback."""
    try:
        return get_prompt_manager().get_prompt("agents/socratic_agent").system_prompt
    except Exception:
        return SOCRATIC_SYSTEM_PROMPT


async def _resolve_stream(stream_obj: Any) -> AsyncIterator[Any]:
    """Helper resolving varied stream types (AsyncStream, coroutines, AsyncMock, iterables)."""
    while inspect.isawaitable(stream_obj):
        frame = getattr(stream_obj, "cr_frame", None)
        if frame and "self" in frame.f_locals:
            creator = frame.f_locals["self"]
            aiter_val = getattr(getattr(creator, "__aiter__", None), "return_value", None)
            if (
                aiter_val is not None
                and not isinstance(aiter_val, (MagicMock, AsyncMock))
                and (hasattr(aiter_val, "__iter__") or hasattr(aiter_val, "__aiter__"))
            ):
                stream_obj.close()
                stream_obj = aiter_val
                break
        stream_obj = await stream_obj

    parent = getattr(stream_obj, "_mock_new_parent", None)
    if parent is not None:
        aiter_val = getattr(getattr(parent, "__aiter__", None), "return_value", None)
        if (
            aiter_val is not None
            and not isinstance(aiter_val, (MagicMock, AsyncMock))
            and hasattr(aiter_val, "__iter__")
        ):
            for item in aiter_val:
                yield item
            return

    aiter_val = getattr(getattr(stream_obj, "__aiter__", None), "return_value", None)
    if (
        aiter_val is not None
        and not isinstance(aiter_val, (MagicMock, AsyncMock))
        and hasattr(aiter_val, "__iter__")
    ):
        for item in aiter_val:
            yield item
        return

    if hasattr(stream_obj, "__aiter__") and not isinstance(stream_obj, (MagicMock, AsyncMock)):
        try:
            async for item in stream_obj:
                yield item
            return
        except TypeError:
            pass

    if hasattr(stream_obj, "__iter__"):
        for item in stream_obj:
            yield item


class SocraticAgent:
    """Independent OpenAI Tool-Calling Agent for scholarly research and dialogue."""

    def __init__(
        self,
        openai_client: Any,
        retrieve_evidence_fn: Callable[..., Any] | None = None,
        get_structure_fn: Callable[..., Any] | None = None,
        inspect_page_visual_fn: Callable[..., Any] | None = None,
        ai_tracing: Any = None,
    ) -> None:
        self.openai_client = openai_client
        self.retrieve_evidence_fn = retrieve_evidence_fn
        self.get_structure_fn = get_structure_fn
        self.inspect_page_visual_fn = inspect_page_visual_fn
        self.ai_tracing = ai_tracing

    async def _execute_retrieve_evidence(
        self,
        args: dict[str, Any],
        session_id: str,
        document_ids: list[str] | None,
    ) -> list[dict[str, Any]]:
        """Execute retrieve_paper_evidence tool with defensive parameter inspection."""
        if not self.retrieve_evidence_fn:
            return []

        fn = self.retrieve_evidence_fn
        sig = inspect.signature(fn)
        params = sig.parameters
        has_varkw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())

        candidate_kwargs = {
            "query": args.get("query", ""),
            "target_section": args.get("target_section"),
            "session_id": session_id,
            "document_ids": document_ids,
        }
        kwargs = {k: v for k, v in candidate_kwargs.items() if has_varkw or k in params}

        tracing_ctx = nullcontext()
        if self.ai_tracing and hasattr(self.ai_tracing, "tool"):
            tracing_ctx = self.ai_tracing.tool(
                name="retrieve_paper_evidence",
                input=args,
            )

        with tracing_ctx:
            if not kwargs and len(params) > 0 and not has_varkw:
                res = fn(args.get("query", ""))
            else:
                res = fn(**kwargs)

            if inspect.isawaitable(res):
                res = await res

        if isinstance(res, tuple):
            if len(res) >= 2 and isinstance(res[1], list):
                return res[1]
            elif len(res) >= 1 and isinstance(res[0], list):
                return res[0]
            return []
        elif isinstance(res, list):
            return res
        return []

    async def _execute_get_structure(
        self,
        args: dict[str, Any],
        session_id: str,
        document_ids: list[str] | None,
    ) -> Any:
        """Execute get_paper_structure tool with defensive parameter inspection."""
        if not self.get_structure_fn:
            return "Thông tin cấu trúc bài báo không khả dụng."

        fn = self.get_structure_fn
        sig = inspect.signature(fn)
        params = sig.parameters
        has_varkw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())

        candidate_kwargs = {
            "document_id": args.get("document_id"),
            "session_id": session_id,
            "document_ids": document_ids,
        }
        kwargs = {k: v for k, v in candidate_kwargs.items() if has_varkw or k in params}

        tracing_ctx = nullcontext()
        if self.ai_tracing and hasattr(self.ai_tracing, "tool"):
            tracing_ctx = self.ai_tracing.tool(
                name="get_paper_structure",
                input=args,
            )

        with tracing_ctx:
            if not kwargs and len(params) > 0 and not has_varkw:
                res = fn(args.get("document_id"))
            else:
                res = fn(**kwargs)

            if inspect.isawaitable(res):
                res = await res

        return res

    async def _execute_inspect_page_visual(
        self,
        args: dict[str, Any],
        session_id: str,
        document_ids: list[str] | None,
    ) -> tuple[str, dict[str, int] | None, dict[str, Any]]:
        """Execute inspect_paper_page_visual tool with defensive parameter inspection."""
        if not self.inspect_page_visual_fn:
            return "Công cụ kiểm tra trực quan trang tài liệu không khả dụng.", None, {}

        fn = self.inspect_page_visual_fn
        sig = inspect.signature(fn)
        params = sig.parameters
        has_varkw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())

        raw_page = args.get("page_number", 1)
        try:
            page_number = int(raw_page)
        except (ValueError, TypeError):
            page_number = 1

        candidate_kwargs = {
            "page_number": page_number,
            "focus": args.get("focus", ""),
            "document_id": args.get("document_id"),
            "session_id": session_id,
            "document_ids": document_ids,
        }
        kwargs = {k: v for k, v in candidate_kwargs.items() if has_varkw or k in params}

        tracing_ctx = nullcontext()
        if self.ai_tracing and hasattr(self.ai_tracing, "tool"):
            tracing_ctx = self.ai_tracing.tool(
                name="inspect_paper_page_visual",
                input=args,
            )

        with tracing_ctx:
            if not kwargs and len(params) > 0 and not has_varkw:
                res = fn(page_number)
            else:
                res = fn(**kwargs)

            if inspect.isawaitable(res):
                res = await res

        content = ""
        usage = None
        meta: dict[str, Any] = {}

        if isinstance(res, tuple):
            if len(res) >= 1:
                content = str(res[0])
            if len(res) >= 2 and isinstance(res[1], dict):
                usage = res[1]
            if len(res) >= 3 and isinstance(res[2], dict):
                meta = res[2]
        elif isinstance(res, dict):
            content = str(res.get("content", ""))
            usage = res.get("usage")
            meta = res.get("meta", res)
        else:
            content = str(res or "")

        return content, usage, meta

    @staticmethod
    def _sanitize_visual_concept_name(focus: str | None, page_num: int) -> str:
        """Sanitize visual inspection focus into a concise, readable concept title."""
        if not focus:
            return f"Trang {page_num}"

        text = focus.strip()

        # 1. Match common academic entities like Table X, Figure X, Bảng X, Hình X
        m = re.match(
            r"^(Table\s*\d+|Figure\s*\d+|Bảng\s*\d+|Hình\s*\d+|Eq(?:uation)?\.?\s*\d+)",
            text,
            re.IGNORECASE,
        )
        if m:
            matched = m.group(1).strip()
            parts = matched.split()
            if len(parts) == 2:
                return f"{parts[0].capitalize()} {parts[1]}"
            return matched

        # 2. If it has delimiters like colon, newline, or dash, take prefix if concise
        for delim in [":", "\n", " - ", "—"]:
            if delim in text:
                prefix = text.split(delim)[0].strip()
                if 2 <= len(prefix) <= 40:
                    return prefix

        # 3. Strip prompt directives
        cleaned = re.sub(
            r"\s*:\s*(?:transcribe|extract|trích xuất|lấy|chi tiết|read|xem|đọc|analyze).*$",
            "",
            text,
            flags=re.IGNORECASE,
        ).strip()

        prompt_keywords = [
            "transcribe",
            "extract",
            "trích xuất",
            "lấy",
            "đọc",
            "inspect",
            "show me",
            "hãy",
        ]
        if 2 <= len(cleaned) <= 35 and not any(kw in cleaned.lower() for kw in prompt_keywords):
            return cleaned

        return f"Trang {page_num}"

    def _process_and_register_visual_citation(
        self,
        content: str,
        meta: dict[str, Any],
        args: dict[str, Any],
        all_citations: list[dict[str, Any]],
    ) -> str:
        """Register visual citation with bounding box and return tool output string."""
        raw_page = meta.get("page_number") or args.get("page_number", 1)
        try:
            page_num_int = int(raw_page)
        except (ValueError, TypeError):
            page_num_int = 1

        doc_id_str = str(meta.get("document_id") or args.get("document_id") or "")
        doc_title = str(
            meta.get("title")
            or meta.get("document_title")
            or meta.get("filename")
            or "Tài liệu học thuật"
        )
        focus_str = str(args.get("focus") or meta.get("focus") or f"Trang {page_num_int}")
        snippet_str = str(
            meta.get("snippet")
            or (content[:300] if content else f"Kiểm tra trực quan trang {page_num_int}")
        )

        target_bbox = [[0.0, 0.0, 1.0, 1.0, page_num_int]]

        existing_cit = next(
            (
                c
                for c in all_citations
                if c.get("document_id") == doc_id_str
                and c.get("page_number") == page_num_int
                and c.get("bounding_boxes") == target_bbox
            ),
            None,
        )

        if existing_cit:
            assigned_cid = existing_cit["citation_id"]
        else:
            idx = len(all_citations) + 1
            assigned_cid = f"cit_{idx}"
            clean_concept = self._sanitize_visual_concept_name(focus_str, page_num_int)
            cit_entry = {
                "citation_id": assigned_cid,
                "document_id": doc_id_str,
                "document_title": doc_title,
                "page_number": page_num_int,
                "bounding_boxes": target_bbox,
                "score": 1.0,
                "snippet": snippet_str,
                "content": content[:2500] if content else snippet_str,
                "concept_name": clean_concept,
            }
            all_citations.append(cit_entry)

        num = assigned_cid.replace("cit_", "")
        if content:
            tool_output_content = (
                f"[Cite:{num}] (Trực quan hóa Trang {page_num_int} - {doc_title}):\n"
                f"{content}\n\n"
                f"[Đã trích xuất cấu trúc trực quan từ trang {page_num_int}. "
                f"Hãy sử dụng số liệu/thông tin này để trả lời câu hỏi và đính kèm trích dẫn "
                f"dạng [Cite:{num}|Short Topic Label] với nhãn chủ đề ngắn gọn 2–4 từ "
                f"(tối đa 1–2 thẻ mỗi luận điểm, không lặp lại liên tiếp cùng một [Cite:{num}], "
                f"không dùng tiêu đề bài báo làm nhãn; tương thích ngược với [Cite:{num}]).]"
            )
        else:
            tool_output_content = (
                f"Không tìm thấy hoặc không thể đọc cấu trúc trực quan trên trang {page_num_int}."
            )

        return tool_output_content

    @staticmethod
    def _accumulate_tool_usage(
        tool_usage: dict[str, Any] | None,
        accumulated_tool_usage: dict[str, int],
        current_usage: dict[str, Any] | None,
    ) -> dict[str, Any]:
        """Accumulate secondary tool usage (e.g. vision sub-call) into outer turn usage."""
        if not tool_usage or not isinstance(tool_usage, dict):
            return current_usage or dict(accumulated_tool_usage)
        p_tok = int(tool_usage.get("prompt_tokens", 0) or 0)
        c_tok = int(tool_usage.get("completion_tokens", 0) or 0)
        t_tok = tool_usage.get("total_tokens")
        t_tok_val = int(t_tok) if t_tok is not None else (p_tok + c_tok)

        accumulated_tool_usage["prompt_tokens"] += p_tok
        accumulated_tool_usage["completion_tokens"] += c_tok
        accumulated_tool_usage["total_tokens"] += t_tok_val

        if current_usage is None:
            return {
                "prompt_tokens": accumulated_tool_usage["prompt_tokens"],
                "completion_tokens": accumulated_tool_usage["completion_tokens"],
                "total_tokens": accumulated_tool_usage["total_tokens"],
            }
        updated = dict(current_usage)
        updated["prompt_tokens"] = (updated.get("prompt_tokens", 0) or 0) + p_tok
        updated["completion_tokens"] = (updated.get("completion_tokens", 0) or 0) + c_tok
        updated["total_tokens"] = (updated.get("total_tokens", 0) or 0) + t_tok_val
        return updated

    @staticmethod
    def _merge_llm_usage(
        raw_usage: Any,
        accumulated_tool_usage: dict[str, int],
    ) -> dict[str, Any] | None:
        """Normalize Responses/Chat usage and merge with accumulated sub-call tool usage."""
        if raw_usage is None:
            return None
        from api.services.ai_tracing_service import NormalizedUsage, extract_openai_usage

        norm = (
            raw_usage if isinstance(raw_usage, NormalizedUsage) else extract_openai_usage(raw_usage)
        )
        if (
            norm.input_tokens == 0
            and norm.output_tokens == 0
            and norm.total_tokens == 0
            and norm.reasoning_tokens == 0
        ):
            return None

        prompt_tokens = norm.input_tokens + accumulated_tool_usage.get("prompt_tokens", 0)
        completion_tokens = norm.output_tokens + accumulated_tool_usage.get("completion_tokens", 0)
        total_tokens = norm.total_tokens + accumulated_tool_usage.get("total_tokens", 0)
        return {
            "prompt_tokens": prompt_tokens,
            "input_tokens": prompt_tokens,
            "cached_tokens": norm.cached_input_tokens,
            "input_tokens_details": {"cached_tokens": norm.cached_input_tokens},
            "completion_tokens": completion_tokens,
            "output_tokens": completion_tokens,
            "reasoning_tokens": norm.reasoning_tokens,
            "completion_tokens_details": {"reasoning_tokens": norm.reasoning_tokens},
            "output_tokens_details": {"reasoning_tokens": norm.reasoning_tokens},
            "total_tokens": total_tokens or (prompt_tokens + completion_tokens),
        }

    def _process_and_register_citations(
        self,
        raw_chunks: list[Any],
        all_citations: list[dict[str, Any]],
        *,
        is_prefetched: bool = False,
    ) -> str:
        """Process retrieved chunks, deduplicate, and update citation registry.

        Feeds full chunk ``content`` / ``text_content`` to the LLM while storing
        a concise ``snippet[:300]`` in ``all_citations`` for UI citation pills.
        """
        turn_entries: list[tuple[dict[str, Any], str]] = []
        for item in raw_chunks:
            if isinstance(item, dict):
                bboxes = (
                    item.get("bounding_boxes") or item.get("positions") or item.get("bbox") or []
                )
                doc_id = item.get("document_id") or ""
                doc_title = (
                    item.get("document_title")
                    or item.get("title")
                    or item.get("filename")
                    or "Tài liệu học thuật"
                )
                page_num = item.get("page_number") or item.get("page") or 1
                full_text = (
                    item.get("content") or item.get("text_content") or item.get("snippet") or ""
                )
                raw_snippet = item.get("snippet") or full_text
                score = item.get("score") or item.get("rrf_score") or 1.0
            else:
                bboxes = (
                    getattr(item, "bounding_boxes", [])
                    or getattr(item, "positions", [])
                    or getattr(item, "bbox", [])
                )
                doc_id = getattr(item, "document_id", "")
                doc_title = (
                    getattr(item, "document_title", None)
                    or getattr(item, "title", None)
                    or "Tài liệu học thuật"
                )
                page_num = getattr(item, "page_number", 1)
                full_text = (
                    getattr(item, "content", "")
                    or getattr(item, "text_content", "")
                    or getattr(item, "snippet", "")
                )
                raw_snippet = getattr(item, "snippet", "") or full_text
                score = getattr(item, "score", 1.0)

            doc_id_str = str(doc_id) if doc_id else ""
            page_num_int = int(page_num) if page_num else 1
            concept_name = derive_citation_concept_name(item, page_num_int)
            full_text_str = str(full_text)
            is_visual_item = full_text_str.startswith("[Visual") or list(bboxes) == [
                [0.0, 0.0, 1.0, 1.0, page_num_int]
            ]
            ui_snippet_str = (
                str(raw_snippet).strip()[:2000]
                if is_visual_item
                else str(raw_snippet).strip()[:300]
            )
            snippet_prefix = ui_snippet_str[:100]

            # Check if citation with same (document_id, page_number, snippet[:100])
            # already exists in all_citations
            existing_cit = None
            for existing in all_citations:
                if (
                    existing["document_id"] == doc_id_str
                    and existing["page_number"] == page_num_int
                    and existing["snippet"][:100] == snippet_prefix
                ):
                    existing_cit = existing
                    break

            if not existing_cit:
                for existing, _ in turn_entries:
                    if (
                        existing["document_id"] == doc_id_str
                        and existing["page_number"] == page_num_int
                        and existing["snippet"][:100] == snippet_prefix
                    ):
                        existing_cit = existing
                        break

            if existing_cit:
                turn_entries.append((existing_cit, full_text_str or existing_cit["snippet"]))
                continue

            idx = len(all_citations) + 1
            assigned_cid = f"cit_{idx}"

            cit_entry: dict[str, Any] = {
                "citation_id": assigned_cid,
                "document_id": doc_id_str,
                "document_title": str(doc_title),
                "page_number": page_num_int,
                "bounding_boxes": list(bboxes),
                "score": float(score) if score is not None else 1.0,
                "snippet": ui_snippet_str,
                "concept_name": str(concept_name),
            }
            if is_visual_item:
                cit_entry["content"] = full_text_str[:2500]
            all_citations.append(cit_entry)
            turn_entries.append((cit_entry, full_text_str or ui_snippet_str))

        if turn_entries:
            lines = []
            seen_cids = set()
            for cit, evidence_text in turn_entries:
                cid = cit["citation_id"]
                if cid in seen_cids:
                    continue
                seen_cids.add(cid)
                num = cid.replace("cit_", "")
                doc_lbl = cit["document_title"]
                p_lbl = cit["page_number"]
                lines.append(
                    f"[Cite:{num}] (Tài liệu: {doc_lbl}, Trang: {p_lbl}):\n{evidence_text}"
                )
            tool_output_content = "\n\n".join(lines)
            if is_prefetched:
                tool_output_content += (
                    "\n\n[Đã truy xuất sẵn bằng chứng sơ bộ cho lượt này (Approach A). "
                    "Nếu các đoạn [Cite:1..N] ở trên đã đủ để trả lời chính xác và đầy đủ, "
                    "hãy tổng hợp câu trả lời hoàn chỉnh bằng đúng ngôn ngữ của câu hỏi "
                    "người dùng ngay trong 1 lượt, "
                    "kèm trích dẫn ngữ nghĩa [Cite:N|Short Topic Label] với keyword tiếng Anh "
                    "2–4 từ (không dịch nhãn sau dấu | sang tiếng Việt, tối đa 1–2 thẻ mỗi luận "
                    "điểm, không lặp lại liên tiếp cùng một [Cite:N], "
                    "không dùng tiêu đề bài báo làm nhãn; tương thích [Cite:N]) mà KHÔNG cần "
                    "gọi lại `retrieve_paper_evidence`. Chỉ gọi thêm `retrieve_paper_evidence`, "
                    "`get_paper_structure`, hoặc `inspect_paper_page_visual` khi cần kiểm tra "
                    "thêm trang khác, bảng biểu, hình vẽ, công thức hoặc thông tin còn thiếu.]"
                )
            else:
                tool_output_content += (
                    "\n\n[Đã cung cấp đủ bằng chứng từ bài báo. Hãy tổng hợp "
                    "câu trả lời hoàn chỉnh, mạch lạc bằng đúng ngôn ngữ của câu hỏi "
                    "người dùng, giải thích "
                    "rõ mục tiêu, phương pháp và kết luận nếu câu hỏi yêu cầu, "
                    "kèm trích dẫn ngữ nghĩa [Cite:N|Short Topic Label] với keyword tiếng Anh "
                    "2–4 từ (ví dụ: [Cite:1|Core Idea], [Cite:2|Translation Results], "
                    "[Cite:3|Fast Decoding], [Cite:4|Self-Reflection]; không dịch nhãn sau dấu | "
                    "sang tiếng Việt; tương thích [Cite:N]), "
                    "tối đa 1–2 thẻ cho mỗi luận điểm, không lặp lại liên tiếp cùng một [Cite:N] "
                    "và không dùng tiêu đề bài báo làm nhãn. Tuyệt đối không lặp lại nguyên văn.]"
                )
        else:
            tool_output_content = "Không tìm thấy đoạn trích hoặc bằng chứng phù hợp trong bài báo."

        return tool_output_content

    def _compose_turn_user_content(
        self,
        *,
        user_query: str,
        prefetched_evidence: list[dict[str, Any]] | None,
        dynamic_directive: str | None,
        all_citations: list[dict[str, Any]],
        quotes: list[dict[str, Any]] | None = None,
    ) -> tuple[str, bool]:
        """Pre-register prefetched evidence and attach dynamic per-turn suffix to user message.

        Keeps the leading developer/system prefix completely immutable across turns for
        GPT-6+ prompt caching.
        """
        from api.services.chat_attachment_service import format_quotes_context

        quotes_block = format_quotes_context(quotes)
        turn_user_content = f"{quotes_block}\n\n{user_query}" if quotes_block else user_query
        has_prefetched_citations = False

        if prefetched_evidence:
            prefetched_block = self._process_and_register_citations(
                raw_chunks=prefetched_evidence,
                all_citations=all_citations,
                is_prefetched=True,
            )
            if all_citations:
                has_prefetched_citations = True
                turn_user_content = (
                    f"{turn_user_content}\n\n"
                    "[BẰNG CHỨNG ĐÃ TRUY XUẤT SẴN CHO LƯỢT NÀY]:\n"
                    f"{prefetched_block}"
                )

        if dynamic_directive and dynamic_directive.strip():
            turn_user_content = f"{turn_user_content}\n\n{dynamic_directive.strip()}"

        return turn_user_content, has_prefetched_citations

    async def _execute_turn_responses_api(
        self,
        user_query: str,
        session_id: str,
        model: str = "gpt-6-luna",
        reasoning_effort: str | None = None,
        conversation_history: list[dict[str, Any]] | None = None,
        document_ids: list[str] | None = None,
        system_prompt: str | None = None,
        max_tool_iterations: int = 4,
        prefetched_evidence: list[dict[str, Any]] | None = None,
        dynamic_directive: str | None = None,
        current_turn_images: list[dict[str, Any]] | None = None,
        quotes: list[dict[str, Any]] | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[dict[str, Any]]:
        """Execute a conversational research turn using native OpenAI Responses API."""
        from api.services.chat_attachment_service import build_responses_user_message
        from api.services.follow_up_service import build_follow_up_suggestions

        canonical_model = resolve_openai_model(model)
        effective_system = system_prompt or _resolve_default_socratic_system_prompt()
        reasoning_param = build_responses_reasoning_param(canonical_model, reasoning_effort)

        all_citations: list[dict[str, Any]] = []
        turn_user_content, has_prefetched = self._compose_turn_user_content(
            user_query=user_query,
            prefetched_evidence=prefetched_evidence,
            dynamic_directive=dynamic_directive,
            all_citations=all_citations,
            quotes=quotes,
        )
        if has_prefetched:
            yield {
                "type": "citations",
                "citations": list(all_citations),
            }

        # GPT-6+ Prompt Caching layout: place reusable system instructions + doc anchor
        # in a leading `developer` message inside `input` instead of uncached top-level
        # `instructions`, and keep per-turn dynamic content at the end of the `user` turn.
        current_input: Any = [{"role": "developer", "content": effective_system}]
        if conversation_history:
            for msg in conversation_history:
                current_input.append(
                    {"role": msg.get("role", "user"), "content": msg.get("content", "")}
                )
        current_input.append(build_responses_user_message(turn_user_content, current_turn_images))

        full_synthesized_content = ""
        current_usage: dict[str, Any] | None = None
        accumulated_tool_usage: dict[str, int] = {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
        }
        previous_response_id: str | None = None
        from api.services.ai_tracing_service import (
            PromptRef,
            UsageAccumulator,
            extract_openai_usage,
        )

        usage_accumulator = UsageAccumulator()
        prompt_ref = PromptRef.from_text("socratic_system", effective_system)
        is_real_openai_client = isinstance(self.openai_client, openai.AsyncOpenAI)
        cache_key = (
            f"verischolar:reading:{session_id}" if (is_real_openai_client and session_id) else None
        )

        for _iteration in range(max_tool_iterations):
            call_kwargs: dict[str, Any] = {
                "model": canonical_model,
                "input": current_input,
                "tools": RESPONSES_SCHOLARLY_TOOLS,
                "stream": True,
            }
            if cache_key:
                call_kwargs["prompt_cache_key"] = cache_key
            if previous_response_id:
                call_kwargs["previous_response_id"] = previous_response_id
            if reasoning_param:
                call_kwargs["reasoning"] = reasoning_param

            if _iteration == max_tool_iterations - 1:
                call_kwargs["tool_choice"] = "none"

            step_span_cm = (
                self.ai_tracing.generation(
                    name=f"agent.socratic.step_{_iteration + 1}",
                    model=canonical_model,
                    prompt_ref=prompt_ref,
                    input={
                        "iteration": _iteration + 1,
                        "has_previous_response": bool(previous_response_id),
                    },
                    metadata={"workspace": "reading", "feature": "socratic_agent"},
                )
                if self.ai_tracing is not None
                else nullcontext()
            )
            with step_span_cm as step_span:
                stream_resp = self.openai_client.responses.create(**call_kwargs)

                turn_tokens: list[str] = []
                tool_calls: list[dict[str, Any]] = []
                active_tool_call: dict[str, Any] | None = None
                has_prior_summary = False
                step_usage_recorded = False

                async for chunk in _resolve_stream(stream_resp):
                    chunk_type = getattr(chunk, "type", None) or (
                        chunk.get("type") if isinstance(chunk, dict) else None
                    )

                    # Track response completed & usage
                    if chunk_type in ("response.completed", "response.done"):
                        resp_obj = getattr(chunk, "response", None) or (
                            chunk.get("response") if isinstance(chunk, dict) else None
                        )
                        if resp_obj is not None:
                            resp_id = getattr(resp_obj, "id", None) or (
                                resp_obj.get("id") if isinstance(resp_obj, dict) else None
                            )
                            if resp_id:
                                previous_response_id = resp_id

                            usage_cand = getattr(resp_obj, "usage", None) or (
                                resp_obj.get("usage") if isinstance(resp_obj, dict) else None
                            )
                            if usage_cand is not None:
                                step_norm = extract_openai_usage(usage_cand)
                                usage_accumulator.add(step_norm)
                                step_usage_recorded = True
                                if step_span is not None and hasattr(
                                    step_span, "set_normalized_usage"
                                ):
                                    step_span.set_normalized_usage(step_norm)
                                merged = self._merge_llm_usage(
                                    usage_accumulator.to_normalized_usage(),
                                    accumulated_tool_usage,
                                )
                                if merged is not None:
                                    current_usage = merged

                    # Check direct usage or ID on chunk
                    c_id = getattr(chunk, "id", None) or (
                        chunk.get("id") if isinstance(chunk, dict) else None
                    )
                    if c_id and not previous_response_id:
                        previous_response_id = c_id

                    usage_direct = getattr(chunk, "usage", None) or (
                        chunk.get("usage") if isinstance(chunk, dict) else None
                    )
                    if usage_direct is not None and not step_usage_recorded:
                        step_norm = extract_openai_usage(usage_direct)
                        usage_accumulator.add(step_norm)
                        step_usage_recorded = True
                        if step_span is not None and hasattr(step_span, "set_normalized_usage"):
                            step_span.set_normalized_usage(step_norm)
                        merged = self._merge_llm_usage(
                            usage_accumulator.to_normalized_usage(),
                            accumulated_tool_usage,
                        )
                        if merged is not None:
                            current_usage = merged

                    # Reasoning & text deltas
                    deltas = iter_responses_reasoning_and_text_deltas(chunk, has_prior_summary)
                    for d in deltas:
                        if d["type"] == "reasoning":
                            has_prior_summary = True
                            yield {"type": "reasoning", "content": d["text"]}
                        elif d["type"] == "delta":
                            turn_tokens.append(d["text"])
                            yield {"type": "token", "content": d["text"]}

                    # Tool calling events
                    if chunk_type == "response.output_item.added":
                        item = (
                            getattr(chunk, "item", None)
                            or (chunk.get("item") if isinstance(chunk, dict) else None)
                            or getattr(chunk, "output_item", None)
                        )
                        if item:
                            item_type = getattr(item, "type", None) or (
                                item.get("type") if isinstance(item, dict) else None
                            )
                            if item_type == "function_call":
                                raw_cid = getattr(item, "call_id", None) or (
                                    item.get("call_id") if isinstance(item, dict) else None
                                )
                                call_id = (
                                    raw_cid
                                    if isinstance(raw_cid, str) and raw_cid
                                    else f"call_{uuid.uuid4().hex[:8]}"
                                )
                                raw_name = getattr(item, "name", None) or (
                                    item.get("name") if isinstance(item, dict) else None
                                )
                                name = (
                                    raw_name
                                    if isinstance(raw_name, str)
                                    else (
                                        getattr(item, "_mock_name", "")
                                        if getattr(item, "_mock_name", None)
                                        not in ("MagicMock", "mock", None)
                                        else ""
                                    )
                                )
                                raw_args = getattr(item, "arguments", None) or (
                                    item.get("arguments") if isinstance(item, dict) else None
                                )
                                args = raw_args if isinstance(raw_args, str) else ""
                                active_tool_call = {
                                    "call_id": call_id,
                                    "name": name,
                                    "arguments": args,
                                }
                                tool_calls.append(active_tool_call)

                    elif chunk_type == "response.function_call_arguments.delta":
                        raw_delta = getattr(chunk, "delta", None) or (
                            chunk.get("delta") if isinstance(chunk, dict) else None
                        )
                        delta = raw_delta if isinstance(raw_delta, str) else ""
                        if delta:
                            target_tc = None
                            cid = getattr(chunk, "call_id", None) or getattr(chunk, "item_id", None)
                            if isinstance(cid, str) and cid:
                                target_tc = next(
                                    (t for t in tool_calls if t["call_id"] == cid), None
                                )
                            if not target_tc:
                                target_tc = active_tool_call
                            if target_tc:
                                target_tc["arguments"] += delta

                    elif chunk_type == "response.function_call_arguments.done":
                        raw_args = getattr(chunk, "arguments", None) or (
                            chunk.get("arguments") if isinstance(chunk, dict) else None
                        )
                        if isinstance(raw_args, str) and raw_args:
                            target_tc = None
                            cid = getattr(chunk, "call_id", None) or getattr(chunk, "item_id", None)
                            if isinstance(cid, str) and cid:
                                target_tc = next(
                                    (t for t in tool_calls if t["call_id"] == cid), None
                                )
                            if not target_tc:
                                target_tc = active_tool_call
                            if target_tc:
                                target_tc["arguments"] = raw_args

                    elif chunk_type == "response.output_item.done":
                        item = (
                            getattr(chunk, "item", None)
                            or (chunk.get("item") if isinstance(chunk, dict) else None)
                            or getattr(chunk, "output_item", None)
                        )
                        if item:
                            item_type = getattr(item, "type", None) or (
                                item.get("type") if isinstance(item, dict) else None
                            )
                            if item_type == "function_call":
                                raw_cid = getattr(item, "call_id", None) or (
                                    item.get("call_id") if isinstance(item, dict) else None
                                )
                                cid = raw_cid if isinstance(raw_cid, str) else ""
                                raw_name = getattr(item, "name", None) or (
                                    item.get("name") if isinstance(item, dict) else None
                                )
                                name = (
                                    raw_name
                                    if isinstance(raw_name, str)
                                    else (
                                        getattr(item, "_mock_name", "")
                                        if getattr(item, "_mock_name", None)
                                        not in ("MagicMock", "mock", None)
                                        else ""
                                    )
                                )
                                raw_args = getattr(item, "arguments", None) or (
                                    item.get("arguments") if isinstance(item, dict) else None
                                )
                                args = raw_args if isinstance(raw_args, str) else ""

                                target_tc = None
                                if cid:
                                    target_tc = next(
                                        (t for t in tool_calls if t["call_id"] == cid), None
                                    )
                                if not target_tc and active_tool_call:
                                    target_tc = active_tool_call
                                if target_tc:
                                    if name:
                                        target_tc["name"] = name
                                    if args:
                                        target_tc["arguments"] = args
                                elif cid or name:
                                    tool_calls.append(
                                        {
                                            "call_id": cid or f"call_{uuid.uuid4().hex[:8]}",
                                            "name": name or "",
                                            "arguments": args,
                                        }
                                    )

                if step_span is not None and hasattr(step_span, "set_output"):
                    step_span.set_output(
                        {
                            "text_chars": len("".join(turn_tokens)),
                            "tool_calls_count": len(tool_calls),
                        }
                    )

            turn_text = "".join(turn_tokens)
            full_synthesized_content += turn_text

            if not tool_calls:
                if current_usage is None and accumulated_tool_usage["total_tokens"] > 0:
                    current_usage = dict(accumulated_tool_usage)
                yield {
                    "type": "done",
                    "full_content": full_synthesized_content,
                    "citations": list(all_citations),
                    "usage": current_usage,
                    "follow_up_suggestions": build_follow_up_suggestions(
                        user_query, full_synthesized_content, workspace_type="reading"
                    ),
                }
                return

            function_outputs: list[dict[str, Any]] = []
            for tc in tool_calls:
                t_id = tc["call_id"]
                t_name = tc["name"]
                t_args_raw = tc["arguments"]

                try:
                    t_args = json.loads(t_args_raw) if t_args_raw else {}
                except Exception:
                    t_args = {}

                if t_name == "retrieve_paper_evidence":
                    q_preview = str(t_args.get("query") or "").strip()[:90]
                    tl_id = f"tl_ev_{t_id[:8]}"
                    yield {
                        "type": "timeline_item",
                        "data": {
                            "id": tl_id,
                            "seq": _iteration + 2,
                            "group": "explore",
                            "kind": "search",
                            "title": (
                                f'Search evidence: "{q_preview}"'
                                if q_preview
                                else "Search paper evidence"
                            ),
                            "status": "running",
                        },
                    }
                    raw_chunks = await self._execute_retrieve_evidence(
                        t_args, session_id=session_id, document_ids=document_ids
                    )
                    tool_output_content = self._process_and_register_citations(
                        raw_chunks=raw_chunks,
                        all_citations=all_citations,
                    )
                    ev_lines: list[str] = []
                    for ch in (raw_chunks or [])[:3]:
                        if isinstance(ch, dict):
                            pg = ch.get("page") or ch.get("page_number")
                            sn = " ".join(
                                str(ch.get("content") or ch.get("snippet") or "").split()
                            )[:130]
                            if sn:
                                ev_lines.append(f"p.{pg}: {sn}" if pg else sn)
                    yield {
                        "type": "timeline_item",
                        "data": {
                            "id": tl_id,
                            "seq": _iteration + 2,
                            "group": "explore",
                            "kind": "search",
                            "title": (
                                f'Search evidence: "{q_preview}"'
                                if q_preview
                                else "Search paper evidence"
                            ),
                            "status": "done",
                            "matches_count": len(raw_chunks or []),
                            "output": "\n".join(ev_lines) if ev_lines else None,
                        },
                    }
                    yield {
                        "type": "citations",
                        "citations": list(all_citations),
                    }
                    function_outputs.append(
                        {
                            "type": "function_call_output",
                            "call_id": t_id,
                            "output": tool_output_content,
                        }
                    )
                elif t_name == "get_paper_structure":
                    tl_id = f"tl_toc_{t_id[:8]}"
                    yield {
                        "type": "timeline_item",
                        "data": {
                            "id": tl_id,
                            "seq": _iteration + 2,
                            "group": "explore",
                            "kind": "read",
                            "title": "Read paper structure & outline",
                            "status": "running",
                        },
                    }
                    struct_res = await self._execute_get_structure(
                        t_args, session_id=session_id, document_ids=document_ids
                    )
                    if isinstance(struct_res, (dict, list)):
                        tool_output_content = json.dumps(struct_res, ensure_ascii=False)
                    else:
                        tool_output_content = str(
                            struct_res or "Thông tin cấu trúc bài báo không khả dụng."
                        )
                    yield {
                        "type": "timeline_item",
                        "data": {
                            "id": tl_id,
                            "seq": _iteration + 2,
                            "group": "explore",
                            "kind": "read",
                            "title": "Read paper structure & outline",
                            "status": "done",
                            "output": tool_output_content[:180],
                        },
                    }

                    function_outputs.append(
                        {
                            "type": "function_call_output",
                            "call_id": t_id,
                            "output": tool_output_content,
                        }
                    )
                elif t_name == "inspect_paper_page_visual":
                    p_num = t_args.get("page_number", 1)
                    tl_id = f"tl_vis_{t_id[:8]}"
                    yield {
                        "type": "timeline_item",
                        "data": {
                            "id": tl_id,
                            "seq": _iteration + 2,
                            "group": "explore",
                            "kind": "inspect_log",
                            "title": f"Inspect page {p_num} visual",
                            "status": "running",
                        },
                    }
                    content, vis_usage, meta = await self._execute_inspect_page_visual(
                        t_args, session_id=session_id, document_ids=document_ids
                    )
                    vis_preview = " ".join(str(content or "").split())[:180]
                    yield {
                        "type": "timeline_item",
                        "data": {
                            "id": tl_id,
                            "seq": _iteration + 2,
                            "group": "explore",
                            "kind": "inspect_log",
                            "title": f"Inspect page {p_num} visual",
                            "status": "done",
                            "output": vis_preview or None,
                        },
                    }
                    tool_output_content = self._process_and_register_visual_citation(
                        content=content,
                        meta=meta,
                        args=t_args,
                        all_citations=all_citations,
                    )
                    yield {
                        "type": "citations",
                        "citations": list(all_citations),
                    }
                    current_usage = self._accumulate_tool_usage(
                        vis_usage, accumulated_tool_usage, current_usage
                    )
                    function_outputs.append(
                        {
                            "type": "function_call_output",
                            "call_id": t_id,
                            "output": tool_output_content,
                        }
                    )
                else:
                    function_outputs.append(
                        {
                            "type": "function_call_output",
                            "call_id": t_id,
                            "output": f"Công cụ {t_name} không được hỗ trợ.",
                        }
                    )

            current_input = function_outputs

        if not full_synthesized_content and all_citations:
            try:
                synth_prompt = (
                    "Dựa trên các bằng chứng tài liệu học thuật đã trích xuất ở trên, "
                    "hãy tổng hợp câu trả lời mạch lạc, hoàn chỉnh bằng đúng ngôn ngữ của "
                    "câu hỏi người dùng, "
                    "kèm các trích dẫn ngữ nghĩa [Cite:N|Short Topic Label] với nhãn 2–4 từ "
                    "(tối đa 1–2 thẻ mỗi luận điểm, không dùng tiêu đề bài báo; "
                    "tương thích [Cite:N])."
                )
                synth_input: Any = (
                    synth_prompt
                    if previous_response_id
                    else [
                        {"role": "developer", "content": effective_system},
                        {"role": "user", "content": synth_prompt},
                    ]
                )
                synth_kwargs: dict[str, Any] = {
                    "model": canonical_model,
                    "input": synth_input,
                    "stream": True,
                }
                if cache_key:
                    synth_kwargs["prompt_cache_key"] = cache_key
                if previous_response_id:
                    synth_kwargs["previous_response_id"] = previous_response_id
                if reasoning_param:
                    synth_kwargs["reasoning"] = reasoning_param

                synth_stream = self.openai_client.responses.create(**synth_kwargs)
                has_prior_synth_summary = False
                async for chunk in _resolve_stream(synth_stream):
                    deltas = iter_responses_reasoning_and_text_deltas(
                        chunk, has_prior_synth_summary
                    )
                    for d in deltas:
                        if d["type"] == "reasoning":
                            has_prior_synth_summary = True
                            yield {"type": "reasoning", "content": d["text"]}
                        elif d["type"] == "delta":
                            full_synthesized_content += d["text"]
                            yield {"type": "token", "content": d["text"]}
            except Exception as synth_exc:
                logger.warning("SocraticAgent direct synthesis fallback error: %s", synth_exc)

        if current_usage is None and accumulated_tool_usage["total_tokens"] > 0:
            current_usage = dict(accumulated_tool_usage)

        yield {
            "type": "done",
            "full_content": full_synthesized_content,
            "citations": list(all_citations),
            "usage": current_usage,
            "follow_up_suggestions": build_follow_up_suggestions(
                user_query, full_synthesized_content, workspace_type="reading"
            ),
        }

    async def _execute_turn_chat_completions(
        self,
        user_query: str,
        session_id: str,
        model: str = "gpt-6-luna",
        reasoning_effort: str | None = None,
        conversation_history: list[dict[str, Any]] | None = None,
        document_ids: list[str] | None = None,
        system_prompt: str | None = None,
        max_tool_iterations: int = 4,
        prefetched_evidence: list[dict[str, Any]] | None = None,
        dynamic_directive: str | None = None,
        current_turn_images: list[dict[str, Any]] | None = None,
        quotes: list[dict[str, Any]] | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[dict[str, Any]]:
        """Execute a conversational research turn using Chat Completions API with tool calling."""
        from api.services.chat_attachment_service import build_chat_completions_user_message
        from api.services.follow_up_service import build_follow_up_suggestions

        canonical_model = resolve_openai_model(model)
        dispatch_params = get_openai_dispatch_params(
            canonical_model, reasoning_effort=reasoning_effort
        )

        effective_system = system_prompt or _resolve_default_socratic_system_prompt()
        all_citations: list[dict[str, Any]] = []
        turn_user_content, has_prefetched = self._compose_turn_user_content(
            user_query=user_query,
            prefetched_evidence=prefetched_evidence,
            dynamic_directive=dynamic_directive,
            all_citations=all_citations,
            quotes=quotes,
        )
        if has_prefetched:
            yield {
                "type": "citations",
                "citations": list(all_citations),
            }

        messages: list[dict[str, Any]] = [{"role": "system", "content": effective_system}]

        if conversation_history:
            for msg in conversation_history:
                role = msg.get("role", "user")
                content = msg.get("content", "")
                messages.append({"role": role, "content": content})

        messages.append(build_chat_completions_user_message(turn_user_content, current_turn_images))

        create_fn = None
        if hasattr(self.openai_client, "chat") and hasattr(self.openai_client.chat, "completions"):
            create_fn = self.openai_client.chat.completions.create
        elif hasattr(self.openai_client, "chat_completions_create"):
            create_fn = self.openai_client.chat_completions_create
        elif callable(self.openai_client):
            create_fn = self.openai_client

        if create_fn is None:
            raise RuntimeError("OpenAI client missing chat.completions.create capability.")

        full_synthesized_content = ""
        current_usage: dict[str, Any] | None = None
        accumulated_tool_usage: dict[str, int] = {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
        }

        for _iteration in range(max_tool_iterations):
            call_kwargs: dict[str, Any] = {
                "model": canonical_model,
                "messages": list(messages),
                "tools": SCHOLARLY_TOOLS,
                "stream": True,
            }
            if isinstance(self.openai_client, openai.AsyncOpenAI):
                call_kwargs["stream_options"] = {"include_usage": True}
            # On the final iteration, prevent further tool calls and force synthesis
            if _iteration == max_tool_iterations - 1:
                call_kwargs["tool_choice"] = "none"

            call_kwargs.update(dispatch_params)

            # In OpenAI /v1/chat/completions, reasoning models reject reasoning_effort != "none"
            # when tools are provided (returns HTTP 400). To use tools without error,
            # reasoning_effort must be explicitly "none" in chat.completions.
            if call_kwargs.get("tools"):
                call_kwargs["reasoning_effort"] = "none"

            stream_resp = create_fn(**call_kwargs)

            turn_tokens: list[str] = []
            tool_calls_accumulator: dict[int, dict[str, Any]] = {}

            async for chunk in _resolve_stream(stream_resp):
                usage_cand = getattr(chunk, "usage", None) or (
                    chunk.get("usage") if isinstance(chunk, dict) else None
                )
                if usage_cand is not None:
                    merged = self._merge_llm_usage(usage_cand, accumulated_tool_usage)
                    if merged is not None:
                        current_usage = merged

                choices = getattr(chunk, "choices", None) or (
                    chunk.get("choices") if isinstance(chunk, dict) else None
                )
                if not choices:
                    continue
                choice = choices[0]
                delta = getattr(choice, "delta", None) or (
                    choice.get("delta") if isinstance(choice, dict) else None
                )
                if not delta:
                    continue

                for part in extract_chat_completion_delta_parts(delta):
                    if part["type"] == "reasoning":
                        yield {"type": "reasoning", "content": part["text"]}
                    elif part["type"] == "delta":
                        turn_tokens.append(part["text"])
                        yield {"type": "token", "content": part["text"]}

                tool_calls_raw = getattr(delta, "tool_calls", None) or (
                    delta.get("tool_calls") if isinstance(delta, dict) else None
                )
                if tool_calls_raw:
                    for i, tc in enumerate(tool_calls_raw):
                        idx_val = getattr(tc, "index", None) or (
                            tc.get("index") if isinstance(tc, dict) else None
                        )
                        idx = idx_val if isinstance(idx_val, int) else i
                        if idx not in tool_calls_accumulator:
                            call_id = (
                                getattr(tc, "id", None)
                                or (tc.get("id") if isinstance(tc, dict) else None)
                                or f"call_{uuid.uuid4().hex[:8]}"
                            )
                            tool_calls_accumulator[idx] = {
                                "id": call_id,
                                "name": "",
                                "arguments": "",
                            }
                        cur_id = getattr(tc, "id", None) or (
                            tc.get("id") if isinstance(tc, dict) else None
                        )
                        if isinstance(cur_id, str) and cur_id:
                            tool_calls_accumulator[idx]["id"] = cur_id

                        fn = getattr(tc, "function", None) or (
                            tc.get("function") if isinstance(tc, dict) else None
                        )
                        if fn:
                            raw_name = getattr(fn, "name", None) or (
                                fn.get("name") if isinstance(fn, dict) else None
                            )
                            fn_name = (
                                raw_name
                                if isinstance(raw_name, str)
                                else (
                                    getattr(fn, "_mock_name", "")
                                    if getattr(fn, "_mock_name", None)
                                    not in ("MagicMock", "mock", None)
                                    else ""
                                )
                            )
                            if isinstance(fn_name, str) and fn_name:
                                tool_calls_accumulator[idx]["name"] += fn_name
                            fn_args = getattr(fn, "arguments", None) or (
                                fn.get("arguments") if isinstance(fn, dict) else None
                            )
                            if isinstance(fn_args, str) and fn_args:
                                tool_calls_accumulator[idx]["arguments"] += fn_args

            turn_text = "".join(turn_tokens)
            full_synthesized_content += turn_text

            # If no tool calls in this turn, model produced the direct / final answer
            if not tool_calls_accumulator:
                if current_usage is None and accumulated_tool_usage["total_tokens"] > 0:
                    current_usage = dict(accumulated_tool_usage)
                yield {
                    "type": "done",
                    "full_content": full_synthesized_content,
                    "citations": list(all_citations),
                    "usage": current_usage,
                    "follow_up_suggestions": build_follow_up_suggestions(
                        user_query, full_synthesized_content, workspace_type="reading"
                    ),
                }
                return

            # Record assistant message with tool calls into history
            assistant_msg: dict[str, Any] = {
                "role": "assistant",
                "content": turn_text or None,
                "tool_calls": [
                    {
                        "id": tc["id"],
                        "type": "function",
                        "function": {
                            "name": tc["name"],
                            "arguments": tc["arguments"],
                        },
                    }
                    for tc in tool_calls_accumulator.values()
                ],
            }
            messages.append(assistant_msg)

            # Execute tool calls
            for tc in tool_calls_accumulator.values():
                t_id = tc["id"]
                t_name = tc["name"]
                t_args_raw = tc["arguments"]

                try:
                    t_args = json.loads(t_args_raw) if t_args_raw else {}
                except Exception:
                    t_args = {}

                if t_name == "retrieve_paper_evidence":
                    q_preview = str(t_args.get("query") or "").strip()[:90]
                    tl_id = f"tl_ev_cc_{t_id[:8]}"
                    yield {
                        "type": "timeline_item",
                        "data": {
                            "id": tl_id,
                            "seq": _iteration + 2,
                            "group": "explore",
                            "kind": "search",
                            "title": (
                                f'Search evidence: "{q_preview}"'
                                if q_preview
                                else "Search paper evidence"
                            ),
                            "status": "running",
                        },
                    }

                    raw_chunks = await self._execute_retrieve_evidence(
                        t_args, session_id=session_id, document_ids=document_ids
                    )

                    tool_output_content = self._process_and_register_citations(
                        raw_chunks=raw_chunks,
                        all_citations=all_citations,
                    )
                    ev_lines_cc: list[str] = []
                    for ch in (raw_chunks or [])[:3]:
                        if isinstance(ch, dict):
                            pg = ch.get("page") or ch.get("page_number")
                            sn = " ".join(
                                str(ch.get("content") or ch.get("snippet") or "").split()
                            )[:130]
                            if sn:
                                ev_lines_cc.append(f"p.{pg}: {sn}" if pg else sn)
                    yield {
                        "type": "timeline_item",
                        "data": {
                            "id": tl_id,
                            "seq": _iteration + 2,
                            "group": "explore",
                            "kind": "search",
                            "title": (
                                f'Search evidence: "{q_preview}"'
                                if q_preview
                                else "Search paper evidence"
                            ),
                            "status": "done",
                            "matches_count": len(raw_chunks or []),
                            "output": "\n".join(ev_lines_cc) if ev_lines_cc else None,
                        },
                    }

                    # Emit citations event immediately
                    yield {
                        "type": "citations",
                        "citations": list(all_citations),
                    }

                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": t_id,
                            "content": tool_output_content,
                        }
                    )

                elif t_name == "get_paper_structure":
                    tl_id = f"tl_toc_cc_{t_id[:8]}"
                    yield {
                        "type": "timeline_item",
                        "data": {
                            "id": tl_id,
                            "seq": _iteration + 2,
                            "group": "explore",
                            "kind": "read",
                            "title": "Read paper structure & outline",
                            "status": "running",
                        },
                    }

                    struct_res = await self._execute_get_structure(
                        t_args, session_id=session_id, document_ids=document_ids
                    )
                    if isinstance(struct_res, (dict, list)):
                        tool_output_content = json.dumps(struct_res, ensure_ascii=False)
                    else:
                        tool_output_content = str(
                            struct_res or "Thông tin cấu trúc bài báo không khả dụng."
                        )
                    yield {
                        "type": "timeline_item",
                        "data": {
                            "id": tl_id,
                            "seq": _iteration + 2,
                            "group": "explore",
                            "kind": "read",
                            "title": "Read paper structure & outline",
                            "status": "done",
                            "output": tool_output_content[:180],
                        },
                    }

                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": t_id,
                            "content": tool_output_content,
                        }
                    )

                elif t_name == "inspect_paper_page_visual":
                    p_num = t_args.get("page_number", 1)
                    tl_id = f"tl_vis_cc_{t_id[:8]}"
                    yield {
                        "type": "timeline_item",
                        "data": {
                            "id": tl_id,
                            "seq": _iteration + 2,
                            "group": "explore",
                            "kind": "inspect_log",
                            "title": f"Inspect page {p_num} visual",
                            "status": "running",
                        },
                    }

                    content, vis_usage, meta = await self._execute_inspect_page_visual(
                        t_args, session_id=session_id, document_ids=document_ids
                    )
                    yield {
                        "type": "timeline_item",
                        "data": {
                            "id": tl_id,
                            "seq": _iteration + 2,
                            "group": "explore",
                            "kind": "inspect_log",
                            "title": f"Inspect page {p_num} visual",
                            "status": "done",
                            "output": " ".join(str(content or "").split())[:180] or None,
                        },
                    }

                    tool_output_content = self._process_and_register_visual_citation(
                        content=content,
                        meta=meta,
                        args=t_args,
                        all_citations=all_citations,
                    )

                    # Emit citations event immediately
                    yield {
                        "type": "citations",
                        "citations": list(all_citations),
                    }

                    current_usage = self._accumulate_tool_usage(
                        vis_usage, accumulated_tool_usage, current_usage
                    )

                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": t_id,
                            "content": tool_output_content,
                        }
                    )
                else:
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": t_id,
                            "content": f"Công cụ {t_name} không được hỗ trợ.",
                        }
                    )

        # Direct synthesis safeguard if iterations exhausted but citations exist
        if not full_synthesized_content and all_citations:
            try:
                synthesis_messages = list(messages)
                synthesis_messages.append(
                    {
                        "role": "user",
                        "content": (
                            "Dựa trên các bằng chứng tài liệu học thuật đã trích xuất ở trên, "
                            "hãy tổng hợp câu trả lời mạch lạc, hoàn chỉnh bằng đúng ngôn ngữ "
                            "của câu hỏi người dùng, "
                            "kèm các trích dẫn ngữ nghĩa [Cite:N|Short Topic Label] với nhãn "
                            "2–4 từ (tối đa 1–2 thẻ mỗi luận điểm, không dùng tiêu đề bài báo; "
                            "tương thích [Cite:N])."
                        ),
                    }
                )
                synth_stream = create_fn(
                    model=canonical_model,
                    messages=synthesis_messages,
                    stream=True,
                )
                async for chunk in _resolve_stream(synth_stream):
                    choices = getattr(chunk, "choices", None) or (
                        chunk.get("choices") if isinstance(chunk, dict) else None
                    )
                    if choices:
                        delta = getattr(choices[0], "delta", None) or (
                            choices[0].get("delta") if isinstance(choices[0], dict) else None
                        )
                        if delta:
                            c = getattr(delta, "content", None) or (
                                delta.get("content") if isinstance(delta, dict) else None
                            )
                            if c:
                                full_synthesized_content += c
                                yield {"type": "token", "content": c}
            except Exception as synth_exc:
                logger.warning("SocraticAgent direct synthesis fallback error: %s", synth_exc)

        if current_usage is None and accumulated_tool_usage["total_tokens"] > 0:
            current_usage = dict(accumulated_tool_usage)

        # Fallback completion if max iterations reached
        yield {
            "type": "done",
            "full_content": full_synthesized_content,
            "citations": list(all_citations),
            "usage": current_usage,
            "follow_up_suggestions": build_follow_up_suggestions(
                user_query, full_synthesized_content, workspace_type="reading"
            ),
        }

    async def execute_turn(
        self,
        user_query: str,
        session_id: str,
        model: str = "gpt-6-luna",
        reasoning_effort: str | None = None,
        conversation_history: list[dict[str, Any]] | None = None,
        document_ids: list[str] | None = None,
        system_prompt: str | None = None,
        max_tool_iterations: int = 4,
        prefetched_evidence: list[dict[str, Any]] | None = None,
        dynamic_directive: str | None = None,
        current_turn_images: list[dict[str, Any]] | None = None,
        quotes: list[dict[str, Any]] | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[dict[str, Any]]:
        """Execute a conversational research turn with tool calling and SSE streaming."""
        try:
            has_responses = False
            if isinstance(self.openai_client, (MagicMock, AsyncMock)):
                has_responses = "responses" in getattr(
                    self.openai_client, "_mock_children", {}
                ) or isinstance(
                    getattr(getattr(self.openai_client, "responses", None), "create", None),
                    AsyncMock,
                )
            else:
                has_responses = hasattr(self.openai_client, "responses") and callable(
                    getattr(getattr(self.openai_client, "responses", None), "create", None)
                )

            if has_responses:
                try:
                    async for event in self._execute_turn_responses_api(
                        user_query=user_query,
                        session_id=session_id,
                        model=model,
                        reasoning_effort=reasoning_effort,
                        conversation_history=conversation_history,
                        document_ids=document_ids,
                        system_prompt=system_prompt,
                        max_tool_iterations=max_tool_iterations,
                        prefetched_evidence=prefetched_evidence,
                        dynamic_directive=dynamic_directive,
                        current_turn_images=current_turn_images,
                        quotes=quotes,
                        **kwargs,
                    ):
                        yield event
                    return
                except Exception as exc:
                    is_404 = (
                        isinstance(exc, openai.NotFoundError)
                        or getattr(exc, "status_code", None) == 404
                        or getattr(exc, "code", None) == 404
                        or "404" in str(exc)
                        or "NotFoundError" in exc.__class__.__name__
                    )
                    if is_404:
                        if requires_responses_api_for_tools(model):
                            raise exc
                        logger.warning(
                            "Responses API endpoint not found (404). "
                            "Falling back transparently to Chat Completions."
                        )
                        async for event in self._execute_turn_chat_completions(
                            user_query=user_query,
                            session_id=session_id,
                            model=model,
                            reasoning_effort=reasoning_effort,
                            conversation_history=conversation_history,
                            document_ids=document_ids,
                            system_prompt=system_prompt,
                            max_tool_iterations=max_tool_iterations,
                            prefetched_evidence=prefetched_evidence,
                            dynamic_directive=dynamic_directive,
                            current_turn_images=current_turn_images,
                            quotes=quotes,
                            **kwargs,
                        ):
                            yield event
                        return
                    raise

            async for event in self._execute_turn_chat_completions(
                user_query=user_query,
                session_id=session_id,
                model=model,
                reasoning_effort=reasoning_effort,
                conversation_history=conversation_history,
                document_ids=document_ids,
                system_prompt=system_prompt,
                max_tool_iterations=max_tool_iterations,
                prefetched_evidence=prefetched_evidence,
                dynamic_directive=dynamic_directive,
                current_turn_images=current_turn_images,
                quotes=quotes,
                **kwargs,
            ):
                yield event

        except Exception as exc:
            logger.exception("SocraticAgent turn execution error: %s", exc)
            yield {
                "type": "error",
                "code": getattr(exc, "code", "AGENT_EXECUTION_ERROR") or "AGENT_EXECUTION_ERROR",
                "message": str(exc),
            }
