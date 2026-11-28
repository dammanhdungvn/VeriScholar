"""Mock LLM Adapter for zero-API-key local development and automated testing.

Adheres strictly to the OpenAI Responses API and Chat Completions specifications,
streaming pedagogical Socratic breakdowns, conceptual Knowledge Graph link syntheses,
and academic LaTeX coauthor proposals without contacting external cloud APIs.
"""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import structlog
from api.core.config import settings

logger = structlog.get_logger(__name__)


def should_use_mock_llm(api_key: str | None = None) -> bool:
    """Determine if local mock LLM provider should be used.

    Returns True iff ENVIRONMENT is not production, LLM_PROVIDER is 'mock',
    and no non-empty explicit or BYOK API key was provided.
    """
    if getattr(settings, "ENVIRONMENT", "") == "production":
        return False
    if str(getattr(settings, "LLM_PROVIDER", "")).lower() != "mock":
        return False
    return not (api_key and api_key.strip())


async def resolve_openai_key_for_user(
    user_id: str | UUID | None = None,
    db: Any = None,
    explicit_key: str | None = None,
) -> str | None:
    """Resolve effective OpenAI API key with precedence: explicit > user BYOK > system settings.

    Safely handles None, mock, and disconnected database sessions without crashing.
    """
    if explicit_key and explicit_key.strip():
        return explicit_key.strip()

    if user_id and db is not None:
        try:
            from api.repositories.user_api_key_repository import UserApiKeyRepository

            repo = UserApiKeyRepository(db)
            key = await repo.get_decrypted_key(user_id, provider="openai")
            if key and key.strip():
                return key.strip()
        except Exception as exc:
            logger.debug("user_byok_key_lookup_skipped", error=str(exc))

    key_cand = getattr(settings, "OPENAI_API_KEY", None)
    if key_cand:
        raw_key = (
            key_cand.get_secret_value() if hasattr(key_cand, "get_secret_value") else str(key_cand)
        )
        if raw_key and raw_key.strip():
            return raw_key.strip()

    return None


class MockResponseChunk:
    """Universal chunk representation matching both Responses API and Chat Completions."""

    def __init__(
        self,
        chunk_type: str,
        delta: str = "",
        reasoning_delta: str = "",
        response_id: str = "resp_mock_001",
        usage: dict[str, int] | None = None,
        is_chat_completion: bool = False,
    ) -> None:
        self.type = chunk_type
        self.delta = delta or reasoning_delta
        self.id = response_id
        self.usage = usage
        self.response = SimpleNamespace(
            id=response_id,
            usage=usage or {"total_tokens": 80, "prompt_tokens": 40, "completion_tokens": 40},
        )
        if is_chat_completion:
            choice_delta = SimpleNamespace(
                content=delta if delta else None,
                reasoning_content=reasoning_delta if reasoning_delta else None,
            )
            self.choices = [
                SimpleNamespace(
                    delta=choice_delta,
                    finish_reason="stop"
                    if chunk_type in ("response.completed", "response.done")
                    else None,
                )
            ]
        else:
            self.choices = None

    def get(self, key: str, default: Any = None) -> Any:
        return getattr(self, key, default)

    def __getitem__(self, key: str) -> Any:
        return getattr(self, key)


class MockResponseCompleted:
    """Synchronous completed Responses API response object."""

    def __init__(self, text: str, reasoning: str = "") -> None:
        self.id = f"resp_mock_{uuid4().hex[:8]}"
        self.output_text = text
        self.output = [
            SimpleNamespace(
                type="message",
                role="assistant",
                content=[SimpleNamespace(type="text", text=text)],
            )
        ]
        self.usage = {"total_tokens": 100, "prompt_tokens": 50, "completion_tokens": 50}

    def get(self, key: str, default: Any = None) -> Any:
        return getattr(self, key, default)


class MockChatCompletionResponse:
    """Synchronous completed Chat Completions response object."""

    def __init__(self, text: str) -> None:
        self.id = f"chatcmpl_mock_{uuid4().hex[:8]}"
        self.choices = [
            SimpleNamespace(
                message=SimpleNamespace(role="assistant", content=text),
                finish_reason="stop",
            )
        ]
        self.usage = {"total_tokens": 100, "prompt_tokens": 50, "completion_tokens": 50}

    def get(self, key: str, default: Any = None) -> Any:
        return getattr(self, key, default)


class MockAsyncStream:
    """Async iterator for streaming chunks."""

    def __init__(self, chunks: list[MockResponseChunk]) -> None:
        self._chunks = chunks

    def __aiter__(self) -> MockAsyncStream:
        self._iter = iter(self._chunks)
        return self

    async def __anext__(self) -> MockResponseChunk:
        await asyncio.sleep(0)
        try:
            return next(self._iter)
        except StopIteration:
            raise StopAsyncIteration from None


def _extract_text_from_input(input_data: Any) -> str:
    """Safely extract text from string or multimodal list[dict] Responses/Chat input payloads."""
    if input_data is None:
        return ""
    if isinstance(input_data, str):
        return input_data
    if isinstance(input_data, dict):
        content = input_data.get("content")
        if content is not None:
            return _extract_text_from_input(content)
        if input_data.get("type") in ("input_text", "text"):
            return str(input_data.get("text") or "")
        return ""
    if isinstance(input_data, (list, tuple)):
        parts: list[str] = []
        for item in input_data:
            if isinstance(item, dict):
                itype = item.get("type")
                if itype in ("input_image", "image_url"):
                    continue
                if itype in ("input_text", "text"):
                    txt = str(item.get("text") or "").strip()
                    if txt:
                        parts.append(txt)
                    continue
                if "content" in item:
                    sub = _extract_text_from_input(item.get("content")).strip()
                    if sub:
                        parts.append(sub)
                    continue
            elif isinstance(item, str) and item.strip():
                parts.append(item.strip())
        return " ".join(parts)
    return str(input_data)


def _detect_role(
    instructions: str = "", tools: list[Any] | None = None, input_data: Any = None
) -> str:
    """Detect workspace agent role based on instructions, tools, and input keywords."""
    extracted_input = _extract_text_from_input(input_data)
    combined = f"{instructions} {json.dumps(tools or [], default=str)} {extracted_input}".lower()
    if any(
        k in combined
        for k in (
            "latex",
            "coauthor",
            "sandbox",
            "booktabs",
            "draft",
            "compile_document",
            "edit_file",
        )
    ):
        return "coauthor"
    if any(
        k in combined
        for k in (
            "graph",
            "canvas",
            "subgraph",
            "spotlight",
            "concept_navigator",
            "ego-graph",
            "node_ids",
        )
    ):
        return "graph"
    return "socratic"


def _build_mock_chunks(
    role: str, input_data: Any = None, is_chat_completion: bool = False
) -> list[MockResponseChunk]:
    """Build realistic pedagogical or synthesis chunks for the detected agent role."""
    resp_id = f"resp_mock_{uuid4().hex[:8]}"
    chunks: list[MockResponseChunk] = []

    if role == "coauthor":
        reasoning_text = (
            "Đang phân tích cấu trúc bản thảo và tạo đề xuất bảng đối chuẩn tuân thủ chuẩn "
            "booktabs học thuật."
        )
        body_text = (
            "### Đề xuất Chỉnh sửa Bản thảo (LaTeX Coauthor - Mock Mode)\n\n"
            "Bảng so sánh sau đây được định dạng theo chuẩn `booktabs` chuyên nghiệp:\n\n"
            "```latex\n"
            "\\begin{table}[htbp]\n"
            "\\centering\n"
            "\\caption{Benchmark Comparison of Core Metrics}\n"
            "\\label{tab:mock_benchmark}\n"
            "\\begin{tabular}{lrr}\n"
            "\\toprule\n"
            "Method & Accuracy (\\%) & Latency (ms) \\\\\n"
            "\\midrule\n"
            "Baseline & 85.4 & 14.2 \\\\\n"
            "VeriScholar (Proposed) & 93.6 & 7.8 \\\\\n"
            "\\bottomrule\n"
            "\\end{tabular}\n"
            "\\end{table}\n"
            "```\n\n"
            "Bảng đã sẵn sàng để tích hợp vào bản thảo LaTeX."
        )
    elif role == "graph":
        reasoning_text = (
            "Khảo sát cấu trúc tri thức đồ thị và tổng hợp các liên kết khái niệm trên "
            "Knowledge Graph Canvas."
        )
        body_text = (
            "### Tổng hợp Liên kết Khái niệm (Knowledge Graph Canvas - Mock Mode)\n\n"
            "Phân tích đồ thị tri thức đã xác định các cụm nút trọng tâm:\n\n"
            "- **Foundation**: Các lý thuyết nền tảng và phương pháp cốt lõi định hình bài toán.\n"
            "- **Delta**: Đóng góp độc bản về mặt kiến trúc và tối ưu hóa giải thuật so với các "
            "công trình trước.\n"
            "- **Bottleneck**: Những nút cổ chai về mặt dữ liệu và hiệu năng cần được giải quyết "
            "trong tương lai.\n\n"
            "Đồ thị đã được đồng bộ với không gian khám phá của bạn."
        )
    else:  # socratic
        reasoning_text = (
            "Phân tích tài liệu theo phương pháp Socratic 5 tầng: Toán học, Kiến trúc, "
            "Thực nghiệm, Ý nghĩa nhận thức và Giới hạn."
        )
        body_text = (
            "### Phân tích Socratic (Chế độ mô phỏng / Mock Mode)\n\n"
            "1. **Bản chất Toán học**: Các công thức nền tảng thiết lập quan hệ hàm số giữa không "
            "gian biểu diễn và hàm mục tiêu.\n\n"
            "2. **Kiến trúc Hệ thống**: Thiết kế phân tầng cho phép phân tách ranh giới rõ ràng "
            "giữa biểu diễn và tính toán.\n\n"
            "3. **Thực nghiệm & Đối chuẩn**: Hiệu năng vượt trội trên các tập kiểm thử học thuật "
            "[Cite: p.1, Abstract].\n\n"
            "4. **Ý nghĩa Nhận thức**: Khẳng định tính hiệu quả của cơ chế kết nối nhân quả.\n\n"
            "5. **Giới hạn & Thách thức**: Chi phí tính toán tiệm cận và khả năng tổng quát hóa "
            "với dữ liệu thưa."
        )

    # 1. Yield reasoning delta
    chunks.append(
        MockResponseChunk(
            chunk_type="response.reasoning_text.delta",
            reasoning_delta=reasoning_text,
            response_id=resp_id,
            is_chat_completion=is_chat_completion,
        )
    )

    # 2. Yield progressive text deltas
    words = body_text.split(" ")
    for i in range(0, len(words), 4):
        piece = " ".join(words[i : i + 4])
        if i + 4 < len(words):
            piece += " "
        chunks.append(
            MockResponseChunk(
                chunk_type="response.output_text.delta",
                delta=piece,
                response_id=resp_id,
                is_chat_completion=is_chat_completion,
            )
        )

    # 3. Yield completion
    chunks.append(
        MockResponseChunk(
            chunk_type="response.completed",
            response_id=resp_id,
            usage={"total_tokens": 120, "prompt_tokens": 60, "completion_tokens": 60},
            is_chat_completion=is_chat_completion,
        )
    )

    return chunks


class LocalMockResponses:
    """Mock implementation of client.responses resource."""

    async def create(
        self,
        model: str = "",
        instructions: str = "",
        input: Any = None,
        tools: list[Any] | None = None,
        stream: bool = False,
        **kwargs: Any,
    ) -> Any:
        role = _detect_role(instructions, tools, input)
        chunks = _build_mock_chunks(role, input, is_chat_completion=False)
        if stream:
            return MockAsyncStream(chunks)
        full_text = "".join(
            c.delta
            for c in chunks
            if c.type in ("response.output_text.delta", "response.text.delta")
        )
        return MockResponseCompleted(full_text)


class LocalMockCompletions:
    """Mock implementation of client.chat.completions resource."""

    async def create(
        self,
        model: str = "",
        messages: list[dict[str, Any]] | None = None,
        tools: list[Any] | None = None,
        stream: bool = False,
        **kwargs: Any,
    ) -> Any:
        instructions = ""
        user_input = ""
        if messages:
            for m in messages:
                if m.get("role") == "system":
                    instructions += " " + _extract_text_from_input(m.get("content"))
                elif m.get("role") == "user":
                    user_input += " " + _extract_text_from_input(m.get("content"))
        role = _detect_role(instructions, tools, user_input)
        chunks = _build_mock_chunks(role, user_input, is_chat_completion=True)
        if stream:
            return MockAsyncStream(chunks)
        full_text = "".join(
            c.delta
            for c in chunks
            if c.type in ("response.output_text.delta", "response.text.delta")
        )
        return MockChatCompletionResponse(full_text)


class LocalMockChat:
    """Mock implementation of client.chat resource."""

    def __init__(self) -> None:
        self.completions = LocalMockCompletions()


class LocalMockOpenAIClient:
    """Zero-key local mock OpenAI client adhering to Responses and Chat Completions API.

    Keeps 'mock' in class name to align with session_chat_service.py's is_mocked_client check.
    """

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        **kwargs: Any,
    ) -> None:
        self.api_key = api_key or "mock-key"
        self.base_url = base_url or "http://localhost:8000/mock-llm"
        self.responses = LocalMockResponses()
        self.chat = LocalMockChat()
        self.chat_completions_create = self.chat.completions.create


def build_mock_source_attributions(role: str) -> list[dict[str, Any]]:
    """Return deterministic mock source attributions without external network calls."""
    from api.services.source_attribution_helper import (
        build_bibtex_key_and_entry,
        build_source_attribution,
    )

    title = "Attention Is All You Need"
    authors = ["Ashish Vaswani", "Noam Shazeer", "Niki Parmar"]
    year = 2017
    arxiv_id = "1706.03762"
    doc_id = "00000000-0000-0000-0000-000000000101"
    bibtex_key, bibtex_entry = build_bibtex_key_and_entry(
        title=title,
        authors=authors,
        year=year,
        fallback_id=arxiv_id,
        arxiv_id=arxiv_id,
    )

    if role == "graph":
        return [
            build_source_attribution(
                id="graph:mock_node_vaswani_2017",
                source_type="library_graph",
                title=title,
                year=year,
                document_id=doc_id,
                node_id="mock_node_vaswani_2017",
                arxiv_id=arxiv_id,
                snippet=(
                    "The Transformer architecture relies entirely on self-attention mechanisms "
                    "to compute representations without recurrence or convolutions."
                ),
                score=0.95,
                bibtex_key=bibtex_key,
                bibtex_entry=bibtex_entry,
            )
        ]

    return [
        build_source_attribution(
            id=f"pdf:{doc_id}",
            source_type="library_pdf",
            title=title,
            year=year,
            document_id=doc_id,
            node_id=None,
            arxiv_id=arxiv_id,
            snippet=(
                "Scaled dot-product attention and multi-head attention enable parallelizable "
                "sequence modeling with strong empirical benchmarks."
            ),
            score=0.94,
            bibtex_key=bibtex_key,
            bibtex_entry=bibtex_entry,
        )
    ]
