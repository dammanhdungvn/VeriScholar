"""Unit tests for Langfuse QC failure attribution and 5-stage diagnostic helpers."""

from __future__ import annotations

import json

import httpx
import openai
from api.services.ai_tracing_service import (
    ALLOWLISTED_TECHNICAL_KEYS,
    QC_ERROR_CATEGORIES,
    AITracingService,
    QCErrorDiagnosis,
    classify_ai_pipeline_error,
    finalize_qc_trace_verdict,
    sanitize_payload,
)


class _FakeOtelSpan:
    def __init__(self) -> None:
        self.attributes: dict[str, object] = {}

    def is_recording(self) -> bool:
        return True

    def set_attribute(self, key: str, value: object) -> None:
        self.attributes[key] = value


class _FakeRawSpan:
    def __init__(self, trace_id: str = "trace-qc-001") -> None:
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
        span = _FakeRawSpan(trace_id="trace-qc-001")
        self.spans.append(span)
        return _FakeContextManager(span)

    def get_current_trace_id(self) -> str:
        return "trace-qc-001"


def _make_httpx_response(status_code: int) -> httpx.Response:
    req = httpx.Request("POST", "https://api.openai.com/v1/responses")
    return httpx.Response(status_code=status_code, request=req)


def test_classify_ai_pipeline_error_maps_openai_and_clsi_faults() -> None:
    assert {
        "AUTH_API_KEY_INVALID_OR_EXPIRED",
        "BILLING_QUOTA_EXHAUSTED",
        "RATE_LIMIT_TRANSIENT",
        "UPSTREAM_TIMEOUT_OR_NETWORK",
        "CONTEXT_OR_MODEL_INVALID",
        "EMPTY_EVIDENCE_RETRIEVAL",
        "FOLDER_ISOLATION_LEAK",
        "HALLUCINATION_OR_UNGROUNDED",
        "CITATION_MISMATCH_OR_FABRICATED",
        "MEMORY_LOST_ACROSS_TURNS",
        "LATEX_COMPILE_ERROR",
        "TOOL_EXECUTION_ERROR",
        "INTERNAL_EXCEPTION",
    }.issubset(QC_ERROR_CATEGORIES)

    # 1. OpenAI 401 AuthenticationError (with secret key in message to verify scrubbing)
    auth_exc = openai.AuthenticationError(
        "Incorrect API key provided: sk-proj-secret1234567890abcdef",
        response=_make_httpx_response(401),
        body={"error": {"code": "invalid_api_key", "message": "Invalid key"}},
    )
    auth_diag = classify_ai_pipeline_error(
        auth_exc,
        stage="4. Generate Answer & Tools",
        component="llm.response.gpt-6-luna",
    )
    assert isinstance(auth_diag, QCErrorDiagnosis)
    assert auth_diag.qc_verdict == "FAIL"
    assert auth_diag.qc_error_category == "AUTH_API_KEY_INVALID_OR_EXPIRED"
    assert auth_diag.qc_failed_stage == "4. Generate Answer & Tools"
    assert "llm.response.gpt-6-luna" in auth_diag.qc_failure_location
    assert auth_diag.level == "ERROR"
    assert auth_diag.http_status == 401
    assert auth_diag.provider_error_code == "invalid_api_key"
    assert "sk-proj-secret1234567890abcdef" not in auth_diag.qc_human_diagnosis
    assert "sk-[REDACTED]" in auth_diag.qc_human_diagnosis

    # 2. OpenAI 429 RateLimitError with insufficient_quota
    quota_exc = openai.RateLimitError(
        "You exceeded your current quota, please check your plan and billing details.",
        response=_make_httpx_response(429),
        body={"error": {"code": "insufficient_quota", "type": "insufficient_quota"}},
    )
    quota_diag = classify_ai_pipeline_error(
        quota_exc,
        stage="4. Generate Answer & Tools",
        component="llm.response.gpt-6-luna",
    )
    assert quota_diag.qc_verdict == "FAIL"
    assert quota_diag.qc_error_category == "BILLING_QUOTA_EXHAUSTED"
    assert quota_diag.level == "ERROR"
    assert quota_diag.http_status == 429
    assert quota_diag.provider_error_code == "insufficient_quota"

    # 3. OpenAI 429 transient rate limit
    transient_exc = openai.RateLimitError(
        "Rate limit reached for gpt-6-luna in organization org-xyz on tokens per min.",
        response=_make_httpx_response(429),
        body={"error": {"code": "rate_limit_exceeded", "type": "requests"}},
    )
    transient_diag = classify_ai_pipeline_error(
        transient_exc,
        stage="2. Normalize & Understand Question",
        component="llm.query_rewrite",
    )
    assert transient_diag.qc_error_category == "RATE_LIMIT_TRANSIENT"
    assert transient_diag.http_status == 429
    assert transient_diag.provider_error_code == "rate_limit_exceeded"
    assert transient_diag.level in {"WARNING", "ERROR"}

    # 4. Upstream timeout
    timeout_exc = openai.APITimeoutError(
        request=httpx.Request("POST", "https://api.openai.com/v1/responses")
    )
    timeout_diag = classify_ai_pipeline_error(
        timeout_exc,
        stage="3. Retrieve Evidence",
        component="rag.query_embedding",
    )
    assert timeout_diag.qc_verdict == "FAIL"
    assert timeout_diag.qc_error_category == "UPSTREAM_TIMEOUT_OR_NETWORK"
    assert timeout_diag.level == "ERROR"

    # 5. CLSI LaTeX compilation failure
    clsi_exc = RuntimeError(
        "CLSI pdflatex exited with code 1: ! Undefined control sequence at line 42"
    )
    clsi_diag = classify_ai_pipeline_error(
        clsi_exc,
        stage="4. Generate Answer & Tools",
        component="tool.compile_latex",
    )
    assert clsi_diag.qc_verdict == "FAIL"
    assert clsi_diag.qc_error_category == "LATEX_COMPILE_ERROR"
    assert clsi_diag.level == "ERROR"


def test_record_qc_failure_and_finalize_qc_trace_verdict_scenarios() -> None:
    fake_client = _FakeLangfuseClient()
    tracer = AITracingService(enabled=False, content_mode="redacted")
    tracer.client = fake_client

    # Scenario A: PASS (clean grounded response)
    with tracer.trace(name="reading.chat.turn", session_id="thread-pass-1") as root_pass:
        verdict_pass = finalize_qc_trace_verdict(
            root_pass,
            stage_outcomes={
                "1. Load Memory (Short & Long Term)": {"status": "ok"},
                "2. Normalize & Understand Question": {"status": "ok"},
                "3. Retrieve Evidence": {"status": "ok"},
                "4. Generate Answer & Tools": {"status": "ok"},
                "5. Verify Quality & Save Memory": {"status": "ok"},
            },
            retrieval_count=4,
            citation_verified_ratio=1.0,
            memory_retained=True,
            tool_error_count=0,
            abstained_cleanly=False,
            answer_preview="Scaled Dot-Product Attention scales by 1/sqrt(d_k).",
        )
    assert verdict_pass["qc_verdict"] == "PASS"
    assert verdict_pass["level"] == "DEFAULT"
    assert verdict_pass["qc_passed"] == 1.0

    pass_raw = fake_client.spans[0]
    pass_scores = {s["name"]: s["value"] for s in pass_raw.scores}
    assert pass_scores["qc_passed"] == 1.0
    assert pass_scores["citation_verified_ratio"] == 1.0
    assert pass_scores["retrieval_chunk_count"] == 4.0
    assert pass_scores["tool_error_count"] == 0.0
    assert pass_scores["memory_retained_flag"] == 1.0
    assert pass_raw.updates[-1]["level"] == "DEFAULT"

    # Scenario B: WARN_DEGRADED (retrieval_count=0 non-abstained -> EMPTY_EVIDENCE_RETRIEVAL)
    with tracer.trace(name="graph.assistant.turn", session_id="thread-warn-1") as root_warn:
        verdict_warn = finalize_qc_trace_verdict(
            root_warn,
            stage_outcomes={
                "1. Load Memory (Short & Long Term)": {"status": "ok"},
                "2. Normalize & Understand Question": {"status": "ok"},
                "3. Retrieve Evidence": {"status": "warning"},
                "4. Generate Answer & Tools": {"status": "ok"},
                "5. Verify Quality & Save Memory": {"status": "ok"},
            },
            retrieval_count=0,
            citation_verified_ratio=None,
            memory_retained=True,
            tool_error_count=0,
            abstained_cleanly=False,
            answer_preview="General explanation without paper chunks.",
        )
    assert verdict_warn["qc_verdict"] == "WARN_DEGRADED"
    assert verdict_warn["qc_error_category"] == "EMPTY_EVIDENCE_RETRIEVAL"
    assert verdict_warn["qc_failed_stage"] == "3. Retrieve Evidence"
    assert verdict_warn["level"] == "WARNING"
    assert verdict_warn["qc_passed"] == 0.0

    warn_raw = fake_client.spans[1]
    assert warn_raw.updates[-1]["level"] == "WARNING"
    warn_scores = {s["name"]: s["value"] for s in warn_raw.scores}
    assert warn_scores["qc_passed"] == 0.0
    assert warn_scores["retrieval_chunk_count"] == 0.0

    # Scenario C: FAIL (citation_verified_ratio=0.0 -> CITATION_MISMATCH_OR_FABRICATED)
    with tracer.trace(name="notes.study.turn", session_id="thread-fail-1") as root_fail:
        verdict_fail = finalize_qc_trace_verdict(
            root_fail,
            stage_outcomes={
                "1. Load Memory (Short & Long Term)": {"status": "ok"},
                "2. Normalize & Understand Question": {"status": "ok"},
                "3. Retrieve Evidence": {"status": "ok"},
                "4. Generate Answer & Tools": {"status": "ok"},
                "5. Verify Quality & Save Memory": {"status": "error"},
            },
            retrieval_count=3,
            citation_verified_ratio=0.0,
            memory_retained=True,
            tool_error_count=0,
            abstained_cleanly=False,
            answer_preview="Claim with fabricated citation [Cite:bad-id].",
        )
    assert verdict_fail["qc_verdict"] == "FAIL"
    assert verdict_fail["qc_error_category"] == "CITATION_MISMATCH_OR_FABRICATED"
    assert verdict_fail["qc_failed_stage"] == "5. Verify Quality & Save Memory"
    assert verdict_fail["level"] == "ERROR"
    assert verdict_fail["qc_passed"] == 0.0

    fail_raw = fake_client.spans[2]
    assert fail_raw.updates[-1]["level"] == "ERROR"
    fail_scores = {s["name"]: s["value"] for s in fail_raw.scores}
    assert fail_scores["qc_passed"] == 0.0
    assert fail_scores["citation_verified_ratio"] == 0.0

    # Scenario D: record_qc_failure directly on child span scrubs secrets
    with tracer.trace(name="writing.coauthor.turn", session_id="thread-fail-2") as root_err:
        with root_err.span(name="4. Generate Answer & Tools") as stage4:
            diag = classify_ai_pipeline_error(
                openai.AuthenticationError(
                    "Invalid API key sk-test-secret999999999999999999",
                    response=_make_httpx_response(401),
                    body={"error": {"code": "invalid_api_key"}},
                ),
                stage="4. Generate Answer & Tools",
                component="llm.response.gpt-6-luna",
            )
            stage4.record_qc_failure(diag)

    stage4_raw = fake_client.spans[4]
    assert stage4_raw.updates[-1]["level"] == "ERROR"
    assert "sk-[REDACTED]" in str(stage4_raw.updates[-1]["status_message"])
    assert "sk-test-secret999999999999999999" not in str(stage4_raw.updates[-1]["status_message"])
    assert (
        stage4_raw.updates[-1]["metadata"]["qc_error_category"] == "AUTH_API_KEY_INVALID_OR_EXPIRED"
    )


def test_sanitize_payload_retains_qc_technical_keys_and_scrubs_secrets() -> None:
    expected_keys = {
        "qc_verdict",
        "qc_error_category",
        "qc_failed_stage",
        "qc_failure_location",
        "thread_id",
        "turn_number",
        "memory_mode",
    }
    assert expected_keys.issubset(ALLOWLISTED_TECHNICAL_KEYS)

    payload = {
        "qc_verdict": "FAIL",
        "qc_error_category": "AUTH_API_KEY_INVALID_OR_EXPIRED",
        "qc_failed_stage": "4. Generate Answer & Tools",
        "qc_failure_location": "4. Generate Answer & Tools -> llm.response.gpt-6-luna",
        "thread_id": "11111111-2222-3333-4444-555555555555",
        "turn_number": 7,
        "memory_mode": "short_and_long_term",
        "qc_human_diagnosis": (
            "Auth failed using sk-live-secretkey1234567890abcdef for user alice@uni.edu"
        ),
    }

    for mode in ("redacted", "full"):
        sanitized = sanitize_payload(payload, content_mode=mode)
        assert sanitized["qc_verdict"] == "FAIL"
        assert sanitized["qc_error_category"] == "AUTH_API_KEY_INVALID_OR_EXPIRED"
        assert sanitized["qc_failed_stage"] == "4. Generate Answer & Tools"
        assert (
            sanitized["qc_failure_location"]
            == "4. Generate Answer & Tools -> llm.response.gpt-6-luna"
        )
        assert sanitized["thread_id"] == "11111111-2222-3333-4444-555555555555"
        assert sanitized["turn_number"] == 7
        assert sanitized["memory_mode"] == "short_and_long_term"
        assert "sk-live-secretkey1234567890abcdef" not in sanitized["qc_human_diagnosis"]
        assert "sk-[REDACTED]" in sanitized["qc_human_diagnosis"]

    redacted = sanitize_payload(payload, content_mode="redacted")
    assert "[REDACTED_EMAIL]" in redacted["qc_human_diagnosis"]


def test_finalize_qc_trace_verdict_preserves_warn_and_degraded_with_explicit_category() -> None:
    fake_client = _FakeLangfuseClient()
    tracer = AITracingService(enabled=False, content_mode="redacted")
    tracer.client = fake_client

    with tracer.trace(name="reading.chat.turn", session_id="thread-warn-explicit") as root_warn:
        summary_warn = finalize_qc_trace_verdict(
            root_warn,
            stage_outcomes={
                "1. Load Memory (Short & Long Term)": {"status": "ok"},
                "3. Retrieve Evidence": {
                    "status": "warn",
                    "qc_error_category": "EMPTY_EVIDENCE_RETRIEVAL",
                },
            },
            retrieval_count=0,
            abstained_cleanly=False,
        )
    assert summary_warn["qc_verdict"] == "WARN_DEGRADED"
    assert summary_warn["level"] == "WARNING"
    assert summary_warn["qc_error_category"] == "EMPTY_EVIDENCE_RETRIEVAL"
    assert summary_warn["qc_failed_stage"] == "3. Retrieve Evidence"

    with tracer.trace(
        name="graph.assistant.turn", session_id="thread-degraded-explicit"
    ) as root_deg:
        summary_deg = finalize_qc_trace_verdict(
            root_deg,
            stage_outcomes={
                "1. Load Memory (Short & Long Term)": {"status": "ok"},
                "4. Generate Answer & Tools": {
                    "status": "degraded",
                    "qc_error_category": "RATE_LIMIT_TRANSIENT",
                },
            },
            retrieval_count=2,
            citation_verified_ratio=1.0,
        )
    assert summary_deg["qc_verdict"] == "WARN_DEGRADED"
    assert summary_deg["level"] == "WARNING"
    assert summary_deg["qc_error_category"] == "RATE_LIMIT_TRANSIENT"
    assert summary_deg["qc_failed_stage"] == "4. Generate Answer & Tools"


def test_finalize_qc_trace_verdict_serializes_qc_error_diagnosis_in_stage_outcomes() -> None:
    fake_client = _FakeLangfuseClient()
    tracer = AITracingService(enabled=False, content_mode="redacted")
    tracer.client = fake_client

    direct_diag = classify_ai_pipeline_error(
        openai.APITimeoutError(
            request=httpx.Request("POST", "https://api.openai.com/v1/responses")
        ),
        stage="2. Normalize & Understand Question",
        component="llm.query_rewrite",
    )
    nested_diag = classify_ai_pipeline_error(
        RuntimeError("CLSI pdflatex exited with code 1"),
        stage="4. Generate Answer & Tools",
        component="tool.compile_latex",
    )

    with tracer.trace(name="writing.coauthor.turn", session_id="thread-diag-json") as root_span:
        summary = finalize_qc_trace_verdict(
            root_span,
            stage_outcomes={
                "2. Normalize & Understand Question": direct_diag,
                "4. Generate Answer & Tools": {"status": "error", "diagnosis": nested_diag},
            },
            retrieval_count=1,
        )

    serialized = json.dumps(summary)
    assert "UPSTREAM_TIMEOUT_OR_NETWORK" in serialized
    assert "LATEX_COMPILE_ERROR" in serialized
    assert isinstance(summary["stage_outcomes"]["2. Normalize & Understand Question"], dict)
    assert isinstance(summary["stage_outcomes"]["4. Generate Answer & Tools"]["diagnosis"], dict)
    raw_output = fake_client.spans[0].updates[-1]["output"]
    assert isinstance(raw_output["stage_outcomes"]["2. Normalize & Understand Question"], dict)
    assert isinstance(raw_output["stage_outcomes"]["4. Generate Answer & Tools"]["diagnosis"], dict)
