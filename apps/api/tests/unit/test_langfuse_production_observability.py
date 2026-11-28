"""Unit tests for Deep Track 1 Langfuse Production Observability & Governance contracts."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from api import app
from api.core.config import Settings
from api.services.ai_tracing_service import (
    AITracingService,
    PromptRef,
    UsageAccumulator,
    build_trace_tags,
    extract_openai_usage,
    get_ai_tracing_service,
    pseudonymize_user_id,
    sanitize_payload,
)
from api.services.openai_client_factory import (
    close_shared_openai_clients,
    create_async_openai_client,
)
from httpx import ASGITransport, AsyncClient


class _FakeOtelSpan:
    def __init__(self) -> None:
        self.attributes: dict[str, object] = {}

    def is_recording(self) -> bool:
        return True

    def set_attribute(self, key: str, value: object) -> None:
        self.attributes[key] = value


class _FakeRawSpan:
    def __init__(self, trace_id: str = "trace-abc-123") -> None:
        self.trace_id = trace_id
        self._otel_span = _FakeOtelSpan()
        self.updates: list[dict[str, object]] = []
        self.scores: list[dict[str, object]] = []

    def update(self, **kwargs: object) -> None:
        self.updates.append(kwargs)

    def score(self, **kwargs: object) -> None:
        self.scores.append(kwargs)

    def score_trace(self, **kwargs: object) -> None:
        self.scores.append(kwargs)


class _FakeContextManager:
    def __init__(self, raw_span: _FakeRawSpan) -> None:
        self._raw_span = raw_span

    def __enter__(self) -> _FakeRawSpan:
        return self._raw_span

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> bool:
        return False


class _FakeLangfuseClient:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []
        self.spans: list[_FakeRawSpan] = []

    def start_as_current_observation(self, **kwargs: object) -> _FakeContextManager:
        self.calls.append(kwargs)
        span = _FakeRawSpan(trace_id="trace-root-001")
        self.spans.append(span)
        return _FakeContextManager(span)

    def get_current_trace_id(self) -> str:
        return "trace-root-001"


def test_settings_environment_aware_content_mode_defaults() -> None:
    dev_cfg = Settings(ENVIRONMENT="development")
    assert dev_cfg.LANGFUSE_CONTENT_MODE == "full"

    prod_cfg = Settings(ENVIRONMENT="production", LLM_PROVIDER="openai")
    assert prod_cfg.LANGFUSE_CONTENT_MODE == "redacted"

    legacy_zdr_cfg = Settings(ENVIRONMENT="development", LANGFUSE_MASK_INPUT_OUTPUT=True)
    assert legacy_zdr_cfg.LANGFUSE_CONTENT_MODE == "metadata_only"


def test_sanitize_payload_modes_preserve_technical_metadata_and_scrub_secrets_and_pii() -> None:
    payload = {
        "workspace": "reading",
        "feature": "socratic_chat",
        "status": "fallback",
        "error_code": "HTTP_400_TEMPERATURE",
        "query": "Contact alice@university.edu with Bearer secret-token-1234567890",
        "long_chunk": "A" * 700,
    }

    full = sanitize_payload(payload, content_mode="full")
    assert full["workspace"] == "reading"
    assert "Bearer [REDACTED]" in full["query"]
    assert len(full["long_chunk"]) == 700

    redacted = sanitize_payload(payload, content_mode="redacted", snippet_chars=120)
    assert redacted["workspace"] == "reading"
    assert redacted["status"] == "fallback"
    assert redacted["error_code"] == "HTTP_400_TEMPERATURE"
    assert "[REDACTED_EMAIL]" in redacted["query"]
    assert "Bearer [REDACTED]" in redacted["query"]
    assert "[TRUNCATED: chars=700" in redacted["long_chunk"]

    meta_only = sanitize_payload(payload, content_mode="metadata_only")
    assert meta_only["workspace"] == "reading"
    assert meta_only["feature"] == "socratic_chat"
    assert meta_only["error_code"] == "HTTP_400_TEMPERATURE"
    assert meta_only["query"].startswith("[MASKED_DATA: chars=")
    assert meta_only["long_chunk"].startswith("[MASKED_DATA: chars=700")


def test_pseudonymize_user_id_is_idempotent_single_hash() -> None:
    first = pseudonymize_user_id("123e4567-e89b-12d3-a456-426614174000")
    assert first is not None
    assert first.startswith("usr_")
    assert len(first) == 68
    assert pseudonymize_user_id(first) == first


def test_strict_root_trace_ownership_and_pseudonymized_otel_user_id() -> None:
    fake_client = _FakeLangfuseClient()
    tracer = AITracingService(enabled=False)
    tracer.client = fake_client
    tracer.content_mode = "full"

    raw_uid = "user-raw-uuid-999"
    expected_uid = pseudonymize_user_id(raw_uid)

    with tracer.trace(
        name="reading.chat.turn",
        session_id="sess-1",
        user_id=raw_uid,
        tags=build_trace_tags(workspace="reading", model="gpt-6-luna"),
    ):
        with tracer.span(name="turn.closing", as_type="chain"):
            pass

    from langfuse import LangfuseOtelSpanAttributes as A

    root_otel = fake_client.spans[0]._otel_span.attributes
    child_otel = fake_client.spans[1]._otel_span.attributes

    assert root_otel[A.AS_ROOT] is True
    assert root_otel[A.TRACE_NAME] == "reading.chat.turn"
    assert root_otel[A.TRACE_USER_ID] == expected_uid
    assert A.AS_ROOT not in child_otel
    assert A.TRACE_NAME not in child_otel


def test_extract_openai_usage_responses_and_chat_and_accumulator() -> None:
    responses_obj = SimpleNamespace(
        usage=SimpleNamespace(
            input_tokens=1000,
            output_tokens=250,
            total_tokens=1250,
            input_tokens_details=SimpleNamespace(cached_tokens=750),
            output_tokens_details=SimpleNamespace(reasoning_tokens=100),
        )
    )
    u1 = extract_openai_usage(responses_obj)
    assert u1.input_tokens == 1000
    assert u1.cached_input_tokens == 750
    assert u1.output_tokens == 250
    assert u1.reasoning_tokens == 100
    assert u1.total_tokens == 1250

    details = u1.to_langfuse_usage_details()
    assert details == {
        "input": 250,
        "input_cache_read": 750,
        "output": 250,
        "output_reasoning": 100,
        "total": 1250,
    }
    assert "prompt_tokens" not in details
    assert "completion_tokens" not in details

    chat_obj = SimpleNamespace(
        usage=SimpleNamespace(
            prompt_tokens=400,
            completion_tokens=100,
            total_tokens=500,
            prompt_tokens_details=SimpleNamespace(cached_tokens=200),
            completion_tokens_details=SimpleNamespace(reasoning_tokens=0),
        )
    )
    u2 = extract_openai_usage(chat_obj)
    acc = UsageAccumulator()
    acc.add(u1)
    acc.add(u2)
    meta = acc.to_metadata()
    assert meta["total_input_tokens"] == 1400
    assert meta["total_cached_tokens"] == 950
    assert meta["total_output_tokens"] == 350
    assert meta["total_reasoning_tokens"] == 100
    assert meta["llm_steps"] == 2
    assert meta["cache_hit_ratio"] == round(950 / 1400, 4)


def test_prompt_ref_passed_to_langfuse_generation() -> None:
    fake_client = _FakeLangfuseClient()
    tracer = AITracingService(enabled=False)
    tracer.client = fake_client

    fake_prompt_obj = MagicMock(name="langfuse_prompt_client")
    ref = PromptRef.from_text(
        name="socratic_system",
        template_text="You are a Socratic tutor.",
        prompt_obj=fake_prompt_obj,
    )

    with tracer.generation(name="agent.socratic.step_1", model="gpt-6-luna", prompt_ref=ref):
        pass

    call = fake_client.calls[0]
    assert call["prompt"] is fake_prompt_obj
    assert call["metadata"]["prompt_name"] == "socratic_system"
    assert call["metadata"]["prompt_version"] == ref.version


@pytest.mark.asyncio
async def test_middleware_exposes_x_trace_id_header() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/health")

    assert res.status_code == 200
    assert "x-request-id" in res.headers
    assert "x-trace-id" in res.headers
    assert len(res.headers["x-trace-id"]) > 0


@pytest.mark.asyncio
async def test_openai_client_factory_creates_and_closes_pooled_clients() -> None:
    c1 = create_async_openai_client(
        api_key="sk-test-key-1234567890", base_url="https://api.openai.com/v1"
    )
    c2 = create_async_openai_client(
        api_key="sk-test-key-1234567890", base_url="https://api.openai.com/v1"
    )
    assert c1 is c2
    await close_shared_openai_clients()


def test_get_ai_tracing_service_returns_singleton() -> None:
    s1 = get_ai_tracing_service()
    s2 = get_ai_tracing_service()
    assert s1 is s2


def test_record_score_scrubs_pii_and_truncates_under_redacted_mode() -> None:
    fake_client = MagicMock()
    tracer = AITracingService(enabled=False, content_mode="redacted", snippet_chars=60)
    tracer.client = fake_client

    ok = tracer.record_score(
        name="user_feedback",
        value=1.0,
        trace_id="trace-pii-1",
        comment="Reach me at bob@lab.org about Bearer secret-abc-1234567890",
        metadata={
            "workspace": "reading",
            "reason": "bob@lab.org reported " + ("X" * 120),
        },
    )
    assert ok is True
    kwargs = fake_client.create_score.call_args.kwargs
    assert "[REDACTED_EMAIL]" in kwargs["comment"]
    assert "Bearer [REDACTED]" in kwargs["comment"]
    assert kwargs["metadata"]["workspace"] == "reading"
    assert "[REDACTED_EMAIL]" in kwargs["metadata"]["reason"]
    assert "[TRUNCATED:" in kwargs["metadata"]["reason"]


def test_sanitize_payload_masks_reason_and_handles_bytes_and_pydantic() -> None:
    from pydantic import BaseModel

    class _Sample(BaseModel):
        workspace: str = "reading"
        fallback_reason: str = "Secret leak from alice@uni.edu"
        raw: bytes = b"12345"

    out = sanitize_payload(_Sample(), content_mode="metadata_only")
    assert out["workspace"] == "reading"
    assert out["fallback_reason"].startswith("[MASKED_DATA: chars=")
    assert out["raw"] == "[BINARY_DATA: bytes=5]"


def test_extract_openai_usage_ignores_magicmock_attributes() -> None:
    chunk = MagicMock(type="response.output_item.added")
    usage = extract_openai_usage(chunk)
    assert usage.input_tokens == 0
    assert usage.output_tokens == 0
    assert usage.total_tokens == 0
