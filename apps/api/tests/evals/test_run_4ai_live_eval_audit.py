"""Tier-1 unit tests for run_4ai_live_eval.py Langfuse V2 QC auditor, LLM Judge, and report rendering."""

from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from api.services.ai_tracing_service import (
    QC_STAGE_1_LOAD_MEMORY,
    QC_STAGE_2_NORMALIZE_QUESTION,
    QC_STAGE_3_RETRIEVE_EVIDENCE,
    QC_STAGE_4_GENERATE_ANSWER,
    QC_STAGE_5_VERIFY_AND_SAVE,
)

APPS_API_DIR = Path(__file__).resolve().parents[2]
if str(APPS_API_DIR) not in sys.path:
    sys.path.insert(0, str(APPS_API_DIR))


def _make_valid_5_stage_observations(
    *,
    trace_id: str = "trace-eval-001",
    session_id: str = "sess-eval-001",
    root_name: str = "reading.chat.turn",
    memory_mode: str = "short_and_long_term",
    long_term_digest_used: bool = True,
    qc_verdict: str = "PASS",
    root_level: str = "DEFAULT",
    stage4_level: str = "DEFAULT",
    tool_error_count: int = 0,
    qc_error_category: str | None = None,
    qc_failed_stage: str | None = None,
    extra_spans: list[dict[str, object]] | None = None,
) -> list[dict[str, object]]:
    """Build realistic Langfuse /api/public/v2/observations payload for tests."""
    root_id = "obs-root-001"
    root_output = {
        "qc_verdict": qc_verdict,
        "qc_passed": 1.0 if qc_verdict == "PASS" else 0.0,
        "qc_failed_stage": qc_failed_stage,
        "qc_error_category": qc_error_category,
        "retrieval_chunk_count": 4,
        "tool_error_count": tool_error_count,
        "memory_retained": True,
    }
    obs: list[dict[str, object]] = [
        {
            "id": root_id,
            "traceId": trace_id,
            "parentObservationId": None,
            "isRootObservation": True,
            "type": "CHAIN",
            "name": root_name,
            "level": root_level,
            "sessionId": session_id,
            "startTime": "2026-11-28T04:00:00.000Z",
            "endTime": "2026-11-28T04:00:03.200Z",
            "input": json.dumps("What does FlashAttention do?"),
            "output": json.dumps(root_output),
            "metadata": {
                "session_id": session_id,
                "qc_verdict": qc_verdict,
                "tool_error_count": tool_error_count,
            },
        },
        {
            "id": "obs-s1",
            "traceId": trace_id,
            "parentObservationId": root_id,
            "isRootObservation": False,
            "type": "SPAN",
            "name": QC_STAGE_1_LOAD_MEMORY,
            "level": "DEFAULT",
            "sessionId": session_id,
            "startTime": "2026-11-28T04:00:00.010Z",
            "endTime": "2026-11-28T04:00:00.080Z",
            "input": json.dumps({"thread_id": session_id}),
            "output": json.dumps(
                {
                    "memory_mode": memory_mode,
                    "short_term_turns": 4,
                    "long_term_digest_used": long_term_digest_used,
                }
            ),
            "metadata": {"memory_mode": memory_mode, "session_id": session_id},
        },
        {
            "id": "obs-s2",
            "traceId": trace_id,
            "parentObservationId": root_id,
            "isRootObservation": False,
            "type": "SPAN",
            "name": QC_STAGE_2_NORMALIZE_QUESTION,
            "level": "DEFAULT",
            "sessionId": session_id,
            "startTime": "2026-11-28T04:00:00.085Z",
            "endTime": "2026-11-28T04:00:00.350Z",
            "input": json.dumps({"question": "What does FlashAttention do?"}),
            "output": json.dumps({"condensed_query": "FlashAttention SRAM tiling"}),
            "metadata": {"session_id": session_id},
        },
        {
            "id": "obs-s3",
            "traceId": trace_id,
            "parentObservationId": root_id,
            "isRootObservation": False,
            "type": "RETRIEVER",
            "name": QC_STAGE_3_RETRIEVE_EVIDENCE,
            "level": "DEFAULT",
            "sessionId": session_id,
            "startTime": "2026-11-28T04:00:00.360Z",
            "endTime": "2026-11-28T04:00:00.720Z",
            "input": json.dumps({"query": "FlashAttention SRAM tiling"}),
            "output": json.dumps({"chunks_count": 4}),
            "metadata": {"session_id": session_id},
        },
        {
            "id": "obs-s4",
            "traceId": trace_id,
            "parentObservationId": root_id,
            "isRootObservation": False,
            "type": "SPAN",
            "name": QC_STAGE_4_GENERATE_ANSWER,
            "level": stage4_level,
            "sessionId": session_id,
            "startTime": "2026-11-28T04:00:00.730Z",
            "endTime": "2026-11-28T04:00:02.950Z",
            "input": json.dumps({"model": "gpt-6-luna"}),
            "output": json.dumps({"answer_chars": 420}),
            "metadata": {"session_id": session_id},
        },
        {
            "id": "obs-s5",
            "traceId": trace_id,
            "parentObservationId": root_id,
            "isRootObservation": False,
            "type": "SPAN",
            "name": QC_STAGE_5_VERIFY_AND_SAVE,
            "level": "DEFAULT",
            "sessionId": session_id,
            "startTime": "2026-11-28T04:00:02.960Z",
            "endTime": "2026-11-28T04:00:03.180Z",
            "input": json.dumps({"thread_id": session_id}),
            "output": json.dumps({"persisted": True, "memory_retained": True}),
            "metadata": {"session_id": session_id},
        },
    ]
    if extra_spans:
        obs.extend(extra_spans)
    return obs


def test_audit_observations_v2_passes_valid_5_stage_trace() -> None:
    from scripts.run_4ai_live_eval import audit_observations_v2

    obs = _make_valid_5_stage_observations(
        trace_id="trace-ok-01",
        session_id="sess-ok-01",
        memory_mode="short_and_long_term",
        long_term_digest_used=True,
    )
    res = audit_observations_v2(
        obs,
        trace_id="trace-ok-01",
        session_id="sess-ok-01",
        expected_memory_mode="short_and_long_term",
        expected_long_term_digest_used=True,
        expected_qc_verdict="PASS",
    )
    assert res.passed is True
    assert res.errors == []
    assert res.session_id_matched is True
    assert res.memory_mode_observed == "short_and_long_term"
    assert res.long_term_digest_used_observed is True
    assert res.missing_stages == []
    assert res.legacy_or_phantom_spans == []
    assert res.empty_theater_spans == []
    assert res.qc_verdict == "PASS"


def test_audit_observations_v2_fails_turn7_missing_long_term_digest_used() -> None:
    from scripts.run_4ai_live_eval import audit_observations_v2

    obs = _make_valid_5_stage_observations(
        trace_id="trace-t7-fail",
        session_id="sess-t7",
        memory_mode="short_term_only",
        long_term_digest_used=False,
    )
    res = audit_observations_v2(
        obs,
        trace_id="trace-t7-fail",
        session_id="sess-t7",
        expected_memory_mode="short_and_long_term",
        expected_long_term_digest_used=True,
    )
    assert res.passed is False
    assert any("long_term_digest_used" in err or "memory_mode" in err for err in res.errors)


def test_audit_observations_v2_fails_on_legacy_admit_turn_and_empty_theater_span() -> None:
    from scripts.run_4ai_live_eval import audit_observations_v2

    obs = _make_valid_5_stage_observations(
        extra_spans=[
            {
                "id": "obs-legacy",
                "traceId": "trace-eval-001",
                "parentObservationId": "obs-root-001",
                "type": "SPAN",
                "name": "admit_turn",
                "level": "DEFAULT",
                "sessionId": "sess-eval-001",
                "startTime": "2026-11-28T04:00:00.005Z",
                "endTime": "2026-11-28T04:00:00.005Z",
                "input": None,
                "output": None,
                "metadata": {},
            }
        ]
    )
    # Also make Stage 2 a 0ms empty theater span
    for item in obs:
        if item["name"] == QC_STAGE_2_NORMALIZE_QUESTION:
            item["startTime"] = "2026-11-28T04:00:00.100Z"
            item["endTime"] = "2026-11-28T04:00:00.100Z"
            item["input"] = None
            item["output"] = None

    res = audit_observations_v2(
        obs,
        trace_id="trace-eval-001",
        session_id="sess-eval-001",
    )
    assert res.passed is False
    assert "admit_turn" in res.legacy_or_phantom_spans
    assert QC_STAGE_2_NORMALIZE_QUESTION in res.empty_theater_spans


def test_audit_observations_v2_fails_when_qc_verdict_disagrees_with_error_flags() -> None:
    from scripts.run_4ai_live_eval import audit_observations_v2

    obs = _make_valid_5_stage_observations(
        qc_verdict="PASS",
        stage4_level="ERROR",
        tool_error_count=2,
    )
    res = audit_observations_v2(
        obs,
        trace_id="trace-eval-001",
        session_id="sess-eval-001",
    )
    assert res.passed is False
    assert any("qc_verdict" in err.lower() or "contradict" in err.lower() for err in res.errors)


def test_audit_observations_v2_fails_on_session_id_mismatch() -> None:
    from scripts.run_4ai_live_eval import audit_observations_v2

    obs = _make_valid_5_stage_observations(session_id="wrong-session-999")
    res = audit_observations_v2(
        obs,
        trace_id="trace-eval-001",
        session_id="expected-session-123",
    )
    assert res.passed is False
    assert res.session_id_matched is False
    assert any("session_id" in err for err in res.errors)


def test_audit_langfuse_trace_v2_retries_then_succeeds_via_http_mock() -> None:
    from scripts.run_4ai_live_eval import audit_langfuse_trace_v2

    obs = _make_valid_5_stage_observations(trace_id="trace-retry-1", session_id="sess-retry-1")
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        assert "/api/public/v2/observations" in str(request.url)
        assert request.url.params.get("traceId") == "trace-retry-1"
        assert "Basic " in request.headers.get("authorization", "")
        attempts["count"] += 1
        if attempts["count"] == 1:
            return httpx.Response(200, json={"data": []})
        return httpx.Response(200, json={"data": obs})

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport) as client:
        res = audit_langfuse_trace_v2(
            trace_id="trace-retry-1",
            session_id="sess-retry-1",
            expected_memory_mode="short_and_long_term",
            expected_long_term_digest_used=True,
            max_retries=3,
            retry_delay_seconds=0.0,
            http_client=client,
            langfuse_host="https://example.langfuse.local",
            public_key="pk-test",
            secret_key="sk-test",
        )
    assert attempts["count"] == 2
    assert res.passed is True


def test_audit_langfuse_trace_v2_waits_for_all_5_stages_when_root_arrives_first() -> None:
    from scripts.run_4ai_live_eval import audit_langfuse_trace_v2

    obs = _make_valid_5_stage_observations(trace_id="trace-partial-1", session_id="sess-partial-1")
    root_only = [obs[0]]
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] == 1:
            return httpx.Response(200, json={"data": root_only})
        return httpx.Response(200, json={"data": obs})

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport) as client:
        res = audit_langfuse_trace_v2(
            trace_id="trace-partial-1",
            session_id="sess-partial-1",
            expected_memory_mode="short_and_long_term",
            expected_long_term_digest_used=True,
            max_retries=5,
            retry_delay_seconds=0.0,
            http_client=client,
            langfuse_host="https://example.langfuse.local",
            public_key="pk-test",
            secret_key="sk-test",
        )
    assert attempts["count"] == 2
    assert res.passed is True
    assert res.observations_count == 6


@pytest.mark.asyncio
async def test_evaluate_with_llm_judge_parses_structured_output_and_records_scores() -> None:
    from evals.dataset_loader import GoldenEvalCase
    from scripts.run_4ai_live_eval import evaluate_with_llm_judge

    case = GoldenEvalCase(
        id="READ-1P-01",
        suite="reading",
        workspace="reading",
        category="1p_single_paper",
        title="Transformer WMT14 BLEU",
        model="gpt-6-luna",
        arxiv_ids=["1706.03762"],
        paper_titles=["Attention Is All You Need"],
        prompt="What BLEU score does Transformer achieve on WMT14 EN-DE?",
        expected_facts=["28.4 BLEU on WMT 2014 English-to-German"],
        forbidden_claims=["41.8 BLEU on English-to-German"],
        human_qc_criteria="Check exact 28.4 BLEU.",
    )

    judge_json = json.dumps(
        {
            "faithfulness": 0.95,
            "answer_relevance": 0.98,
            "memory_retention": None,
            "verdict": "PASS",
            "missing_facts": [],
            "violated_forbidden_claims": [],
            "rationale": "Exact 28.4 BLEU grounded with citation.",
        }
    )
    mock_resp = MagicMock()
    mock_resp.output_text = judge_json

    mock_client = MagicMock()
    mock_client.responses = MagicMock()
    mock_client.responses.create = AsyncMock(return_value=mock_resp)

    mock_tracing = MagicMock()
    mock_tracing.record_online_scores = MagicMock()

    verdict = await evaluate_with_llm_judge(
        case=case,
        answer="Transformer achieves 28.4 BLEU on WMT 2014 English-to-German [Cite:1].",
        retrieved_evidence="[1] Transformer (big) achieved 28.4 BLEU on WMT 2014 EN-DE.",
        trace_id="trace-judge-1",
        session_id="sess-judge-1",
        judge_client=mock_client,
        ai_tracing=mock_tracing,
    )
    assert verdict.verdict == "PASS"
    assert verdict.faithfulness == pytest.approx(0.95)
    assert verdict.answer_relevance == pytest.approx(0.98)
    mock_client.responses.create.assert_awaited_once()
    call_kwargs = mock_client.responses.create.call_args.kwargs
    assert call_kwargs["model"] == "gpt-6-luna"
    mock_tracing.record_online_scores.assert_called_once()
    scores_arg = mock_tracing.record_online_scores.call_args.args[0]
    assert scores_arg["judge_faithfulness"] == pytest.approx(0.95)
    assert scores_arg["judge_answer_relevance"] == pytest.approx(0.98)


def test_render_eval_report_markdown_has_no_file_urls_and_no_smoothed_failures() -> None:
    from scripts.run_4ai_live_eval import (
        CaseEvalResult,
        EvalRunReport,
        LLMJudgeResult,
        render_eval_report_markdown,
    )

    report = EvalRunReport(
        run_timestamp="2026-11-28T04:30:00Z",
        user_email="dev@verischolar.edu.vn",
        suite="all",
        total_checkpoints=2,
        passed_count=1,
        warn_count=0,
        failed_count=1,
        results=[
            CaseEvalResult(
                case_id="READ-1P-01",
                suite="reading",
                workspace="reading",
                title="Transformer BLEU",
                model="gpt-6-luna",
                status="PASS",
                judge=LLMJudgeResult(
                    faithfulness=1.0,
                    answer_relevance=1.0,
                    memory_retention=None,
                    verdict="PASS",
                    rationale="Grounded.",
                ),
            ),
            CaseEvalResult(
                case_id="GRAPH-NEEDLE-100P-01",
                suite="graph",
                workspace="graph",
                title="FlashAttention-2 225 TFLOPs/s",
                model="gpt-6-luna",
                status="FAIL",
                failure_reason="Missing 225 TFLOPs/s metric in answer",
            ),
        ],
    )
    md = render_eval_report_markdown(report)
    assert "file:///" not in md
    assert "](file://" not in md
    assert "GRAPH-NEEDLE-100P-01" in md
    assert "FAIL" in md
    assert "Missing 225 TFLOPs/s metric in answer" in md


def test_run_4ai_live_eval_timeout_constants_and_reading_snippet_fallback() -> None:
    from scripts.run_4ai_live_eval import (
        JUDGE_TIMEOUT_SECONDS,
        TURN_TIMEOUT_SECONDS,
        _parse_sse_chunk,
    )

    assert TURN_TIMEOUT_SECONDS >= 60.0
    assert JUDGE_TIMEOUT_SECONDS >= 30.0
    events = _parse_sse_chunk(
        'event: citations\ndata: {"citations": [{"citation_id": "cit_1", "snippet": "28.4 BLEU"}]}\n\n'
    )
    assert events == [
        ("citations", {"citations": [{"citation_id": "cit_1", "snippet": "28.4 BLEU"}]})
    ]


@pytest.mark.asyncio
async def test_restore_note_states_uses_explicit_update_without_orm_mutation() -> None:
    from scripts.run_4ai_live_eval import _restore_note_states

    note_id = uuid.uuid4()
    orig_doc_id = uuid.uuid4()
    mock_db = MagicMock()
    mock_db.execute = AsyncMock()
    mock_db.commit = AsyncMock()
    mock_db.rollback = AsyncMock()

    await _restore_note_states(mock_db, [(note_id, False, orig_doc_id)])

    mock_db.execute.assert_awaited_once()
    stmt = mock_db.execute.call_args.args[0]
    compiled = stmt.compile()
    assert compiled.isupdate is True
    assert compiled.params["is_source_detached"] is False
    assert compiled.params["document_id"] == orig_doc_id
    assert note_id in compiled.params.values()
    mock_db.commit.assert_awaited_once()
    mock_db.rollback.assert_not_called()

    # Rollback guard if commit raises
    failing_db = MagicMock()
    failing_db.execute = AsyncMock()
    failing_db.commit = AsyncMock(side_effect=RuntimeError("db gone"))
    failing_db.rollback = AsyncMock()
    await _restore_note_states(failing_db, [(note_id, True, None)])
    failing_db.rollback.assert_awaited_once()


def test_audit_langfuse_trace_v2_respects_retry_after_and_exponential_backoff_on_429() -> None:
    from scripts.run_4ai_live_eval import audit_langfuse_trace_v2

    obs = _make_valid_5_stage_observations(trace_id="trace-429-1", session_id="sess-429-1")
    attempts = {"count": 0}
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] == 1:
            return httpx.Response(429, headers={"Retry-After": "4"}, text="rate limited")
        if attempts["count"] == 2:
            return httpx.Response(429, text="rate limited without header")
        if attempts["count"] == 3:
            return httpx.Response(429, text="still rate limited")
        return httpx.Response(200, json={"data": obs})

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport) as client:
        res = audit_langfuse_trace_v2(
            trace_id="trace-429-1",
            session_id="sess-429-1",
            expected_memory_mode="short_and_long_term",
            expected_long_term_digest_used=True,
            max_retries=5,
            retry_delay_seconds=2.0,
            sleep_fn=sleeps.append,
            http_client=client,
            langfuse_host="https://example.langfuse.local",
            public_key="pk-test",
            secret_key="sk-test",
        )

    assert res.passed is True
    assert attempts["count"] == 4
    assert sleeps[0] == pytest.approx(4.0)
    # Exponential backoff without Retry-After starts >= 5.0s and grows across attempts
    assert sleeps[1] >= 5.0
    assert sleeps[2] > sleeps[1]


def test_audit_langfuse_trace_v2_enforces_min_interval_across_polls() -> None:
    from scripts.run_4ai_live_eval import (
        LANGFUSE_AUDIT_MIN_INTERVAL_SECONDS,
        audit_langfuse_trace_v2,
    )

    assert LANGFUSE_AUDIT_MIN_INTERVAL_SECONDS >= 2.2
    obs = _make_valid_5_stage_observations(trace_id="trace-poll-pace", session_id="sess-poll-pace")
    attempts = {"count": 0}
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] == 1:
            return httpx.Response(200, json={"data": []})
        return httpx.Response(200, json={"data": obs})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        res = audit_langfuse_trace_v2(
            trace_id="trace-poll-pace",
            session_id="sess-poll-pace",
            expected_memory_mode="short_and_long_term",
            expected_long_term_digest_used=True,
            max_retries=4,
            retry_delay_seconds=0.5,
            min_request_interval_seconds=2.2,
            sleep_fn=sleeps.append,
            http_client=client,
            langfuse_host="https://example.langfuse.local",
            public_key="pk-test",
            secret_key="sk-test",
        )

    assert res.passed is True
    assert attempts["count"] == 2
    assert sum(sleeps) >= 2.2


@pytest.mark.asyncio
async def test_evaluate_with_llm_judge_closes_own_async_client(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from evals.dataset_loader import GoldenEvalCase
    from scripts.run_4ai_live_eval import evaluate_with_llm_judge

    mock_resp = MagicMock()
    mock_resp.output_text = json.dumps(
        {
            "faithfulness": 1.0,
            "answer_relevance": 1.0,
            "memory_retention": None,
            "verdict": "PASS",
            "missing_facts": [],
            "violated_forbidden_claims": [],
            "rationale": "Grounded.",
        }
    )
    own_client = MagicMock()
    own_client.responses = MagicMock()
    own_client.responses.create = AsyncMock(return_value=mock_resp)
    own_client.close = AsyncMock()
    monkeypatch.setattr(
        "scripts.run_4ai_live_eval.create_async_openai_client",
        MagicMock(return_value=own_client),
    )

    case = GoldenEvalCase(
        id="READ-CLOSE-01",
        suite="reading",
        workspace="reading",
        category="1p_single_paper",
        title="Close test",
        model="gpt-6-luna",
        prompt="Test prompt",
        expected_facts=["fact"],
        human_qc_criteria="Check close.",
    )
    res = await evaluate_with_llm_judge(
        case=case,
        answer="fact",
        retrieved_evidence="fact",
    )
    assert res.verdict == "PASS"
    own_client.close.assert_awaited_once()


def test_audit_pending_traces_paces_burst_requests() -> None:
    from scripts.run_4ai_live_eval import CaseEvalResult, audit_pending_traces_v2

    obs_1 = _make_valid_5_stage_observations(trace_id="trace-p1", session_id="sess-p1")
    obs_2 = _make_valid_5_stage_observations(trace_id="trace-p2", session_id="sess-p2")
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        tid = request.url.params.get("traceId")
        data = obs_1 if tid == "trace-p1" else obs_2
        return httpx.Response(200, json={"data": data})

    results = [
        CaseEvalResult(
            case_id="C1",
            suite="graph",
            workspace="graph",
            title="Case 1",
            model="gpt-6-luna",
            status="PASS",
            trace_id="trace-p1",
            session_id="sess-p1",
        ),
        CaseEvalResult(
            case_id="C2",
            suite="graph",
            workspace="graph",
            title="Case 2",
            model="gpt-6-luna",
            status="PASS",
            trace_id="trace-p2",
            session_id="sess-p2",
        ),
    ]
    pending = [
        (
            0,
            {
                "trace_id": "trace-p1",
                "session_id": "sess-p1",
                "expected_memory_mode": "short_and_long_term",
                "expected_long_term_digest_used": True,
                "expected_qc_verdict": "PASS",
            },
        ),
        (
            1,
            {
                "trace_id": "trace-p2",
                "session_id": "sess-p2",
                "expected_memory_mode": "short_and_long_term",
                "expected_long_term_digest_used": True,
                "expected_qc_verdict": "PASS",
            },
        ),
    ]

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        audit_pending_traces_v2(
            results=results,
            pending_audits=pending,
            http_client=client,
            min_interval_seconds=2.0,
            sleep_fn=sleeps.append,
            langfuse_host="https://example.langfuse.local",
            public_key="pk-test",
            secret_key="sk-test",
        )

    assert all(r.langfuse_audit is not None and r.langfuse_audit.passed for r in results)
    assert len(sleeps) == 1
    assert sleeps[0] > 0.0


def test_resolve_graph_scoped_folder_id_fails_loudly_on_missing_folder() -> None:
    from evals.dataset_loader import GoldenEvalCase
    from scripts.run_4ai_live_eval import _resolve_graph_scoped_folder_id

    lookup = MagicMock()
    lookup.resolve_folder_id.return_value = None

    iso_case = GoldenEvalCase(
        id="GRAPH-ISO-01",
        suite="graph",
        workspace="graph",
        category="folder_isolation",
        title="Folder isolation check",
        model="gpt-6-luna",
        folder_name="01_Attention_Scaling_And_Transformers",
        prompt="Summarize folder entities.",
        expected_facts=["Attention"],
        forbidden_claims=[],
        human_qc_criteria="Strict folder scope.",
    )
    folder_id, err = _resolve_graph_scoped_folder_id(lookup, iso_case)
    assert folder_id is None
    assert err is not None
    assert "01_Attention_Scaling_And_Transformers" in err

    resolved_uuid = uuid.uuid4()
    lookup.resolve_folder_id.return_value = resolved_uuid
    folder_id_ok, err_ok = _resolve_graph_scoped_folder_id(lookup, iso_case)
    assert folder_id_ok == resolved_uuid
    assert err_ok is None

    unscoped_case = GoldenEvalCase(
        id="GRAPH-NEEDLE-100P-01",
        suite="graph",
        workspace="graph",
        category="100p_needle",
        title="Needle check",
        model="gpt-6-luna",
        prompt="Find needle.",
        expected_facts=["FlashAttention-2"],
        forbidden_claims=[],
        human_qc_criteria="Cross-corpus needle.",
    )
    folder_id_none, err_none = _resolve_graph_scoped_folder_id(lookup, unscoped_case)
    assert folder_id_none is None
    assert err_none is None
