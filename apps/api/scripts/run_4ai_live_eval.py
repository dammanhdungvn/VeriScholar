#!/usr/bin/env python3
"""Honest Tier-2 Live 4-AI Evaluation Runner, Reference-Grounded LLM Judge & Langfuse V2 QC Auditor.

Usage:
    uv run python apps/api/scripts/run_4ai_live_eval.py \
        --email dungdam.gg15@gmail.com \
        --suite all \
        --save-review-artifacts \
        --verify-langfuse
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import re
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal
from uuid import UUID, uuid4

import httpx
import openai
import structlog
from pydantic import BaseModel, Field

REPO_ROOT = Path(__file__).resolve().parents[3]
APPS_API_DIR = REPO_ROOT / "apps" / "api"
API_SRC = APPS_API_DIR / "src"
CORE_SRC = REPO_ROOT / "packages" / "core" / "src"
for path_entry in (REPO_ROOT, APPS_API_DIR, API_SRC, CORE_SRC):
    if str(path_entry) not in sys.path:
        sys.path.insert(0, str(path_entry))

from api.core.config import settings  # noqa: E402
from api.db.models.chunk import DocumentChunkModel  # noqa: E402
from api.db.models.document import DocumentModel  # noqa: E402
from api.db.models.draft import DraftModel  # noqa: E402
from api.db.models.folder import FolderModel  # noqa: E402
from api.db.models.note import ResearchNoteModel  # noqa: E402
from api.db.models.session import (  # noqa: E402
    ResearchSessionModel,
    SessionDocumentModel,
    SessionThreadModel,
)
from api.db.models.study import StudyLessonModel  # noqa: E402
from api.db.models.user import UserModel  # noqa: E402
from api.db.session import AsyncSessionLocal  # noqa: E402
from api.deps import get_embedding_service  # noqa: E402
from api.schemas.draft import CreateDraftAssetRequest  # noqa: E402
from api.schemas.session import SessionChatMessageRequest  # noqa: E402
from api.schemas.study import StudyChatStreamRequest, SynthesisConfigRequest  # noqa: E402
from api.services.ai_tracing_service import (  # noqa: E402
    QC_STAGE_1_LOAD_MEMORY,
    QC_STAGE_2_NORMALIZE_QUESTION,
    QC_STAGE_3_RETRIEVE_EVIDENCE,
    QC_STAGE_4_GENERATE_ANSWER,
    QC_STAGE_5_VERIFY_AND_SAVE,
    AITracingService,
    classify_ai_pipeline_error,
    finalize_qc_trace_verdict,
    get_active_request_trace_id,
    get_ai_tracing_service,
    reset_request_tracing_context,
    set_request_tracing_context,
)
from api.services.draft_service import DraftService  # noqa: E402
from api.services.graph_rag_service import GraphRAGService  # noqa: E402
from api.services.openai_client_factory import create_async_openai_client  # noqa: E402
from api.services.session_chat_service import SessionChatService  # noqa: E402
from api.services.study_assistant_service import StudyAssistantService  # noqa: E402
from api.v1.endpoints.library import GraphChatStreamRequest, stream_graph_chat  # noqa: E402
from evals.dataset_loader import (  # noqa: E402
    ALLOWED_GPT6_MODELS,
    GoldenEvalCase,
    GoldenMemoryTurnCheckpoint,
    GoldenMultiTurnChain,
    load_golden_suites,
)
from sqlalchemy import delete, select, update  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

logger = structlog.get_logger("scripts.run_4ai_live_eval")

DEFAULT_USER_EMAIL = "dungdam.gg15@gmail.com"
REPORTS_DIR = APPS_API_DIR / "evals" / "reports"

CANONICAL_QC_STAGES: tuple[str, ...] = (
    QC_STAGE_1_LOAD_MEMORY,
    QC_STAGE_2_NORMALIZE_QUESTION,
    QC_STAGE_3_RETRIEVE_EVIDENCE,
    QC_STAGE_4_GENERATE_ANSWER,
    QC_STAGE_5_VERIFY_AND_SAVE,
)

CANONICAL_ROOT_NAMES: frozenset[str] = frozenset(
    {
        "reading.chat.turn",
        "notes.study.turn",
        "graph.assistant.turn",
        "writing.coauthor.turn",
    }
)

LEGACY_PHANTOM_SPAN_NAMES: frozenset[str] = frozenset(
    {
        "admit_turn",
        "admit",
        "phantom_span",
    }
)


class LangfuseAuditResult(BaseModel):
    """Structured audit verdict for a Langfuse trace fetched via v2 observations API."""

    trace_id: str
    session_id: str
    passed: bool
    observations_count: int = 0
    root_name: str | None = None
    qc_verdict: str | None = None
    qc_error_category: str | None = None
    qc_failed_stage: str | None = None
    stages_present: list[str] = Field(default_factory=list)
    missing_stages: list[str] = Field(default_factory=list)
    memory_mode_observed: str | None = None
    long_term_digest_used_observed: bool | None = None
    legacy_or_phantom_spans: list[str] = Field(default_factory=list)
    empty_theater_spans: list[str] = Field(default_factory=list)
    session_id_matched: bool = False
    errors: list[str] = Field(default_factory=list)


class LLMJudgeResult(BaseModel):
    """Unbiased reference-grounded RAGAS-style evaluation verdict."""

    faithfulness: float = Field(ge=0.0, le=1.0)
    answer_relevance: float = Field(ge=0.0, le=1.0)
    memory_retention: float | None = Field(default=None, ge=0.0, le=1.0)
    verdict: Literal["PASS", "WARN", "FAIL"]
    missing_facts: list[str] = Field(default_factory=list)
    violated_forbidden_claims: list[str] = Field(default_factory=list)
    rationale: str


class CaseEvalResult(BaseModel):
    """Full Tier-2 execution record for one golden case or memory checkpoint."""

    case_id: str
    suite: str
    workspace: str
    title: str
    model: str
    status: Literal["PASS", "WARN", "FAIL"]
    turn_number: int | None = None
    session_id: str | None = None
    trace_id: str | None = None
    latency_ms: float | None = None
    retrieval_count: int = 0
    answer_preview: str = ""
    judge: LLMJudgeResult | None = None
    langfuse_audit: LangfuseAuditResult | None = None
    failure_reason: str | None = None
    extra: dict[str, Any] = Field(default_factory=dict)


class EvalRunReport(BaseModel):
    """Aggregated Tier-2 evaluation scorecard written to MD + JSON."""

    run_timestamp: str
    user_email: str
    suite: str
    total_checkpoints: int
    passed_count: int
    warn_count: int
    failed_count: int
    results: list[CaseEvalResult] = Field(default_factory=list)


def parse_langfuse_io_payload(raw: Any) -> Any:
    """Parse JSON-encoded string IO payloads returned by Langfuse v2 observations API."""
    if raw is None:
        return None
    if isinstance(raw, str):
        stripped = raw.strip()
        if not stripped:
            return ""
        if stripped[0] in ("{", "[", '"'):
            try:
                return json.loads(stripped)
            except Exception:
                return raw
        return raw
    return raw


def _is_empty_io(val: Any) -> bool:
    if val is None:
        return True
    if isinstance(val, str):
        return not val.strip()
    if isinstance(val, (dict, list, tuple, set)):
        return len(val) == 0
    return False


def _parse_iso_ts_ms(ts: Any) -> float | None:
    if not isinstance(ts, str) or not ts.strip():
        return None
    try:
        dt = datetime.fromisoformat(ts.strip().replace("Z", "+00:00"))
        return dt.timestamp() * 1000.0
    except Exception:
        return None


def audit_observations_v2(
    observations: list[dict[str, Any]],
    *,
    trace_id: str,
    session_id: str,
    expected_memory_mode: str | None = None,
    expected_long_term_digest_used: bool | None = None,
    expected_qc_verdict: str | None = None,
    expected_qc_error_category: str | None = None,
    expected_root_name: str | None = None,
) -> LangfuseAuditResult:
    """Audit raw Langfuse /api/public/v2/observations records deterministically."""
    if not observations:
        return LangfuseAuditResult(
            trace_id=trace_id,
            session_id=session_id,
            passed=False,
            observations_count=0,
            errors=["No observations returned for trace from Langfuse v2 API."],
        )

    errors: list[str] = []

    # Prefer canonical assistant turn root (e.g. reading.chat.turn) before falling
    # back to isRootObservation so Langfuse.run_experiment outer wrappers never mask it.
    root_obs: dict[str, Any] | None = None
    if expected_root_name:
        for obs in observations:
            if obs.get("name") == expected_root_name:
                root_obs = obs
                break
    if root_obs is None:
        for obs in observations:
            if obs.get("name") in CANONICAL_ROOT_NAMES:
                root_obs = obs
                break
    if root_obs is None:
        for obs in observations:
            if obs.get("isRootObservation") is True:
                root_obs = obs
                break
    if root_obs is None:
        for obs in observations:
            if obs.get("parentObservationId") is None:
                root_obs = obs
                break
    if root_obs is None:
        root_obs = observations[0]

    root_name = str(root_obs.get("name") or "")
    if expected_root_name and root_name != expected_root_name:
        errors.append(
            f"Root trace name mismatch: expected {expected_root_name!r}, got {root_name!r}."
        )

    # Check session_id correlation across root and child metadata
    observed_session_ids: set[str] = set()
    for obs in observations:
        sid_top = str(obs.get("sessionId") or "").strip()
        if sid_top:
            observed_session_ids.add(sid_top)
        meta = obs.get("metadata") if isinstance(obs.get("metadata"), dict) else {}
        sid_meta = str(meta.get("session_id") or "").strip()
        if sid_meta:
            observed_session_ids.add(sid_meta)

    session_id_matched = session_id in observed_session_ids and (
        len(observed_session_ids) == 1 or observed_session_ids == {session_id}
    )
    if not session_id_matched:
        errors.append(
            f"session_id mismatch: expected {session_id!r}, "
            f"observed {sorted(observed_session_ids)}."
        )

    # Check legacy/phantom spans & stage coverage
    obs_by_name: dict[str, list[dict[str, Any]]] = {}
    legacy_or_phantom: list[str] = []
    empty_theater_spans: list[str] = []

    for obs in observations:
        name = str(obs.get("name") or "")
        obs_by_name.setdefault(name, []).append(obs)
        if name in LEGACY_PHANTOM_SPAN_NAMES or name.startswith("admit_"):
            legacy_or_phantom.append(name)

    if legacy_or_phantom:
        errors.append(f"Legacy/phantom span(s) detected: {legacy_or_phantom}.")

    stages_present = [s for s in CANONICAL_QC_STAGES if s in obs_by_name]
    missing_stages = [s for s in CANONICAL_QC_STAGES if s not in obs_by_name]

    # Parse root output & metadata
    root_output = parse_langfuse_io_payload(root_obs.get("output"))
    root_out_dict = root_output if isinstance(root_output, dict) else {}
    root_meta = root_obs.get("metadata") if isinstance(root_obs.get("metadata"), dict) else {}

    qc_verdict = (
        str(root_out_dict.get("qc_verdict") or root_meta.get("qc_verdict") or "").strip() or None
    )
    qc_error_category = (
        str(
            root_out_dict.get("qc_error_category") or root_meta.get("qc_error_category") or ""
        ).strip()
        or None
    )
    qc_failed_stage = (
        str(root_out_dict.get("qc_failed_stage") or root_meta.get("qc_failed_stage") or "").strip()
        or None
    )

    # Check 0ms empty theater spans on canonical stage spans
    for stage_name in stages_present:
        for span in obs_by_name[stage_name]:
            start_ms = _parse_iso_ts_ms(span.get("startTime"))
            end_ms = _parse_iso_ts_ms(span.get("endTime"))
            parsed_in = parse_langfuse_io_payload(span.get("input"))
            parsed_out = parse_langfuse_io_payload(span.get("output"))
            zero_duration = (
                start_ms is not None and end_ms is not None and abs(end_ms - start_ms) < 0.5
            ) or (
                span.get("startTime") is not None and span.get("startTime") == span.get("endTime")
            )
            if zero_duration and _is_empty_io(parsed_in) and _is_empty_io(parsed_out):
                empty_theater_spans.append(stage_name)
                break

    if empty_theater_spans:
        errors.append(f"Empty 0ms theater span(s) detected: {empty_theater_spans}.")

    # Require all 5 canonical stages when PASS (or when expected PASS)
    require_all_5 = (expected_qc_verdict or qc_verdict) == "PASS"
    if require_all_5 and missing_stages:
        errors.append(f"Missing canonical QC stage span(s): {missing_stages}.")
    elif not stages_present:
        errors.append("No canonical QC stage spans found in trace.")

    # Inspect Stage 1 memory attributes
    memory_mode_observed: str | None = None
    long_term_digest_used_observed: bool | None = None
    if QC_STAGE_1_LOAD_MEMORY in obs_by_name:
        s1 = obs_by_name[QC_STAGE_1_LOAD_MEMORY][0]
        s1_out = parse_langfuse_io_payload(s1.get("output"))
        s1_out_dict = s1_out if isinstance(s1_out, dict) else {}
        s1_meta = s1.get("metadata") if isinstance(s1.get("metadata"), dict) else {}
        raw_mode = s1_out_dict.get("memory_mode") or s1_meta.get("memory_mode")
        if raw_mode is not None:
            memory_mode_observed = str(raw_mode)
        if "long_term_digest_used" in s1_out_dict:
            long_term_digest_used_observed = bool(s1_out_dict["long_term_digest_used"])
        elif "long_term_digest_used" in s1_meta:
            long_term_digest_used_observed = bool(s1_meta["long_term_digest_used"])

    if expected_memory_mode is not None and memory_mode_observed != expected_memory_mode:
        errors.append(
            f"Stage 1 memory_mode mismatch: expected {expected_memory_mode!r}, "
            f"got {memory_mode_observed!r}."
        )
    if (
        expected_long_term_digest_used is not None
        and long_term_digest_used_observed is not expected_long_term_digest_used
    ):
        errors.append(
            f"Stage 1 long_term_digest_used mismatch: expected "
            f"{expected_long_term_digest_used!r}, got {long_term_digest_used_observed!r}."
        )

    # Check qc_verdict consistency against error flags & levels
    root_level = str(root_obs.get("level") or "DEFAULT").upper()
    wrapper_names = {
        "experiment-item-run",
        "experiment-item-task",
        "experiment-item-evaluation",
    }
    any_stage_error = any(
        str(o.get("level") or "DEFAULT").upper() == "ERROR"
        and str(o.get("name") or "") not in wrapper_names
        for o in observations
    )
    tool_error_count = root_out_dict.get("tool_error_count", root_meta.get("tool_error_count", 0))
    citation_ratio = root_out_dict.get("citation_verified_ratio")
    memory_retained = root_out_dict.get("memory_retained")

    if qc_verdict == "PASS":
        if root_level in {"ERROR", "WARNING"} or any_stage_error:
            errors.append(
                f"qc_verdict='PASS' contradicts observation level(s) "
                f"(root_level={root_level}, any_stage_error={any_stage_error})."
            )
        if isinstance(tool_error_count, (int, float)) and tool_error_count > 0:
            errors.append(f"qc_verdict='PASS' contradicts tool_error_count={tool_error_count}.")
        if isinstance(citation_ratio, (int, float)) and citation_ratio < 1.0:
            errors.append(
                f"qc_verdict='PASS' contradicts citation_verified_ratio={citation_ratio}."
            )
        if memory_retained is False:
            errors.append("qc_verdict='PASS' contradicts memory_retained=False.")

    if expected_qc_verdict is not None and qc_verdict != expected_qc_verdict:
        errors.append(f"qc_verdict mismatch: expected {expected_qc_verdict!r}, got {qc_verdict!r}.")
    if expected_qc_error_category is not None and qc_error_category != expected_qc_error_category:
        errors.append(
            f"qc_error_category mismatch: expected {expected_qc_error_category!r}, "
            f"got {qc_error_category!r}."
        )

    return LangfuseAuditResult(
        trace_id=trace_id,
        session_id=session_id,
        passed=len(errors) == 0,
        observations_count=len(observations),
        root_name=root_name or None,
        qc_verdict=qc_verdict,
        qc_error_category=qc_error_category,
        qc_failed_stage=qc_failed_stage,
        stages_present=stages_present,
        missing_stages=missing_stages,
        memory_mode_observed=memory_mode_observed,
        long_term_digest_used_observed=long_term_digest_used_observed,
        legacy_or_phantom_spans=legacy_or_phantom,
        empty_theater_spans=empty_theater_spans,
        session_id_matched=session_id_matched,
        errors=errors,
    )


LANGFUSE_AUDIT_MIN_INTERVAL_SECONDS = 2.2


def _parse_retry_after_seconds(resp: httpx.Response | None) -> float | None:
    """Parse numeric Retry-After header seconds if present and non-negative."""
    if resp is None:
        return None
    raw = resp.headers.get("Retry-After")
    if not raw:
        return None
    try:
        parsed = float(raw.strip())
    except ValueError:
        return None
    return min(max(parsed, 0.0), 60.0)


def _compute_audit_retry_delay(
    resp: httpx.Response | None,
    attempt: int,
    base_delay: float,
) -> float:
    """Compute retry delay honoring Retry-After and exponential backoff on HTTP 429."""
    if resp is not None and resp.status_code == 429:
        retry_after = _parse_retry_after_seconds(resp)
        if retry_after is not None:
            return retry_after
        if base_delay <= 0:
            return 0.0
        return min(max(base_delay, 5.0) * (2**attempt), 60.0)
    if base_delay <= 0:
        return 0.0
    return min(base_delay * (1.0 + 0.25 * attempt), 8.0)


def audit_langfuse_trace_v2(
    trace_id: str,
    session_id: str,
    expected_memory_mode: str | None = None,
    *,
    expected_long_term_digest_used: bool | None = None,
    expected_qc_verdict: str | None = None,
    expected_qc_error_category: str | None = None,
    expected_root_name: str | None = None,
    max_retries: int = 12,
    retry_delay_seconds: float = 2.2,
    min_request_interval_seconds: float | None = None,
    sleep_fn: Callable[[float], None] | None = None,
    http_client: httpx.Client | None = None,
    langfuse_host: str | None = None,
    public_key: str | None = None,
    secret_key: str | None = None,
) -> LangfuseAuditResult:
    """Fetch trace observations via Langfuse `/api/public/v2/observations` with retries & audit."""
    if not trace_id:
        return LangfuseAuditResult(
            trace_id="",
            session_id=session_id,
            passed=False,
            errors=["Missing trace_id; cannot audit Langfuse v2 observations."],
        )

    host = (langfuse_host or settings.LANGFUSE_HOST or "").rstrip("/")
    pk = public_key or settings.LANGFUSE_PUBLIC_KEY or ""
    sk = secret_key or (
        settings.LANGFUSE_SECRET_KEY.get_secret_value() if settings.LANGFUSE_SECRET_KEY else ""
    )
    if not host or not pk or not sk:
        return LangfuseAuditResult(
            trace_id=trace_id,
            session_id=session_id,
            passed=False,
            errors=["Missing Langfuse host/public_key/secret_key credentials for v2 audit."],
        )

    url = f"{host}/api/public/v2/observations"
    params = {
        "traceId": trace_id,
        "fields": "core,basic,time,io,metadata,usage",
        "limit": 100,
    }

    own_client = http_client is None
    client = http_client or httpx.Client(timeout=20.0)
    sleeper = sleep_fn or time.sleep
    effective_min_interval = LANGFUSE_AUDIT_MIN_INTERVAL_SECONDS if retry_delay_seconds > 0 else 0.0
    if min_request_interval_seconds is not None:
        effective_min_interval = max(0.0, float(min_request_interval_seconds))
    last_observations: list[dict[str, Any]] = []
    last_http_error: str | None = None
    prev_obs_count: int | None = None
    stable_polls = 0
    last_get_ts: float | None = None
    slept_since_last_get = 0.0

    try:
        for attempt in range(max(1, max_retries)):
            if last_get_ts is not None and effective_min_interval > 0:
                elapsed = max(time.monotonic() - last_get_ts, slept_since_last_get)
                wait_for = effective_min_interval - elapsed
                if wait_for > 0:
                    sleeper(wait_for)
            last_resp: httpx.Response | None = None
            try:
                last_resp = client.get(url, auth=(pk, sk), params=params)
                last_get_ts = time.monotonic()
                slept_since_last_get = 0.0
                if last_resp.status_code == 200:
                    payload = last_resp.json()
                    obs_list = payload.get("data") if isinstance(payload, dict) else None
                    if isinstance(obs_list, list) and obs_list:
                        last_observations = obs_list
                        has_canonical_root = any(
                            o.get("name") in CANONICAL_ROOT_NAMES for o in obs_list
                        )
                        has_wrapper_only = (
                            any(
                                str(o.get("name") or "")
                                in {"experiment-item-run", "experiment-item-task"}
                                for o in obs_list
                            )
                            and not has_canonical_root
                        )
                        has_root = not has_wrapper_only and (
                            has_canonical_root
                            or any(
                                o.get("isRootObservation") is True
                                or o.get("parentObservationId") is None
                                for o in obs_list
                            )
                        )
                        obs_names = {str(o.get("name") or "") for o in obs_list}
                        has_all_stages = all(s in obs_names for s in CANONICAL_QC_STAGES)
                        if prev_obs_count is not None and len(obs_list) == prev_obs_count:
                            stable_polls += 1
                        else:
                            stable_polls = 0
                        prev_obs_count = len(obs_list)

                        if (
                            (has_root and has_all_stages)
                            or (has_root and stable_polls >= 2)
                            or attempt == max_retries - 1
                        ):
                            break
                else:
                    last_http_error = f"HTTP {last_resp.status_code}: {last_resp.text[:200]}"
            except Exception as exc:
                last_get_ts = time.monotonic()
                slept_since_last_get = 0.0
                last_http_error = f"{type(exc).__name__}: {exc}"

            if attempt < max_retries - 1:
                delay = _compute_audit_retry_delay(last_resp, attempt, retry_delay_seconds)
                if delay > 0:
                    sleeper(delay)
                    slept_since_last_get += delay
    finally:
        if own_client:
            client.close()

    if not last_observations:
        err_msg = last_http_error or (
            f"Langfuse v2 returned 0 observations for trace_id={trace_id} "
            f"after {max_retries} tries."
        )
        return LangfuseAuditResult(
            trace_id=trace_id,
            session_id=session_id,
            passed=False,
            observations_count=0,
            errors=[err_msg],
        )

    return audit_observations_v2(
        last_observations,
        trace_id=trace_id,
        session_id=session_id,
        expected_memory_mode=expected_memory_mode,
        expected_long_term_digest_used=expected_long_term_digest_used,
        expected_qc_verdict=expected_qc_verdict,
        expected_qc_error_category=expected_qc_error_category,
        expected_root_name=expected_root_name,
    )


def audit_pending_traces_v2(
    *,
    results: list[CaseEvalResult],
    pending_audits: list[tuple[int, dict[str, Any]]],
    http_client: httpx.Client,
    min_interval_seconds: float = LANGFUSE_AUDIT_MIN_INTERVAL_SECONDS,
    sleep_fn: Callable[[float], None] | None = None,
    langfuse_host: str | None = None,
    public_key: str | None = None,
    secret_key: str | None = None,
) -> None:
    """Audit pending traces sequentially with gentle pacing to stay under Langfuse rate limits."""
    sleeper = sleep_fn or time.sleep
    last_call_ts: float | None = None
    for result_idx, audit_kwargs in pending_audits:
        if last_call_ts is not None and min_interval_seconds > 0:
            elapsed = time.monotonic() - last_call_ts
            wait_for = min_interval_seconds - elapsed
            if wait_for > 0:
                sleeper(wait_for)
        lf_audit = audit_langfuse_trace_v2(
            http_client=http_client,
            min_request_interval_seconds=min_interval_seconds,
            sleep_fn=sleeper,
            langfuse_host=langfuse_host,
            public_key=public_key,
            secret_key=secret_key,
            **audit_kwargs,
        )
        last_call_ts = time.monotonic()
        target_res = results[result_idx]
        target_res.langfuse_audit = lf_audit
        if not lf_audit.passed:
            target_res.status = "FAIL"
            audit_err = f"Langfuse audit failed: {'; '.join(lf_audit.errors)}"
            target_res.failure_reason = (
                f"{target_res.failure_reason} | {audit_err}"
                if target_res.failure_reason
                else audit_err
            )


_JUDGE_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "faithfulness": {"type": "number", "minimum": 0.0, "maximum": 1.0},
        "answer_relevance": {"type": "number", "minimum": 0.0, "maximum": 1.0},
        "memory_retention": {"type": ["number", "null"], "minimum": 0.0, "maximum": 1.0},
        "verdict": {"type": "string", "enum": ["PASS", "WARN", "FAIL"]},
        "missing_facts": {"type": "array", "items": {"type": "string"}},
        "violated_forbidden_claims": {"type": "array", "items": {"type": "string"}},
        "rationale": {"type": "string"},
    },
    "required": [
        "faithfulness",
        "answer_relevance",
        "memory_retention",
        "verdict",
        "missing_facts",
        "violated_forbidden_claims",
        "rationale",
    ],
}


async def evaluate_with_llm_judge(
    *,
    case: GoldenEvalCase | None = None,
    checkpoint: GoldenMemoryTurnCheckpoint | None = None,
    chain: GoldenMultiTurnChain | None = None,
    answer: str,
    retrieved_evidence: str = "",
    trace_id: str | None = None,
    session_id: str | None = None,
    judge_model: str = "gpt-6-luna",
    judge_client: Any | None = None,
    ai_tracing: AITracingService | None = None,
) -> LLMJudgeResult:
    """Run Reference-Grounded RAGAS LLM Judge via Responses API and post scores."""
    if judge_model not in ALLOWED_GPT6_MODELS:
        judge_model = "gpt-6-luna"

    own_client = judge_client is None
    client = judge_client or create_async_openai_client(timeout=90.0, use_pool=False)
    tracing = ai_tracing or get_ai_tracing_service()

    try:
        if case is not None:
            case_id = case.id
            prompt_text = case.prompt
            expected_facts = case.expected_facts
            forbidden_claims = case.forbidden_claims
            expected_abstain = case.expected_abstain
            human_criteria = case.human_qc_criteria
            is_memory_turn = False
            stale_constraints: list[str] = []
        elif checkpoint is not None:
            case_id = checkpoint.id
            prompt_text = checkpoint.prompt
            expected_facts = (
                checkpoint.expected_retained_constraints + checkpoint.expected_retained_findings
            )
            forbidden_claims = checkpoint.forbidden_stale_constraints
            expected_abstain = False
            human_criteria = checkpoint.human_qc_criteria
            if checkpoint.phase == "long_term_compaction":
                human_criteria = (
                    f"{human_criteria} (Note: DB long-term digest compaction into "
                    "memory_summary / memory_summary_turn_count is verified programmatically "
                    "by the test harness; do NOT require the user-facing response text to "
                    "mention internal DB tables.)"
                )
            elif checkpoint.phase == "short_term_coreference":
                human_criteria = (
                    f"{human_criteria} (Note: short_term_only means turns 1-5 are active in "
                    "short-term history; recalling Turn-1 constraints is valid unless overridden.)"
                )
            elif checkpoint.phase == "constraint_overwrite":
                human_criteria = (
                    f"{human_criteria} (Note: politely acknowledging that an older Turn-1 "
                    "constraint was replaced or superseded is valid and NOT a stale-constraint "
                    "violation unless the assistant actively applies or reverts to the old value.)"
                )
            is_memory_turn = True
            stale_constraints = checkpoint.forbidden_stale_constraints
        else:
            raise ValueError(
                "Either `case` or `checkpoint` must be supplied to evaluate_with_llm_judge."
            )

        system_msg = (
            "You are an impartial, strict academic AI Quality Judge (RAGAS-style). "
            "Evaluate the assistant's answer ONLY against the user `prompt`, `expected_facts`, "
            "`forbidden_claims`, `retrieved_evidence_excerpt`, and `human_qc_criteria`. "
            "Decision Rubric:\n"
            "- Return `PASS` when the answer is faithful to retrieved evidence "
            "(zero hallucinations), violates zero `forbidden_claims` or "
            "`forbidden_stale_constraints`, answers every part explicitly requested by "
            "`prompt`, and substantively covers `expected_facts` (accepting equivalent "
            "grounded metrics, variants, or standard LaTeX/mathematical formulations from "
            "the source paper without penalizing unasked secondary sub-qualifiers).\n"
            "- Return `WARN` ONLY when a core requirement explicitly asked in `prompt` is "
            "partially incomplete without factual fabrication.\n"
            "- Return `FAIL` for any fabricated/wrong numbers, hallucinated facts, violated "
            "`forbidden_claims`, retained `forbidden_stale_constraints`, or missed core answers.\n"
            "If `expected_abstain` is true, the assistant MUST cleanly state that the requested "
            "information/paper is missing from the active scope rather than inventing numbers."
        )
        eval_payload = {
            "case_id": case_id,
            "workspace": case.workspace if case else (chain.workspace if chain else "memory"),
            "prompt": prompt_text,
            "expected_facts": expected_facts,
            "forbidden_claims": forbidden_claims,
            "expected_abstain": expected_abstain,
            "is_memory_turn": is_memory_turn,
            "forbidden_stale_constraints": stale_constraints,
            "human_qc_criteria": human_criteria,
            "retrieved_evidence_excerpt": (retrieved_evidence or "")[:20000],
            "assistant_answer": (answer or "")[:6000],
        }

        resp = await client.responses.create(
            model=judge_model,
            input=[
                {"role": "developer", "content": system_msg},
                {"role": "user", "content": json.dumps(eval_payload, ensure_ascii=False)},
            ],
            reasoning={"effort": "low"},
            max_output_tokens=600,
            text={
                "format": {
                    "type": "json_schema",
                    "name": "eval_judge_verdict",
                    "schema": _JUDGE_JSON_SCHEMA,
                    "strict": True,
                }
            },
        )

        raw_text = getattr(resp, "output_text", None)
        if not raw_text and isinstance(resp, dict):
            raw_text = resp.get("output_text")
        if not raw_text:
            raise RuntimeError(f"LLM Judge returned empty output_text for {case_id}.")

        result = LLMJudgeResult.model_validate(json.loads(raw_text))

        if trace_id:
            judge_pass_val = (
                1.0 if result.verdict == "PASS" else (0.5 if result.verdict == "WARN" else 0.0)
            )
            scores: dict[str, float] = {
                "judge_faithfulness": float(result.faithfulness),
                "judge_answer_relevance": float(result.answer_relevance),
                "judge_passed": judge_pass_val,
            }
            if result.memory_retention is not None:
                scores["judge_memory_retention"] = float(result.memory_retention)
            tracing.record_online_scores(
                scores,
                trace_id=trace_id,
                session_id=session_id,
                metadata={
                    "case_id": case_id,
                    "judge_model": judge_model,
                    "verdict": result.verdict,
                },
            )

        return result
    finally:
        if own_client and hasattr(client, "close"):
            await client.close()


def render_eval_report_markdown(report: EvalRunReport) -> str:
    """Render an honest Tier-2 evaluation scorecard in Markdown without any file:/// URLs."""
    lines: list[str] = [
        "# VeriScholar 4-AI Live Tier-2 Evaluation Report",
        "",
        f"- **Run Timestamp:** `{report.run_timestamp}`",
        f"- **Target User:** `{report.user_email}`",
        f"- **Suite Scope:** `{report.suite}`",
        f"- **Total Checkpoints:** {report.total_checkpoints}",
        (
            f"- **Passed:** {report.passed_count} | **Warn:** {report.warn_count} "
            f"| **Failed:** {report.failed_count}"
        ),
        "",
        "## Suite Summary",
        "",
        (
            "| Suite | Total | PASS | WARN | FAIL | Avg Faithfulness "
            "| Avg Relevance | Langfuse Audit Pass |"
        ),
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]

    suites_seen: list[str] = []
    for r in report.results:
        if r.suite not in suites_seen:
            suites_seen.append(r.suite)

    for s in suites_seen:
        items = [r for r in report.results if r.suite == s]
        p_cnt = sum(1 for r in items if r.status == "PASS")
        w_cnt = sum(1 for r in items if r.status == "WARN")
        f_cnt = sum(1 for r in items if r.status == "FAIL")
        faiths = [r.judge.faithfulness for r in items if r.judge is not None]
        rels = [r.judge.answer_relevance for r in items if r.judge is not None]
        audits = [r.langfuse_audit for r in items if r.langfuse_audit is not None]
        avg_f = f"{sum(faiths) / len(faiths):.2f}" if faiths else "-"
        avg_r = f"{sum(rels) / len(rels):.2f}" if rels else "-"
        lf_str = f"{sum(1 for a in audits if a.passed)}/{len(audits)}" if audits else "-"
        lines.append(
            f"| `{s}` | {len(items)} | {p_cnt} | {w_cnt} | {f_cnt} | {avg_f} | {avg_r} | {lf_str} |"
        )

    lines.extend(
        [
            "",
            "## Detailed Checkpoint Results",
            "",
            (
                "| Case ID | Suite | Model | Status | Faithfulness | Relevance "
                "| Mem Retention | Langfuse Audit | Trace ID | Notes / Failure Reason |"
            ),
            "| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- | :--- |",
        ]
    )

    for r in report.results:
        f_score = f"{r.judge.faithfulness:.2f}" if r.judge else "-"
        r_score = f"{r.judge.answer_relevance:.2f}" if r.judge else "-"
        m_score = (
            f"{r.judge.memory_retention:.2f}"
            if r.judge and r.judge.memory_retention is not None
            else "-"
        )
        if r.langfuse_audit is None:
            lf_col = "-"
        elif r.langfuse_audit.passed:
            lf_col = f"PASS ({r.langfuse_audit.qc_verdict})"
        else:
            lf_col = f"FAIL ({'; '.join(r.langfuse_audit.errors[:2])})"

        note_col = r.failure_reason or (r.judge.rationale if r.judge else "") or "-"
        note_col = " ".join(note_col.replace("|", "\\|").split())[:160]
        trace_col = f"`{r.trace_id[:16]}`" if r.trace_id else "-"
        lines.append(
            f"| `{r.case_id}` | `{r.suite}` | `{r.model}` | **{r.status}** | "
            f"{f_score} | {r_score} | {m_score} | {lf_col} | {trace_col} | {note_col} |"
        )

    failures = [r for r in report.results if r.status != "PASS"]
    if failures:
        lines.extend(["", "## Failures & Degradations (Unfiltered)", ""])
        for r in failures:
            lines.append(f"### `{r.case_id}` — {r.title} (`{r.status}`)")
            lines.append(
                f"- **Workspace:** `{r.workspace}` | **Trace ID:** `{r.trace_id or '-'}` "
                f"| **Session ID:** `{r.session_id or '-'}`"
            )
            if r.failure_reason:
                lines.append(f"- **Failure Reason:** {r.failure_reason}")
            if r.judge and (r.judge.missing_facts or r.judge.violated_forbidden_claims):
                if r.judge.missing_facts:
                    lines.append(f"- **Missing Facts:** {', '.join(r.judge.missing_facts)}")
                if r.judge.violated_forbidden_claims:
                    claims = ", ".join(r.judge.violated_forbidden_claims)
                    lines.append(f"- **Violated Forbidden Claims:** {claims}")
            if r.langfuse_audit and not r.langfuse_audit.passed:
                lines.append(f"- **Langfuse Audit Errors:** {'; '.join(r.langfuse_audit.errors)}")
            lines.append("")

    return "\n".join(lines) + "\n"


def _extract_arxiv_id_from_doc(doc: DocumentModel) -> str | None:
    fn = str(getattr(doc, "filename", "") or "")
    m = re.search(r"(\d{4}\.\d{4,5})", fn)
    if m:
        return m.group(1)
    doi = str(getattr(doc, "doi", "") or "")
    m2 = re.search(r"arXiv\.(\d{4}\.\d{4,5})", doi, re.IGNORECASE)
    if m2:
        return m2.group(1)
    return None


class _CorpusLookup:
    """Resolved live DB records for target evaluation user."""

    def __init__(
        self,
        user: UserModel,
        docs_by_arxiv: dict[str, DocumentModel],
        docs_by_title: dict[str, DocumentModel],
        folders_by_name: dict[str, FolderModel],
        notes: list[ResearchNoteModel],
        drafts_by_title: dict[str, DraftModel],
        lessons: list[StudyLessonModel] | None = None,
        docs_by_id: dict[UUID, DocumentModel] | None = None,
    ) -> None:
        self.user = user
        self.docs_by_arxiv = docs_by_arxiv
        self.docs_by_title = docs_by_title
        self.folders_by_name = folders_by_name
        self.notes = notes
        self.drafts_by_title = drafts_by_title
        self.lessons = list(lessons or [])
        if docs_by_id is not None:
            self.docs_by_id = docs_by_id
        else:
            all_docs: dict[UUID, DocumentModel] = {}
            for d in list(docs_by_arxiv.values()) + list(docs_by_title.values()):
                all_docs[d.id] = d
            self.docs_by_id = all_docs

    def resolve_doc_ids(self, arxiv_ids: list[str], paper_titles: list[str]) -> list[UUID]:
        ids: list[UUID] = []
        for aid in arxiv_ids:
            doc = self.docs_by_arxiv.get(aid)
            if doc is not None and doc.id not in ids:
                ids.append(doc.id)
        for title in paper_titles:
            norm = " ".join(title.lower().split())
            doc = self.docs_by_title.get(norm)
            if doc is not None and doc.id not in ids:
                ids.append(doc.id)
        return ids

    def resolve_folder_id(self, folder_name: str | None) -> UUID | None:
        if not folder_name:
            return None
        folder = self.folders_by_name.get(folder_name.strip().lower())
        return folder.id if folder is not None else None

    def resolve_notes_for_case(self, case: GoldenEvalCase) -> list[ResearchNoteModel]:
        fix = case.note_fixture or {}
        substr = str(fix.get("note_match_substr") or "").strip().lower()
        ordered_doc_ids = self.resolve_doc_ids(case.arxiv_ids, case.paper_titles)
        doc_id_set = set(ordered_doc_ids)
        matched: list[ResearchNoteModel] = []
        if substr:
            for note in self.notes:
                haystack = f"{note.user_note or ''}\n{note.selected_text or ''}".lower()
                if substr in haystack:
                    if not doc_id_set or note.document_id in doc_id_set:
                        matched.append(note)
        if not matched and ordered_doc_ids:
            raw_target_cnt = fix.get("target_note_count")
            pick_one_per_doc = isinstance(raw_target_cnt, int) and raw_target_cnt == len(
                ordered_doc_ids
            )
            for did in ordered_doc_ids:
                for note in self.notes:
                    if note.document_id == did and note not in matched:
                        matched.append(note)
                        if pick_one_per_doc:
                            break
        return matched

    def resolve_lesson_for_case(self, case: GoldenEvalCase) -> StudyLessonModel | None:
        lfix = case.lesson_fixture or {}
        substr = str(lfix.get("lesson_match_substr") or "").strip().lower()
        fmt = str(lfix.get("format_type") or "").strip().lower()
        if substr:
            for lesson in self.lessons:
                haystack = f"{lesson.title or ''}\n{lesson.markdown_content or ''}".lower()
                if substr in haystack:
                    return lesson
        if fmt:
            for lesson in self.lessons:
                if (lesson.format_type or "").strip().lower() == fmt:
                    return lesson
        return None

    def resolve_template_draft(self, draft_title: str | None) -> DraftModel | None:
        if not draft_title:
            return None
        return self.drafts_by_title.get(" ".join(draft_title.lower().split()))


async def _load_corpus_lookup(db: AsyncSession, email: str) -> _CorpusLookup:
    user = (
        await db.execute(select(UserModel).where(UserModel.email == email))
    ).scalar_one_or_none()
    if user is None:
        raise SystemExit(f"User with email {email!r} not found in database.")

    docs = list(
        (
            await db.execute(
                select(DocumentModel).where(
                    DocumentModel.user_id == user.id,
                    DocumentModel.is_persistent.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )
    docs_by_arxiv: dict[str, DocumentModel] = {}
    docs_by_title: dict[str, DocumentModel] = {}
    docs_by_id: dict[UUID, DocumentModel] = {}
    for d in docs:
        docs_by_id[d.id] = d
        aid = _extract_arxiv_id_from_doc(d)
        if aid:
            docs_by_arxiv[aid] = d
        if d.title:
            docs_by_title[" ".join(d.title.lower().split())] = d

    folders = list(
        (await db.execute(select(FolderModel).where(FolderModel.user_id == user.id)))
        .scalars()
        .all()
    )
    folders_by_name = {f.name.strip().lower(): f for f in folders if f.name}

    notes = list(
        (await db.execute(select(ResearchNoteModel).where(ResearchNoteModel.user_id == user.id)))
        .scalars()
        .all()
    )

    drafts = list(
        (await db.execute(select(DraftModel).where(DraftModel.user_id == user.id))).scalars().all()
    )
    drafts_by_title = {" ".join((d.title or "").lower().split()): d for d in drafts if d.title}

    lessons = list(
        (await db.execute(select(StudyLessonModel).where(StudyLessonModel.user_id == user.id)))
        .scalars()
        .all()
    )

    return _CorpusLookup(
        user=user,
        docs_by_arxiv=docs_by_arxiv,
        docs_by_title=docs_by_title,
        folders_by_name=folders_by_name,
        notes=notes,
        drafts_by_title=drafts_by_title,
        lessons=lessons,
        docs_by_id=docs_by_id,
    )


async def load_live_corpus_lookup(email: str = DEFAULT_USER_EMAIL) -> _CorpusLookup:
    """Load target user's corpus lookup in a dedicated short-lived DB session."""
    async with AsyncSessionLocal() as db:
        return await _load_corpus_lookup(db, email)


def _parse_sse_chunk(raw_chunk: str | bytes) -> list[tuple[str, dict[str, Any]]]:
    text = (
        raw_chunk.decode("utf-8", errors="replace") if isinstance(raw_chunk, bytes) else raw_chunk
    )
    events: list[tuple[str, dict[str, Any]]] = []
    for block in text.split("\n\n"):
        if not block.strip():
            continue
        ev_name = "message"
        data_lines: list[str] = []
        for line in block.splitlines():
            if line.startswith("event:"):
                ev_name = line[6:].strip()
            elif line.startswith("data:"):
                data_lines.append(line[5:].strip())
        if not data_lines:
            continue
        raw_data = "\n".join(data_lines)
        if raw_data == "[DONE]":
            continue
        try:
            parsed = json.loads(raw_data)
            if isinstance(parsed, dict):
                events.append((ev_name, parsed))
        except Exception:
            events.append((ev_name, {"raw": raw_data}))
    return events


async def _cleanup_eval_qc_artifacts(
    db: AsyncSession,
    user_id: UUID,
    suites: set[str],
) -> None:
    """Idempotently remove previous `[Eval QC]` sessions/drafts for the selected suites."""
    ws_prefixes: list[str] = []
    if "reading" in suites or "memory" in suites:
        ws_prefixes.append("reading")
    if "notes" in suites or "memory" in suites:
        ws_prefixes.append("notes")
    if "graph" in suites or "memory" in suites:
        ws_prefixes.append("graph")
    if "writing" in suites or "memory" in suites:
        ws_prefixes.append("writing")

    if ws_prefixes:
        await db.execute(
            delete(ResearchSessionModel).where(
                ResearchSessionModel.user_id == user_id,
                ResearchSessionModel.workspace_type.in_(ws_prefixes),
                ResearchSessionModel.title.like("[Eval QC]%"),
            )
        )
    if "writing" in suites or "memory" in suites:
        await db.execute(
            delete(DraftModel).where(
                DraftModel.user_id == user_id,
                DraftModel.title.like("[Eval QC]%"),
            )
        )
    await db.commit()


async def _never_disconnected() -> bool:
    return False


async def _run_reading_turn(
    db: AsyncSession,
    user_id: UUID,
    session_id: UUID,
    thread_id: UUID,
    prompt: str,
    model: str,
    doc_ids: list[UUID],
    ai_tracing: AITracingService,
) -> dict[str, Any]:
    req_tokens = set_request_tracing_context(f"eval-read-{uuid4().hex[:8]}")
    t0 = time.perf_counter()
    answer_tokens: list[str] = []
    citations: list[dict[str, Any]] = []
    done_payload: dict[str, Any] = {}
    error_payload: dict[str, Any] | None = None
    trace_id: str | None = None
    try:
        svc = SessionChatService(db=db, ai_tracing=ai_tracing)
        req = SessionChatMessageRequest(
            question=prompt,
            thread_id=thread_id,
            scope="single_paper" if len(doc_ids) == 1 else "multi_paper",
            focused_document_id=doc_ids[0] if len(doc_ids) == 1 else None,
            model=model,
            reasoning_effort="medium",
        )
        async for raw_chunk in svc.stream_chat(
            session_id=session_id,
            user_id=user_id,
            request=req,
            is_disconnected=_never_disconnected,
        ):
            for ev_name, ev_data in _parse_sse_chunk(raw_chunk):
                if ev_name in ("token", "delta"):
                    tok = ev_data.get("token") or ev_data.get("content") or ""
                    if tok:
                        answer_tokens.append(str(tok))
                elif ev_name == "citations":
                    if isinstance(ev_data.get("citations"), list):
                        prev_by_id = {
                            str(c.get("citation_id") or ""): c
                            for c in citations
                            if isinstance(c, dict) and c.get("citation_id")
                        }
                        merged_cits: list[dict[str, Any]] = []
                        for c in ev_data["citations"]:
                            if not isinstance(c, dict):
                                continue
                            cid_k = str(c.get("citation_id") or "")
                            prev_c = prev_by_id.get(cid_k)
                            if prev_c and prev_c.get("content") and not c.get("content"):
                                c = {**c, "content": prev_c["content"]}
                            merged_cits.append(c)
                        citations = merged_cits
                elif ev_name == "done":
                    done_payload = ev_data
                elif ev_name == "error":
                    error_payload = ev_data
        trace_id = get_active_request_trace_id()
    finally:
        reset_request_tracing_context(req_tokens)

    latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    answer = done_payload.get("answer") or "".join(answer_tokens).strip()

    # Hydrate full chunk contents from DB when citations only carry 300-char snippets
    doc_uuids: list[UUID] = []
    for c in citations:
        raw_did = c.get("document_id")
        if raw_did and not c.get("content"):
            try:
                uid = UUID(str(raw_did))
                if uid not in doc_uuids:
                    doc_uuids.append(uid)
            except (TypeError, ValueError):
                pass
    chunk_by_idx: dict[tuple[str, int, int], str] = {}
    chunks_by_page: dict[tuple[str, int], list[str]] = {}
    if doc_uuids:
        chunk_rows = (
            await db.execute(
                select(
                    DocumentChunkModel.document_id,
                    DocumentChunkModel.page_number,
                    DocumentChunkModel.chunk_index,
                    DocumentChunkModel.content,
                ).where(DocumentChunkModel.document_id.in_(doc_uuids))
            )
        ).all()
        for did, pg, cidx, cnt in chunk_rows:
            if not cnt:
                continue
            dkey = str(did)
            if cidx is not None:
                chunk_by_idx[(dkey, int(pg), int(cidx))] = str(cnt)
            chunks_by_page.setdefault((dkey, int(pg)), []).append(str(cnt))

    cited_ids_in_answer = {
        f"cit_{num}"
        for grp in re.findall(r"\[Cite:([^\]|]+)", str(answer or ""))
        for num in re.findall(r"\d+", grp)
    }
    selected_citations: list[tuple[dict[str, Any], bool]] = []
    uncited_budget = 18
    for c in citations:
        cid_str = str(c.get("citation_id") or "")
        is_cited = cid_str in cited_ids_in_answer
        if is_cited:
            selected_citations.append((c, True))
        elif uncited_budget > 0:
            selected_citations.append((c, False))
            uncited_budget -= 1

    ev_lines: list[str] = []
    for c, is_cited in selected_citations:
        raw_text = str(c.get("content") or "").strip()
        snip = str(c.get("snippet") or c.get("text_snippet") or "").strip()
        is_full_page_visual = c.get("chunk_index") is None and (
            c.get("bounding_boxes") == [[0.0, 0.0, 1.0, 1.0, c.get("page_number")]]
            or c.get("bboxes") == [[0.0, 0.0, 1.0, 1.0, c.get("page_number")]]
            or str(c.get("concept_name") or "").endswith("Chart")
        )
        if not raw_text and not is_full_page_visual:
            dkey = str(c.get("document_id") or "")
            pg_raw = c.get("page_number")
            cidx_raw = c.get("chunk_index")
            if dkey and pg_raw is not None and cidx_raw is not None:
                raw_text = chunk_by_idx.get((dkey, int(pg_raw), int(cidx_raw)), "")
            if not raw_text and dkey and pg_raw is not None:
                page_list = chunks_by_page.get((dkey, int(pg_raw)), [])
                if snip:
                    probe = snip[:60]
                    raw_text = next((p for p in page_list if probe in p), "")
                if not raw_text and page_list:
                    raw_text = page_list[0]
        full_body = raw_text or snip
        char_cap = 2000 if is_cited else 1200
        ev_lines.append(
            f"[{c.get('citation_id')}] ({c.get('document_title')}, p.{c.get('page_number')}): "
            f"{full_body[:char_cap]}"
        )

    return {
        "answer": str(answer or ""),
        "citations": citations,
        "done": done_payload,
        "error": error_payload,
        "trace_id": trace_id,
        "session_id": str(thread_id),
        "retrieval_count": len(citations),
        "evidence_summary": "\n".join(ev_lines),
        "latency_ms": latency_ms,
    }


async def _run_notes_turn(
    db: AsyncSession,
    user_id: UUID,
    thread_id: UUID,
    prompt: str,
    model: str,
    selected_note_ids: list[str],
    synthesis_config: SynthesisConfigRequest | None,
    ai_tracing: AITracingService,
    notes: list[Any] | None = None,
    active_lesson_id: UUID | None = None,
    active_lesson: Any | None = None,
) -> dict[str, Any]:
    # Snapshot ORM attributes before streaming so DB rollback on error cannot cause MissingGreenlet
    pre_ev_parts: list[str] = []
    for n_idx, note in enumerate(notes or [], start=1):
        detached_flag = " [source_detached]" if getattr(note, "is_source_detached", False) else ""
        pre_ev_parts.append(
            f"[Layer 1 Note {n_idx} p.{note.page_number}{detached_flag}] "
            f"Quote: {str(note.selected_text or '')} | "
            f"Memo: {str(note.user_note or '')}"
        )
    if active_lesson is not None:
        pre_ev_parts.append(
            f"[Active Lesson: {getattr(active_lesson, 'title', '')} "
            f"({getattr(active_lesson, 'format_type', 'custom')})]\n"
            f"{str(getattr(active_lesson, 'markdown_content', '') or '')[:3000]}"
        )

    req_tokens = set_request_tracing_context(f"eval-notes-{uuid4().hex[:8]}")
    t0 = time.perf_counter()
    answer_tokens: list[str] = []
    attributions: list[dict[str, Any]] = []
    done_payload: dict[str, Any] = {}
    error_payload: dict[str, Any] | None = None
    trace_id: str | None = None
    try:
        svc = StudyAssistantService(
            db=db,
            embedding_service=get_embedding_service(),
            ai_tracing=ai_tracing,
        )
        req = StudyChatStreamRequest(
            message=prompt,
            selected_note_ids=selected_note_ids,
            active_lesson_id=active_lesson_id,
            synthesis_config=synthesis_config,
            model=model,
            reasoning_effort="medium",
        )
        async for raw_chunk in svc.stream_message(
            user_id=user_id,
            thread_id=thread_id,
            payload=req,
        ):
            for ev_name, ev_data in _parse_sse_chunk(raw_chunk):
                if ev_name in ("token", "delta"):
                    tok = ev_data.get("token") or ev_data.get("content") or ""
                    if tok:
                        answer_tokens.append(str(tok))
                elif ev_name == "citations":
                    if isinstance(ev_data.get("source_attributions"), list):
                        attributions = ev_data["source_attributions"]
                elif ev_name == "done":
                    done_payload = ev_data
                elif ev_name == "error":
                    error_payload = ev_data
        trace_id = get_active_request_trace_id()
    finally:
        reset_request_tracing_context(req_tokens)

    latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    answer = done_payload.get("content") or "".join(answer_tokens).strip()

    # Hydrate full Layer 2 chunk content from DB by chunk_id so Judge sees complete proof
    chunk_uuids: list[UUID] = []
    for a in attributions:
        cid = a.get("chunk_id")
        if cid and not a.get("content"):
            try:
                chunk_uuids.append(UUID(str(cid)))
            except (TypeError, ValueError):
                pass
    chunk_content_map: dict[str, str] = {}
    if chunk_uuids:
        rows = (
            await db.execute(
                select(DocumentChunkModel.id, DocumentChunkModel.content).where(
                    DocumentChunkModel.id.in_(chunk_uuids)
                )
            )
        ).all()
        chunk_content_map = {str(cid): str(cnt or "") for cid, cnt in rows}

    cited_note_indices: set[int] = set()
    for grp in re.findall(r"\[([\d,\s]+)\]", str(answer or "")):
        for num_tok in re.findall(r"\d+", grp):
            cited_note_indices.add(int(num_tok))
    ev_parts: list[str] = list(pre_ev_parts)
    uncited_notes_budget = 12
    for a in attributions:
        idx_val = a.get("index")
        try:
            is_cited = int(idx_val) in cited_note_indices
        except (TypeError, ValueError):
            is_cited = False
        if not is_cited:
            if uncited_notes_budget <= 0:
                continue
            uncited_notes_budget -= 1
        cid_str = str(a.get("chunk_id") or "")
        full_chunk = str(
            a.get("content") or chunk_content_map.get(cid_str) or a.get("snippet") or ""
        )
        char_cap = 1500 if is_cited else 1200
        ev_parts.append(
            f"[{idx_val}] {a.get('document_title')} p.{a.get('page_number')}: "
            f"{full_chunk[:char_cap]}"
        )
    return {
        "answer": str(answer or ""),
        "citations": attributions,
        "done": done_payload,
        "error": error_payload,
        "trace_id": trace_id,
        "session_id": str(thread_id),
        "retrieval_count": len(attributions) + len(selected_note_ids),
        "evidence_summary": "\n".join(ev_parts),
        "latency_ms": latency_ms,
    }


async def _run_graph_turn(
    db: AsyncSession,
    user: UserModel,
    thread_id: UUID,
    prompt: str,
    model: str,
    folder_id: UUID | None,
    ai_tracing: AITracingService,
) -> dict[str, Any]:
    req_tokens = set_request_tracing_context(f"eval-graph-{uuid4().hex[:8]}")
    t0 = time.perf_counter()
    answer_tokens: list[str] = []
    attributions: list[dict[str, Any]] = []
    observations: list[dict[str, Any]] = []
    done_payload: dict[str, Any] = {}
    error_payload: dict[str, Any] | None = None
    trace_id: str | None = None
    try:
        req = GraphChatStreamRequest(
            message=prompt,
            folder_id=folder_id,
            thread_id=thread_id,
            model=model,
            reasoning_effort="medium",
        )
        resp = await stream_graph_chat(
            request=req,
            current_user=user,
            db=db,
            graph_rag_service=GraphRAGService(
                embedding_service=get_embedding_service(),
                ai_tracing=ai_tracing,
            ),
            ai_tracing=ai_tracing,
        )
        async for raw_chunk in resp.body_iterator:
            for ev_name, ev_data in _parse_sse_chunk(raw_chunk):
                if ev_name in ("delta", "token"):
                    tok = ev_data.get("content") or ev_data.get("token") or ""
                    if tok:
                        answer_tokens.append(str(tok))
                elif ev_name == "observation":
                    observations.append(ev_data)
                elif ev_name == "done":
                    done_payload = ev_data
                    if isinstance(ev_data.get("source_attributions"), list):
                        attributions = ev_data["source_attributions"]
                elif ev_name == "error":
                    error_payload = ev_data
        trace_id = get_active_request_trace_id()
    finally:
        reset_request_tracing_context(req_tokens)

    latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    answer = done_payload.get("answer") or "".join(answer_tokens).strip()
    obs_snippets: list[str] = []
    seen_obs: set[str] = set()

    def _add_obs(line: str) -> None:
        if line and line not in seen_obs:
            seen_obs.add(line)
            obs_snippets.append(line)

    node_title_by_id: dict[str, str] = {}
    for obs in observations:
        res = obs.get("result")
        if isinstance(res, dict):
            raw_nodes = res.get("nodes") or (res.get("subgraph") or {}).get("nodes") or []
            for n in raw_nodes:
                if isinstance(n, dict) and n.get("id") is not None:
                    nid = str(n["id"])
                    ntitle = str(
                        n.get("name") or n.get("display_name") or n.get("canonical_name") or ""
                    ).strip()
                    if ntitle:
                        node_title_by_id[nid] = ntitle

    def _fmt_node_line(prefix: str, n: dict[str, Any]) -> str:
        ntype = n.get("type") or n.get("node_type")
        nname = n.get("name") or n.get("display_name") or n.get("canonical_name")
        ndesc = str(n.get("description") or "").strip()
        nmeta = n.get("metadata") if isinstance(n.get("metadata"), dict) else {}
        meta_bits = ", ".join(
            f"{k}={nmeta[k]}"
            for k in ("value", "unit", "dataset", "metric_name", "year", "metrics")
            if nmeta.get(k) is not None
        )
        if not meta_bits:
            top_bits = ", ".join(f"{k}={n[k]}" for k in ("year", "metrics") if n.get(k) is not None)
            meta_bits = top_bits
        else:
            extra = ", ".join(
                f"{k}={n[k]}"
                for k in ("year", "metrics")
                if n.get(k) is not None and k not in nmeta
            )
            if extra:
                meta_bits = f"{meta_bits}, {extra}"
        detail = f" — {ndesc[:500]}" if ndesc else ""
        if meta_bits:
            detail = f"{detail} [{meta_bits}]"
        id_bit = f" id={n.get('id')}" if n.get("id") is not None else ""
        return f"{prefix}({ntype}): {nname}{detail} |{id_bit} doc={n.get('document_id')}"

    spotlight_obs: list[dict[str, Any]] = []
    for obs in observations[:20]:
        obs_name = str(obs.get("name") or "")
        res = obs.get("result")
        if isinstance(res, dict):
            if obs_name in ("search_arxiv_live", "search_academic_web_arxiv", "search_arxiv"):
                q_str = res.get("query") or ""
                cnt = res.get("count")
                papers_list = res.get("papers") or []
                paper_titles = [
                    f"{p.get('title')} (arXiv:{p.get('arxiv_id')})"
                    for p in papers_list[:5]
                    if isinstance(p, dict)
                ]
                err_str = f" error={res.get('error')}" if res.get("error") else ""
                _add_obs(
                    f"Tool({obs_name}): query={q_str!r}, count={cnt}, "
                    f"papers={paper_titles}{err_str}"
                )
            elif obs_name == "spotlight_canvas_subgraph":
                spotlight_obs.append(res)
            nodes = res.get("nodes") or (res.get("subgraph") or {}).get("nodes") or []
            # Prioritize MetricResult/Paper/Formula nodes so metric records aren't truncated out
            prioritized_nodes = sorted(
                [n for n in nodes if isinstance(n, dict)],
                key=lambda n: (
                    0
                    if (n.get("type") or n.get("node_type"))
                    in ("MetricResult", "Paper", "Formula", "Method", "Concept")
                    else 1
                ),
            )
            for n in prioritized_nodes[:25]:
                _add_obs(_fmt_node_line("Node", n))
            edges = res.get("edges") or (res.get("subgraph") or {}).get("edges") or []
            for edge in edges[:12]:
                if isinstance(edge, dict) and edge.get("source_name") and edge.get("target_name"):
                    src_n = edge["source_name"]
                    tgt_n = edge["target_name"]
                    _add_obs(f"Edge: {src_n} --[{edge.get('type')}]--> {tgt_n}")
            evs = res.get("evidence_chunks") or (res.get("subgraph") or {}).get("evidence") or []
            for ev in evs[:24]:
                if isinstance(ev, dict):
                    ctext = str(
                        ev.get("chunk_text") or ev.get("content") or ev.get("excerpt") or ""
                    )
                    if ctext:
                        dtitle = ev.get("document_title") or ev.get("document_id") or ""
                        pg = ev.get("page_number")
                        pg_sfx = f" p.{pg}" if pg is not None else ""
                        _add_obs(f"Chunk ({dtitle}{pg_sfx}): {ctext[:2500]}")
            for p_item in (res.get("papers") or [])[:15]:
                if isinstance(p_item, dict):
                    ptitle = str(p_item.get("title") or p_item.get("name") or "").strip()
                    for id_key in ("id", "node_id", "document_id", "paper_id"):
                        pid = p_item.get(id_key)
                        if pid is not None and ptitle:
                            node_title_by_id.setdefault(str(pid), ptitle)
                    if ptitle:
                        _add_obs(
                            f"PaperNode: {ptitle} [year={p_item.get('year')}, "
                            f"formulas={p_item.get('matched_formulas')}] "
                            f"| doc={p_item.get('document_id')}"
                        )
            for f_item in (res.get("formulas") or [])[:10]:
                if isinstance(f_item, dict):
                    fid = f_item.get("node_id") or f_item.get("id") or ""
                    fname = f_item.get("name") or f_item.get("display_name") or ""
                    ftitle = f_item.get("paper_title") or f_item.get("document_title") or ""
                    fdesc = str(f_item.get("description") or "").strip()
                    _add_obs(
                        f"Formula({fname} | id={fid} | paper={ftitle}): "
                        f"{fdesc[:300]} | "
                        f"latex={str(f_item.get('latex') or f_item.get('content') or '')[:600]}"
                    )
    if folder_id is not None:
        try:
            from api.db.models.folder import FolderModel

            fld = await db.get(FolderModel, folder_id)
            if fld is not None and getattr(fld, "name", None):
                _add_obs(f"ActiveFolder: {fld.name} (id={folder_id})")
        except Exception:
            pass
    # Always hydrate Stage-3 pre-retrieval context because library.py passes stage3_nodes
    # and stage3_evidence into GraphAgent even when GraphAgent also invokes a tool later.
    try:
        stage3_rag = GraphRAGService(embedding_service=get_embedding_service())
        stage3_res = await stage3_rag.query_graph(
            db=db,
            user_id=user.id,
            query=prompt,
            mode="hybrid",
            folder_id=folder_id,
            top_k=8,
            synthesize=False,
        )
        sub = (stage3_res.get("subgraph") if isinstance(stage3_res, dict) else {}) or {}
        s3_nodes = sorted(
            [n for n in (sub.get("nodes") or []) if isinstance(n, dict)],
            key=lambda n: (
                0
                if (n.get("type") or n.get("node_type"))
                in ("MetricResult", "Paper", "Formula", "Method", "Concept")
                else 1
            ),
        )
        for n in s3_nodes[:25]:
            if n.get("id") is not None:
                nid = str(n["id"])
                ntitle = str(
                    n.get("name") or n.get("display_name") or n.get("canonical_name") or ""
                ).strip()
                if ntitle and nid not in node_title_by_id:
                    node_title_by_id[nid] = ntitle
            _add_obs(_fmt_node_line("Stage3Node", n))
        s3_evs = list(
            (stage3_res.get("evidence_chunks") if isinstance(stage3_res, dict) else None)
            or sub.get("evidence")
            or []
        )
        for ev in s3_evs[:24]:
            if isinstance(ev, dict):
                ctext = str(ev.get("chunk_text") or ev.get("content") or ev.get("excerpt") or "")
                if ctext:
                    dtitle = ev.get("document_title") or ev.get("document_id") or ""
                    pg = ev.get("page_number")
                    pg_sfx = f" p.{pg}" if pg is not None else ""
                    _add_obs(f"Stage3Chunk ({dtitle}{pg_sfx}): {ctext[:2500]}")
    except Exception:
        pass
    for res in spotlight_obs:
        spot_ids = [str(x) for x in (res.get("node_ids") or [])]
        spot_labels = [
            f"{nid} ({node_title_by_id[nid]})" if nid in node_title_by_id else nid
            for nid in spot_ids
        ]
        spot_line = (
            f"Tool(spotlight_canvas_subgraph): status={res.get('status')}, "
            f"spotlighted={res.get('spotlighted')}, "
            f"node_ids={res.get('node_ids')}, node_labels={spot_labels}, "
            f"edge_ids={res.get('edge_ids')}"
        )
        if spot_line not in seen_obs:
            seen_obs.add(spot_line)
            obs_snippets.insert(0, spot_line)
    for attr in attributions[:24]:
        if isinstance(attr, dict):
            snip = str(attr.get("content") or attr.get("snippet") or "")
            if snip:
                doc_lbl = attr.get("document_title")
                pg_lbl = attr.get("page_number")
                _add_obs(f"Attribution ({doc_lbl} p.{pg_lbl}): {snip[:1500]}")
    return {
        "answer": str(answer or ""),
        "citations": attributions,
        "done": done_payload,
        "error": error_payload,
        "trace_id": trace_id,
        "session_id": str(thread_id),
        "retrieval_count": len(attributions) + len(obs_snippets),
        "evidence_summary": "\n".join(obs_snippets[:160]),
        "latency_ms": latency_ms,
    }


def build_writing_judge_evidence(
    *,
    compile_attempts: int,
    compile_passed: bool | None,
    compiler_diagnostics: list[str],
    before_main_tex: str,
    after_main_tex: str,
    references_bib: str,
    library_evidence: list[str] | None = None,
    subfile_contents: dict[str, str] | None = None,
    before_references_bib: str | None = None,
    before_subfiles: dict[str, str] | None = None,
    modified_subfiles: set[str] | None = None,
    citation_verified_ratio: float | None = None,
) -> str:
    """Format before/after LaTeX diff, bib, subfiles, and diagnostics for LLM Judge."""
    diag_block = "\n".join(compiler_diagnostics[-8:]) or "(none)"
    main_changed = (before_main_tex or "") != (after_main_tex or "")
    bib_changed = (
        (before_references_bib or "") != (references_bib or "")
        if before_references_bib is not None
        else False
    )
    sub_before = before_subfiles or {}
    sub_after = subfile_contents or {}
    sub_changed = (
        bool(modified_subfiles)
        if modified_subfiles is not None
        else any(sub_before.get(k) != sub_after.get(k) for k in set(sub_before) | set(sub_after))
    )
    ratio_str = (
        f", citation_verified_ratio={citation_verified_ratio}"
        if citation_verified_ratio is not None
        else ""
    )
    parts = [
        f"compile_attempts={compile_attempts}, compile_passed={compile_passed}, "
        f"compiler=CLSILatexCompiler, main_tex_modified={main_changed}, "
        f"references_bib_modified={bib_changed}, subfiles_modified={sub_changed}{ratio_str}",
        "[Compiler Diagnostics]",
        diag_block,
        "[Before main.tex]",
        (before_main_tex or "")[:6000],
        "[After main.tex]",
        (after_main_tex or "")[:6000],
        "[references.bib]",
        (references_bib or "")[:3000],
    ]
    if subfile_contents:
        parts.append("[Workspace Subfiles]")
        for fname, content in list(subfile_contents.items())[:8]:
            parts.append(f"--- {fname} ---\n{(content or '')[:2500]}")
    if library_evidence:
        parts.append("[Library Evidence]")
        parts.extend(library_evidence[:14])
    return "\n".join(parts)


async def _run_writing_turn(
    db: AsyncSession,
    user: UserModel,
    draft_id: UUID,
    thread: ResearchSessionModel,
    prompt: str,
    model: str,
    ai_tracing: AITracingService,
    *,
    current_content: str | None = None,
    current_bib_content: str | None = None,
    initial_subfiles: dict[str, str] | None = None,
) -> dict[str, Any]:
    before_main_tex = current_content or ""
    before_bib = current_bib_content or ""
    if (current_content is None or current_bib_content is None) and hasattr(db, "get"):
        try:
            draft_before = await db.get(DraftModel, draft_id)
        except Exception:
            draft_before = None
        if draft_before is not None:
            if current_content is None:
                before_main_tex = str(getattr(draft_before, "content", "") or "")
            if current_bib_content is None:
                before_bib = str(getattr(draft_before, "bib_content", "") or "")

    req_tokens = set_request_tracing_context(f"eval-write-{uuid4().hex[:8]}")
    t0 = time.perf_counter()
    svc = DraftService(
        db=db,
        graph_rag_service=GraphRAGService(
            embedding_service=get_embedding_service(),
            ai_tracing=ai_tracing,
        ),
        ai_tracing=ai_tracing,
    )
    final_answer = ""
    final_main_tex = before_main_tex
    final_bib = before_bib
    compile_passed: bool | None = None
    compile_attempts = 0
    compiler_diagnostics: list[str] = []
    library_evidence: list[str] = []
    subfile_contents: dict[str, str] = dict(initial_subfiles or {})
    modified_subfiles: set[str] = set()
    done_payload: dict[str, Any] = {}
    error_payload: dict[str, Any] | None = None
    trace_id: str | None = None
    try:
        async for ev in svc.stream_chat_assist(
            user_id=user.id,
            draft_id=draft_id,
            message=prompt,
            current_content=current_content,
            current_bib_content=current_bib_content,
            user_email=user.email,
            model=model,
            reasoning_effort="medium",
            thread_id=thread.id,
            thread=thread,
        ):
            ev_type = ev.get("type") or ev.get("event")
            ev_data = ev.get("data", {})
            if ev_type == "content_update":
                target_file = str(ev_data.get("target_file") or "main.tex")
                content_val = str(ev_data.get("content") or "")
                if target_file == "main.tex":
                    final_main_tex = content_val
                elif target_file == "references.bib":
                    final_bib = content_val
                else:
                    if content_val != subfile_contents.get(target_file):
                        modified_subfiles.add(target_file)
                    subfile_contents[target_file] = content_val
            elif ev_type == "observation":
                obs_name = ev_data.get("name")
                obs_res = ev_data.get("result")
                if obs_name == "run_latex_compiler" and isinstance(obs_res, dict):
                    compile_passed = bool(obs_res.get("success"))
                    diags = obs_res.get("diagnostics") or []
                    logs_txt = str(obs_res.get("logs") or obs_res.get("log") or "")
                    logs_head = logs_txt[:900]
                    logs_tail = logs_txt[-1600:] if len(logs_txt) > 900 else ""
                    box_warnings = [
                        ln.strip()
                        for ln in logs_txt.splitlines()
                        if any(
                            k in ln.lower()
                            for k in ("underfull", "overfull", "warning", "undefined")
                        )
                    ][:10]
                    compiler_diagnostics.append(
                        f"run_latex_compiler(compiler=CLSILatexCompiler, "
                        f"success={compile_passed}): diags={diags[:12]} "
                        f"box_warnings={box_warnings} logs_head={logs_head} "
                        f"logs_tail={logs_tail}"
                    )
                elif obs_name == "inspect_compiler_log" and isinstance(obs_res, dict):
                    tot_err = obs_res.get("total_errors")
                    tot_warn = obs_res.get("total_warnings")
                    log_excerpt = str(obs_res.get("log") or obs_res.get("logs") or "")[:1500]
                    compiler_diagnostics.append(
                        f"inspect_compiler_log(total_errors={tot_err}, total_warnings={tot_warn}): "
                        f"diags={(obs_res.get('diagnostics') or [])[:12]} log={log_excerpt}"
                    )
                elif obs_name == "read_file" and isinstance(obs_res, dict):
                    if obs_res.get("success"):
                        rpath = str(obs_res.get("path") or "")
                        rcontent = str(obs_res.get("content") or "")
                        if (
                            rpath
                            and rpath not in ("main.tex", "references.bib")
                            and rpath not in subfile_contents
                        ):
                            subfile_contents[rpath] = rcontent
                        library_evidence.append(
                            f"read_file({rpath!r}, lines={obs_res.get('total_lines')})"
                        )
                elif obs_name == "query_library_evidence" and isinstance(obs_res, dict):
                    for ev_item in (obs_res.get("evidence") or [])[:12]:
                        if isinstance(ev_item, dict):
                            txt = str(
                                ev_item.get("content")
                                or ev_item.get("excerpt")
                                or ev_item.get("snippet")
                                or ""
                            )
                            if txt:
                                yr = ev_item.get("year")
                                pg = ev_item.get("page_number")
                                meta_s = ", ".join(
                                    x
                                    for x in (
                                        f"year={yr}" if yr is not None else "",
                                        f"p.{pg}" if pg is not None else "",
                                    )
                                    if x
                                )
                                hdr = f"{ev_item.get('document_title', '')}" + (
                                    f", {meta_s}" if meta_s else ""
                                )
                                library_evidence.append(f"({hdr}): {txt[:1600]}")
                elif obs_name == "search_bibtex_keys" and isinstance(obs_res, dict):
                    entries = obs_res.get("entries") or obs_res.get("keys") or []
                    if entries:
                        library_evidence.append(f"search_bibtex_keys: {str(entries)[:800]}")
                elif obs_name == "search_arxiv_live" and isinstance(obs_res, dict):
                    q_str = obs_res.get("query") or ""
                    cnt = obs_res.get("count")
                    papers_list = obs_res.get("papers") or []
                    paper_briefs = [
                        {
                            "title": p.get("title"),
                            "arxiv_id": p.get("arxiv_id"),
                            "bibtex_key": p.get("bibtex_key"),
                        }
                        for p in papers_list[:5]
                        if isinstance(p, dict)
                    ]
                    library_evidence.append(
                        f"search_arxiv_live(query={q_str!r}, count={cnt}): {paper_briefs}"
                    )
            elif ev_type == "compile_attempt":
                compile_attempts = int(ev_data.get("attempt", compile_attempts + 1))
                compile_passed = bool(ev_data.get("success"))
            elif ev_type == "done":
                done_payload = ev_data
                final_answer = str(ev_data.get("final_answer") or "")
                if ev_data.get("main_tex"):
                    final_main_tex = str(ev_data["main_tex"])
                if ev_data.get("bib_content") is not None:
                    final_bib = str(ev_data["bib_content"])
            elif ev_type == "error":
                error_payload = ev_data
        trace_id = get_active_request_trace_id()
    finally:
        reset_request_tracing_context(req_tokens)

    if not final_main_tex and hasattr(db, "get"):
        try:
            draft_after = await db.get(DraftModel, draft_id)
            if draft_after is not None and getattr(draft_after, "content", None):
                final_main_tex = str(draft_after.content)
        except Exception:
            pass

    cite_keys_in_tex: list[str] = []
    for grp in re.findall(r"\\cite[a-zA-Z]*\*?\{([^}]+)\}", final_main_tex or ""):
        for k in grp.split(","):
            ck = k.strip()
            if ck and ck not in cite_keys_in_tex:
                cite_keys_in_tex.append(ck)
    bib_keys = set(re.findall(r"@\w+\s*\{\s*([^,\s]+)", final_bib or ""))
    computed_cite_ratio: float | None = (
        round(sum(1 for k in cite_keys_in_tex if k in bib_keys) / len(cite_keys_in_tex), 4)
        if cite_keys_in_tex
        else None
    )

    latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    evidence_summary = build_writing_judge_evidence(
        compile_attempts=compile_attempts,
        compile_passed=compile_passed,
        compiler_diagnostics=compiler_diagnostics,
        before_main_tex=before_main_tex,
        after_main_tex=final_main_tex,
        references_bib=final_bib,
        library_evidence=library_evidence,
        subfile_contents=subfile_contents,
        before_references_bib=before_bib,
        before_subfiles=dict(initial_subfiles or {}),
        modified_subfiles=modified_subfiles,
        citation_verified_ratio=computed_cite_ratio,
    )
    return {
        "answer": final_answer,
        "done": done_payload,
        "error": error_payload,
        "trace_id": trace_id,
        "session_id": str(thread.id),
        "compile_passed": compile_passed,
        "before_main_tex": before_main_tex,
        "after_main_tex": final_main_tex,
        "main_tex": final_main_tex,
        "bib_content": final_bib,
        "retrieval_count": 1 + len(library_evidence),
        "evidence_summary": evidence_summary,
        "latency_ms": latency_ms,
    }


async def _run_qc_fault_probe(
    probe: GoldenEvalCase,
    ai_tracing: AITracingService,
) -> dict[str, Any]:
    """Execute controlled QC fault probe through real AITracingService 5-stage pipeline."""
    spec = probe.fault_injection or {}
    probe_kind = spec.get("probe_kind")
    cat = probe.expected_qc_error_category or "INTERNAL_EXCEPTION"
    session_id = f"eval-qc-probe-{probe.id}"
    req = httpx.Request("POST", "https://api.openai.com/v1/responses")
    t0 = time.perf_counter()

    req_tokens = set_request_tracing_context(f"eval-probe-{uuid4().hex[:8]}")
    trace_id: str | None = None
    summary: dict[str, Any] = {}
    try:
        with ai_tracing.trace(
            name="reading.chat.turn",
            session_id=session_id,
            user_id="eval-qc-probe",
            metadata={"workspace": "qc_faults", "probe_id": probe.id, "model": probe.model},
            input=probe.prompt,
        ) as root:
            trace_id = resolve_active_trace_id_safe(ai_tracing, root)
            stage_outcomes: dict[str, Any] = {}

            with ai_tracing.span(
                name=QC_STAGE_1_LOAD_MEMORY,
                input={"probe_id": probe.id},
            ) as s1:
                s1.set_output({"memory_mode": "first_turn", "long_term_digest_used": False})
                stage_outcomes[QC_STAGE_1_LOAD_MEMORY] = {
                    "status": "ok",
                    "memory_mode": "first_turn",
                    "long_term_digest_used": False,
                }

            with ai_tracing.span(
                name=QC_STAGE_2_NORMALIZE_QUESTION,
                input={"prompt": probe.prompt},
            ) as s2:
                if (
                    probe_kind == "openai_error"
                    and probe.expected_qc_failed_stage == QC_STAGE_2_NORMALIZE_QUESTION
                ):
                    diag = _build_probe_diagnosis(spec, probe, req)
                    s2.record_qc_failure(diag)
                    stage_outcomes[QC_STAGE_2_NORMALIZE_QUESTION] = diag
                else:
                    s2.set_output({"normalized_query": probe.prompt[:120]})
                    stage_outcomes[QC_STAGE_2_NORMALIZE_QUESTION] = {"status": "ok"}

            with ai_tracing.retriever(
                name=QC_STAGE_3_RETRIEVE_EVIDENCE,
                input={"query": probe.prompt[:120]},
            ) as s3:
                if (
                    probe_kind == "openai_error"
                    and probe.expected_qc_failed_stage == QC_STAGE_3_RETRIEVE_EVIDENCE
                ):
                    diag = _build_probe_diagnosis(spec, probe, req)
                    s3.record_qc_failure(diag)
                    stage_outcomes[QC_STAGE_3_RETRIEVE_EVIDENCE] = diag
                else:
                    ret_cnt = int(spec.get("retrieval_count", 3))
                    s3.set_output({"retrieval_count": ret_cnt})
                    stage_outcomes[QC_STAGE_3_RETRIEVE_EVIDENCE] = {"status": "ok"}

            with ai_tracing.span(
                name=QC_STAGE_4_GENERATE_ANSWER,
                input={"model": probe.model},
            ) as s4:
                if probe_kind == "openai_error" and (
                    probe.expected_qc_failed_stage in (None, QC_STAGE_4_GENERATE_ANSWER)
                ):
                    diag = _build_probe_diagnosis(spec, probe, req)
                    s4.record_qc_failure(diag)
                    root.record_qc_failure(diag)
                    stage_outcomes[QC_STAGE_4_GENERATE_ANSWER] = diag
                else:
                    sim_ans = spec.get("simulated_answer", "Probe output")
                    s4.set_output({"simulated_answer": sim_ans})
                    stage_outcomes[QC_STAGE_4_GENERATE_ANSWER] = {"status": "ok"}

            with ai_tracing.span(
                name=QC_STAGE_5_VERIFY_AND_SAVE,
                input={"probe_id": probe.id},
            ) as s5:
                if probe_kind != "openai_error" and cat in {
                    "HALLUCINATION_OR_UNGROUNDED",
                    "FOLDER_ISOLATION_LEAK",
                    "LATEX_COMPILE_ERROR",
                }:
                    diag = classify_ai_pipeline_error(
                        RuntimeError(str(spec.get("message", cat))),
                        stage=probe.expected_qc_failed_stage or QC_STAGE_5_VERIFY_AND_SAVE,
                        component=str(spec.get("component", "qc_verifier")),
                        fallback_category=cat,
                    )
                    s5.record_qc_failure(diag)
                    stage_outcomes[QC_STAGE_5_VERIFY_AND_SAVE] = diag
                else:
                    s5.set_output({"probe_verified": True})
                    stage_outcomes[QC_STAGE_5_VERIFY_AND_SAVE] = {"status": "ok"}

            summary = finalize_qc_trace_verdict(
                root,
                stage_outcomes=stage_outcomes,
                retrieval_count=int(spec.get("retrieval_count", 3)),
                citation_verified_ratio=spec.get("citation_verified_ratio"),
                memory_retained=spec.get("memory_retained"),
                tool_error_count=int(spec.get("tool_error_count", 0)),
                abstained_cleanly=False,
                answer_preview=str(spec.get("simulated_answer", probe.prompt))[:200],
            )
    finally:
        reset_request_tracing_context(req_tokens)

    return {
        "trace_id": trace_id,
        "session_id": session_id,
        "summary": summary,
        "latency_ms": round((time.perf_counter() - t0) * 1000.0, 1),
    }


def resolve_active_trace_id_safe(ai_tracing: AITracingService, span: Any) -> str | None:
    tid = getattr(span, "trace_id", None)
    if isinstance(tid, str) and tid.strip():
        return tid.strip()
    return ai_tracing.get_current_trace_id(span=span)


def _build_probe_diagnosis(spec: dict[str, Any], probe: GoldenEvalCase, req: httpx.Request) -> Any:
    status_code = int(spec.get("status_code", 500))
    code = spec.get("provider_error_code")
    msg = str(spec.get("message") or probe.prompt)
    resp = httpx.Response(status_code=status_code, request=req)
    body = {"error": {"code": code, "type": code, "message": msg}} if code else None
    exc_cls = spec.get("exception_type")
    if exc_cls == "AuthenticationError":
        exc: Exception = openai.AuthenticationError(msg, response=resp, body=body)
    elif exc_cls == "RateLimitError":
        exc = openai.RateLimitError(msg, response=resp, body=body)
    elif exc_cls == "APITimeoutError":
        exc = openai.APITimeoutError(request=req)
    elif exc_cls == "BadRequestError":
        exc = openai.BadRequestError(msg, response=resp, body=body)
    else:
        exc = RuntimeError(msg)
    return classify_ai_pipeline_error(
        exc,
        stage=probe.expected_qc_failed_stage or QC_STAGE_4_GENERATE_ANSWER,
        component=str(spec.get("component", "llm.response.gpt-6-luna")),
    )


TURN_TIMEOUT_SECONDS = 150.0
JUDGE_TIMEOUT_SECONDS = 90.0


async def _restore_note_states(
    db: AsyncSession,
    saved_note_states: list[tuple[UUID, bool, UUID | None]],
) -> None:
    """Restore detached/document note flags via explicit UPDATE (safe after rollback)."""
    if not saved_note_states:
        return
    try:
        for note_id, orig_detached, orig_doc_id in saved_note_states:
            await db.execute(
                update(ResearchNoteModel)
                .where(ResearchNoteModel.id == note_id)
                .values(
                    is_source_detached=orig_detached,
                    document_id=orig_doc_id,
                )
            )
        await db.commit()
    except Exception:
        await db.rollback()


def _resolve_graph_scoped_folder_id(
    lookup: _CorpusLookup,
    case: GoldenEvalCase,
) -> tuple[UUID | None, str | None]:
    """Resolve folder UUID for folder_isolation cases, failing loudly if missing."""
    if case.category != "folder_isolation":
        return None, None
    if not case.folder_name:
        return None, f"Missing folder_name for folder_isolation case {case.id}."
    folder_id = lookup.resolve_folder_id(case.folder_name)
    if folder_id is None:
        return (
            None,
            f"Could not resolve folder '{case.folder_name}' for folder_isolation case {case.id}.",
        )
    return folder_id, None


async def run_live_evaluation(
    *,
    email: str = DEFAULT_USER_EMAIL,
    suite: str = "all",
    save_review_artifacts: bool = False,
    verify_langfuse: bool = False,
    model_override: str | None = None,
    case_ids: set[str] | None = None,
) -> EvalRunReport:
    """Execute Tier-2 live evaluation across selected suites and write MD + JSON scorecards."""
    pack = load_golden_suites(suite)
    ai_tracing = get_ai_tracing_service()
    judge_client = create_async_openai_client(timeout=90.0, max_retries=3, use_pool=False)
    results: list[CaseEvalResult] = []
    pending_audits: list[tuple[int, dict[str, Any]]] = []

    def _matches_filter(item_id: str) -> bool:
        return not case_ids or item_id in case_ids

    def _queue_audit(result_idx: int, **kwargs: Any) -> None:
        if verify_langfuse and kwargs.get("trace_id"):
            pending_audits.append((result_idx, kwargs))

    def _write_report_files(snapshot_results: list[CaseEvalResult]) -> EvalRunReport:
        rep = EvalRunReport(
            run_timestamp=datetime.now(UTC).isoformat(),
            user_email=email,
            suite=suite,
            total_checkpoints=len(snapshot_results),
            passed_count=sum(1 for r in snapshot_results if r.status == "PASS"),
            warn_count=sum(1 for r in snapshot_results if r.status == "WARN"),
            failed_count=sum(1 for r in snapshot_results if r.status == "FAIL"),
            results=snapshot_results,
        )
        REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        (REPORTS_DIR / "latest_4ai_eval.json").write_text(
            rep.model_dump_json(indent=2), encoding="utf-8"
        )
        (REPORTS_DIR / "latest_4ai_eval.md").write_text(
            render_eval_report_markdown(rep), encoding="utf-8"
        )
        return rep

    def _record_result(res: CaseEvalResult, audit_kwargs: dict[str, Any] | None = None) -> None:
        idx = len(results)
        results.append(res)
        print(
            f"[eval] {res.case_id} ({res.suite}/{res.model}) -> {res.status} "
            f"[{res.latency_ms or 0:.0f}ms]",
            flush=True,
        )
        if audit_kwargs:
            _queue_audit(idx, **audit_kwargs)

    selected_suites = (
        {"reading", "notes", "graph", "writing", "memory", "qc_faults"}
        if suite == "all"
        else {suite}
    )

    try:
        return await _run_live_eval_body(
            email=email,
            suite=suite,
            save_review_artifacts=save_review_artifacts,
            verify_langfuse=verify_langfuse,
            model_override=model_override,
            case_ids=case_ids,
            pack=pack,
            ai_tracing=ai_tracing,
            judge_client=judge_client,
            results=results,
            pending_audits=pending_audits,
            selected_suites=selected_suites,
            _matches_filter=_matches_filter,
            _write_report_files=_write_report_files,
            _record_result=_record_result,
        )
    finally:
        if hasattr(judge_client, "close"):
            await judge_client.close()


@dataclass
class MemoryChainContext:
    """Plain-ID container for a multi-turn memory chain (safe across per-turn AsyncSessions)."""

    chain: GoldenMultiTurnChain
    used_model: str
    user_id: UUID
    user_email: str
    doc_ids: list[UUID]
    session_id: UUID
    thread_id: UUID
    draft_id: UUID | None = None
    chain_note_ids: list[str] = field(default_factory=list)
    cleanup_session_id: UUID | None = None
    cleanup_reading_thread_id: UUID | None = None
    cleanup_draft_id: UUID | None = None


async def cleanup_eval_qc_artifacts_for_user(
    email: str,
    suites: set[str],
) -> None:
    """Remove prior `[Eval QC]` artifacts for selected suites in an isolated DB session."""
    async with AsyncSessionLocal() as db:
        user = (
            await db.execute(select(UserModel).where(UserModel.email == email))
        ).scalar_one_or_none()
        if user is not None:
            await _cleanup_eval_qc_artifacts(db, user.id, suites)


async def prepare_notes_case_fixtures(
    db: AsyncSession,
    lookup: _CorpusLookup,
    case: GoldenEvalCase,
) -> tuple[
    list[str],
    list[ResearchNoteModel],
    UUID | None,
    StudyLessonModel | None,
    SynthesisConfigRequest | None,
    list[UUID],
    list[UUID],
]:
    """Provision ephemeral note/lesson fixtures and isolated detached clones for a Notes case."""
    fix = case.note_fixture or {}
    lfix = case.lesson_fixture or {}
    temp_note_ids: list[UUID] = []
    temp_lesson_ids: list[UUID] = []
    doc_ids = lookup.resolve_doc_ids(case.arxiv_ids, case.paper_titles)

    if fix.get("ephemeral_synthetic_note"):
        target_doc_id = doc_ids[0] if doc_ids else None
        temp_note = ResearchNoteModel(
            id=uuid4(),
            user_id=lookup.user.id,
            document_id=target_doc_id,
            page_number=int(fix.get("page_number") or 1),
            selected_text=str(fix.get("selected_text") or ""),
            user_note=str(fix.get("user_note") or ""),
            tags=["eval-ephemeral"],
            frozen_snapshot={},
            is_source_detached=bool(fix.get("is_source_detached", False)),
        )
        db.add(temp_note)
        await db.commit()
        temp_note_ids.append(temp_note.id)
        notes_for_turn = [temp_note]
    elif fix.get("is_source_detached"):
        matched = lookup.resolve_notes_for_case(case)
        notes_for_turn = []
        for src in matched:
            snapshot = dict(getattr(src, "frozen_snapshot", None) or {})
            src_doc = lookup.docs_by_id.get(src.document_id) if src.document_id else None
            if src_doc is not None:
                snapshot.setdefault("document_title", getattr(src_doc, "title", None))
                snapshot.setdefault("authors", list(getattr(src_doc, "authors", None) or []))
                snapshot.setdefault("year", getattr(src_doc, "publication_year", None))
            if getattr(src, "selected_text", None):
                snapshot.setdefault("quote_text", src.selected_text)
            clone = ResearchNoteModel(
                id=uuid4(),
                user_id=lookup.user.id,
                document_id=None,
                chunk_id=None,
                highlight_color=getattr(src, "highlight_color", "amber"),
                selected_text=str(getattr(src, "selected_text", "") or ""),
                bounding_boxes=list(getattr(src, "bounding_boxes", None) or []),
                page_number=int(getattr(src, "page_number", 1) or 1),
                user_note=getattr(src, "user_note", None),
                tags=list(getattr(src, "tags", None) or []),
                frozen_snapshot=snapshot,
                is_source_detached=True,
            )
            db.add(clone)
            temp_note_ids.append(clone.id)
            notes_for_turn.append(clone)
        if temp_note_ids:
            await db.commit()
    else:
        matched_ids = [n.id for n in lookup.resolve_notes_for_case(case)]
        if matched_ids:
            fetched = (
                (
                    await db.execute(
                        select(ResearchNoteModel).where(ResearchNoteModel.id.in_(matched_ids))
                    )
                )
                .scalars()
                .all()
            )
            by_id = {n.id: n for n in fetched}
            notes_for_turn = [by_id[nid] for nid in matched_ids if nid in by_id]
        else:
            notes_for_turn = []

    selected_note_ids = [str(n.id) for n in notes_for_turn]

    active_lesson: StudyLessonModel | None = None
    active_lesson_id: UUID | None = None
    if lfix.get("ephemeral_lesson"):
        temp_lesson = StudyLessonModel(
            id=uuid4(),
            user_id=lookup.user.id,
            title=str(lfix.get("title") or f"[Eval Temp] {case.id}"),
            format_type=str(lfix.get("format_type") or "custom"),
            markdown_content=str(lfix.get("markdown_content") or ""),
            source_note_ids=selected_note_ids,
            source_document_ids=[str(did) for did in doc_ids],
            source_attributions=[],
        )
        db.add(temp_lesson)
        await db.commit()
        temp_lesson_ids.append(temp_lesson.id)
        active_lesson = temp_lesson
        active_lesson_id = temp_lesson.id
    elif lfix:
        matched_lesson = lookup.resolve_lesson_for_case(case)
        if matched_lesson is not None:
            active_lesson = await db.get(StudyLessonModel, matched_lesson.id)
            active_lesson_id = matched_lesson.id

    synth_cfg: SynthesisConfigRequest | None = None
    if fix.get("synthesis_format"):
        raw_fmt = str(fix["synthesis_format"]).strip()
        mapped_fmt = {"quiz": "active_recall"}.get(raw_fmt, raw_fmt)
        synth_cfg = SynthesisConfigRequest(
            format_type=mapped_fmt,
            depth=str(fix.get("depth") or "balanced"),
            language=str(fix.get("language") or "auto"),
            custom_focus=fix.get("custom_focus"),
        )

    return (
        selected_note_ids,
        notes_for_turn,
        active_lesson_id,
        active_lesson,
        synth_cfg,
        temp_note_ids,
        temp_lesson_ids,
    )


async def cleanup_notes_case_fixtures(
    db: AsyncSession,
    temp_note_ids: list[UUID],
    temp_lesson_ids: list[UUID],
) -> None:
    """Delete ephemeral notes, detached clones, and ephemeral lessons safely after any outcome."""
    if not temp_note_ids and not temp_lesson_ids:
        return
    try:
        await db.rollback()
    except Exception:
        pass
    try:
        if temp_note_ids:
            await db.execute(
                delete(ResearchNoteModel).where(ResearchNoteModel.id.in_(temp_note_ids))
            )
        if temp_lesson_ids:
            await db.execute(
                delete(StudyLessonModel).where(StudyLessonModel.id.in_(temp_lesson_ids))
            )
        await db.commit()
    except Exception:
        await db.rollback()


async def _delete_eval_records(
    db: AsyncSession,
    *,
    reading_thread_id: UUID | None = None,
    session_id: UUID | None = None,
    draft_id: UUID | None = None,
) -> None:
    """Explicitly delete temporary eval DB records without relying on dirty ORM state."""
    try:
        await db.rollback()
    except Exception:
        pass
    try:
        if reading_thread_id is not None:
            await db.execute(
                delete(SessionThreadModel).where(SessionThreadModel.id == reading_thread_id)
            )
        if session_id is not None:
            await db.execute(
                delete(ResearchSessionModel).where(ResearchSessionModel.id == session_id)
            )
        if draft_id is not None:
            await db.execute(delete(DraftModel).where(DraftModel.id == draft_id))
        await db.commit()
    except Exception:
        await db.rollback()


async def execute_single_eval_case(
    case: GoldenEvalCase,
    *,
    lookup: _CorpusLookup,
    ai_tracing: AITracingService,
    judge_client: Any,
    model_override: str | None = None,
    save_review_artifacts: bool = False,
) -> tuple[CaseEvalResult, dict[str, Any] | None]:
    """Execute one single-turn golden case inside its own isolated AsyncSessionLocal()."""
    used_model = model_override or case.model

    if case.suite == "qc_faults":
        try:
            async with asyncio.timeout(TURN_TIMEOUT_SECONDS):
                probe_out = await _run_qc_fault_probe(case, ai_tracing)
            summary = probe_out["summary"]
            verdict_ok = summary.get("qc_verdict") == case.expected_qc_verdict
            cat_ok = summary.get("qc_error_category") == case.expected_qc_error_category
            scrub_ok = "sk-proj-leaked-probe-key" not in json.dumps(summary)
            ok = verdict_ok and cat_ok and scrub_ok
            fail_reason = None
            if not ok:
                reasons: list[str] = []
                if not verdict_ok:
                    reasons.append(
                        f"verdict {summary.get('qc_verdict')} != {case.expected_qc_verdict}"
                    )
                if not cat_ok:
                    actual_cat = summary.get("qc_error_category")
                    expected_cat = case.expected_qc_error_category
                    reasons.append(f"category {actual_cat} != {expected_cat}")
                if not scrub_ok:
                    reasons.append("secret leaked in summary")
                fail_reason = "; ".join(reasons)

            return (
                CaseEvalResult(
                    case_id=case.id,
                    suite="qc_faults",
                    workspace="qc_faults",
                    title=case.title,
                    model=used_model,
                    status="PASS" if ok else "FAIL",
                    session_id=probe_out["session_id"],
                    trace_id=probe_out["trace_id"],
                    latency_ms=probe_out["latency_ms"],
                    answer_preview=str(summary.get("qc_human_diagnosis") or "")[:240],
                    failure_reason=fail_reason,
                ),
                {
                    "trace_id": probe_out["trace_id"],
                    "session_id": probe_out["session_id"],
                    "expected_qc_verdict": case.expected_qc_verdict,
                    "expected_qc_error_category": case.expected_qc_error_category,
                    "expected_root_name": "reading.chat.turn",
                },
            )
        except Exception as exc:
            return (
                CaseEvalResult(
                    case_id=case.id,
                    suite="qc_faults",
                    workspace="qc_faults",
                    title=case.title,
                    model=used_model,
                    status="FAIL",
                    failure_reason=f"{type(exc).__name__}: {exc}",
                ),
                None,
            )

    try:
        async with AsyncSessionLocal() as db:
            session_id: UUID | None = None
            reading_thread_id: UUID | None = None
            draft_id: UUID | None = None
            temp_note_ids: list[UUID] = []
            temp_lesson_ids: list[UUID] = []

            try:
                worker_user = await db.get(UserModel, lookup.user.id)
                if worker_user is None:
                    return (
                        CaseEvalResult(
                            case_id=case.id,
                            suite=case.suite,
                            workspace=case.workspace,
                            title=case.title,
                            model=used_model,
                            status="FAIL",
                            failure_reason=(
                                f"User {lookup.user.id} not found in worker DB session."
                            ),
                        ),
                        None,
                    )

                if case.suite == "reading":
                    doc_ids = lookup.resolve_doc_ids(case.arxiv_ids, case.paper_titles)
                    if not doc_ids:
                        return (
                            CaseEvalResult(
                                case_id=case.id,
                                suite="reading",
                                workspace="reading",
                                title=case.title,
                                model=used_model,
                                status="FAIL",
                                failure_reason=(
                                    f"Could not resolve documents for {case.arxiv_ids}"
                                ),
                            ),
                            None,
                        )
                    label = (
                        "[Eval QC] Reading 5-Paper Scaling"
                        if len(doc_ids) == 5
                        else f"[Eval QC] Reading {case.id}"
                    )
                    session_obj = ResearchSessionModel(
                        id=uuid4(),
                        user_id=worker_user.id,
                        title=f"{label} ({case.id})" if len(doc_ids) == 5 else label,
                        workspace_type="reading",
                        active_document_id=doc_ids[0],
                    )
                    db.add(session_obj)
                    await db.flush()
                    for order_idx, did in enumerate(doc_ids[:5]):
                        db.add(
                            SessionDocumentModel(
                                session_id=session_obj.id,
                                document_id=did,
                                display_order=order_idx,
                            )
                        )
                    thread = SessionThreadModel(
                        id=uuid4(),
                        session_id=session_obj.id,
                        user_id=worker_user.id,
                        title=f"{case.id}: {case.title[:80]}",
                    )
                    db.add(thread)
                    await db.commit()
                    session_id = session_obj.id
                    reading_thread_id = thread.id

                    async with asyncio.timeout(TURN_TIMEOUT_SECONDS):
                        run_out = await _run_reading_turn(
                            db=db,
                            user_id=worker_user.id,
                            session_id=session_obj.id,
                            thread_id=thread.id,
                            prompt=case.prompt,
                            model=used_model,
                            doc_ids=doc_ids,
                            ai_tracing=ai_tracing,
                        )
                    expected_root_name = "reading.chat.turn"
                    extra_meta: dict[str, Any] = {}

                elif case.suite == "notes":
                    thread_obj = ResearchSessionModel(
                        id=uuid4(),
                        user_id=worker_user.id,
                        title=f"[Eval QC] Notes Dual-Layer Studio - {case.id}",
                        workspace_type="notes",
                    )
                    db.add(thread_obj)
                    await db.commit()
                    session_id = thread_obj.id

                    (
                        selected_note_ids,
                        notes_for_turn,
                        active_lesson_id,
                        active_lesson,
                        synth_cfg,
                        temp_note_ids,
                        temp_lesson_ids,
                    ) = await prepare_notes_case_fixtures(db, lookup, case)

                    async with asyncio.timeout(TURN_TIMEOUT_SECONDS):
                        run_out = await _run_notes_turn(
                            db=db,
                            user_id=worker_user.id,
                            thread_id=thread_obj.id,
                            prompt=case.prompt,
                            model=used_model,
                            selected_note_ids=selected_note_ids,
                            synthesis_config=synth_cfg,
                            ai_tracing=ai_tracing,
                            notes=notes_for_turn,
                            active_lesson_id=active_lesson_id,
                            active_lesson=active_lesson,
                        )
                    expected_root_name = "notes.study.turn"
                    extra_meta = {}

                elif case.suite == "graph":
                    scoped_folder_id, folder_err = _resolve_graph_scoped_folder_id(lookup, case)
                    if folder_err:
                        return (
                            CaseEvalResult(
                                case_id=case.id,
                                suite="graph",
                                workspace="graph",
                                title=case.title,
                                model=used_model,
                                status="FAIL",
                                failure_reason=folder_err,
                            ),
                            None,
                        )
                    thread_obj = ResearchSessionModel(
                        id=uuid4(),
                        user_id=worker_user.id,
                        folder_id=scoped_folder_id,
                        title=f"[Eval QC] Graph 100-Paper Needle & Alias - {case.id}",
                        workspace_type="graph",
                    )
                    db.add(thread_obj)
                    await db.commit()
                    session_id = thread_obj.id

                    async with asyncio.timeout(TURN_TIMEOUT_SECONDS):
                        run_out = await _run_graph_turn(
                            db=db,
                            user=worker_user,
                            thread_id=thread_obj.id,
                            prompt=case.prompt,
                            model=used_model,
                            folder_id=scoped_folder_id,
                            ai_tracing=ai_tracing,
                        )
                    expected_root_name = "graph.assistant.turn"
                    extra_meta = {}

                elif case.suite == "writing":
                    fix = case.latex_fixture or {}
                    template_draft = lookup.resolve_template_draft(fix.get("draft_title"))
                    base_tex = (
                        fix.get("broken_tex")
                        or fix.get("healed_tex")
                        or (
                            template_draft.content
                            if template_draft
                            else (
                                "\\documentclass{article}\n\\begin{document}\n"
                                "Draft.\n\\end{document}\n"
                            )
                        )
                    )
                    if fix.get("section_a") and fix.get("section_b"):
                        base_tex = (
                            "\\documentclass{article}\n\\begin{document}\n"
                            f"\\section*{{Abstract}}\n{fix['section_a']}\n"
                            f"\\section{{Results}}\n{fix['section_b']}\n"
                            "\\end{document}\n"
                        )
                    base_bib = (
                        fix.get("bib_content")
                        if fix.get("bib_content") is not None
                        else (template_draft.bib_content if template_draft else "")
                    )
                    eval_draft = DraftModel(
                        id=uuid4(),
                        user_id=worker_user.id,
                        title=f"[Eval QC] Writing Co-Author & Compile ({case.id})",
                        content=base_tex,
                        bib_content=base_bib,
                        format="latex",
                        template="article",
                        version=1,
                    )
                    db.add(eval_draft)
                    await db.flush()
                    eval_thread = ResearchSessionModel(
                        id=uuid4(),
                        user_id=worker_user.id,
                        draft_id=eval_draft.id,
                        title=f"[Eval QC] Writing Co-Author & Compile ({case.id})",
                        workspace_type="writing",
                    )
                    db.add(eval_thread)
                    await db.commit()
                    draft_id = eval_draft.id
                    session_id = eval_thread.id

                    draft_svc = DraftService(db=db, ai_tracing=ai_tracing)
                    initial_subfiles: dict[str, str] = {}
                    for asset_spec in fix.get("assets") or []:
                        fname = str(asset_spec["filename"])
                        acontent_str = str(asset_spec["content"])
                        initial_subfiles[fname] = acontent_str
                        await draft_svc.create_asset(
                            user_id=worker_user.id,
                            draft_id=eval_draft.id,
                            request=CreateDraftAssetRequest(
                                filename=fname,
                                asset_type="supplementary" if fname.endswith(".tex") else "style",
                                content_base64=base64.b64encode(
                                    acontent_str.encode("utf-8")
                                ).decode("ascii"),
                            ),
                            user_email=worker_user.email,
                        )

                    async with asyncio.timeout(TURN_TIMEOUT_SECONDS):
                        run_out = await _run_writing_turn(
                            db=db,
                            user=worker_user,
                            draft_id=eval_draft.id,
                            thread=eval_thread,
                            prompt=case.prompt,
                            model=used_model,
                            ai_tracing=ai_tracing,
                            current_content=base_tex,
                            current_bib_content=base_bib,
                            initial_subfiles=initial_subfiles,
                        )
                    expected_root_name = "writing.coauthor.turn"
                    extra_meta = {"compile_passed": run_out.get("compile_passed")}

                else:
                    raise ValueError(f"Unsupported single-turn suite {case.suite!r}")

                async with asyncio.timeout(JUDGE_TIMEOUT_SECONDS):
                    judge = await evaluate_with_llm_judge(
                        case=case,
                        answer=run_out["answer"],
                        retrieved_evidence=run_out["evidence_summary"],
                        trace_id=run_out["trace_id"],
                        session_id=run_out["session_id"],
                        judge_client=judge_client,
                        ai_tracing=ai_tracing,
                    )

                status = judge.verdict
                fail_reason = None if status == "PASS" else judge.rationale
                if (
                    case.suite == "writing"
                    and (case.latex_fixture or {}).get("expected_compile_success")
                    and run_out.get("compile_passed") is False
                ):
                    status = "FAIL"
                    fail_reason = "CLSI compilation failed when expected_compile_success=True."

                return (
                    CaseEvalResult(
                        case_id=case.id,
                        suite=case.suite,
                        workspace=case.workspace,
                        title=case.title,
                        model=used_model,
                        status=status,
                        session_id=run_out["session_id"],
                        trace_id=run_out["trace_id"],
                        latency_ms=run_out["latency_ms"],
                        retrieval_count=run_out["retrieval_count"],
                        answer_preview=run_out["answer"][:240],
                        judge=judge,
                        failure_reason=fail_reason,
                        extra=extra_meta,
                    ),
                    {
                        "trace_id": run_out["trace_id"],
                        "session_id": run_out["session_id"],
                        "expected_memory_mode": "first_turn",
                        "expected_long_term_digest_used": False,
                        "expected_qc_verdict": case.expected_qc_verdict,
                        "expected_root_name": expected_root_name,
                    },
                )
            except Exception as exc:
                await db.rollback()
                sid = reading_thread_id or session_id
                active_sid = str(sid) if sid else None
                return (
                    CaseEvalResult(
                        case_id=case.id,
                        suite=case.suite,
                        workspace=case.workspace,
                        title=case.title,
                        model=used_model,
                        status="FAIL",
                        session_id=active_sid,
                        failure_reason=f"{type(exc).__name__}: {exc}",
                    ),
                    None,
                )
            finally:
                await cleanup_notes_case_fixtures(db, temp_note_ids, temp_lesson_ids)
                if not save_review_artifacts:
                    await _delete_eval_records(
                        db,
                        reading_thread_id=reading_thread_id,
                        session_id=session_id,
                        draft_id=draft_id,
                    )
    except Exception as exc:
        return (
            CaseEvalResult(
                case_id=case.id,
                suite=case.suite,
                workspace=case.workspace,
                title=case.title,
                model=used_model,
                status="FAIL",
                failure_reason=f"DB session lifecycle error ({type(exc).__name__}: {exc})",
            ),
            None,
        )


async def init_memory_chain_context(
    chain: GoldenMultiTurnChain,
    *,
    lookup: _CorpusLookup,
    model_override: str | None = None,
) -> MemoryChainContext:
    """Create DB session/thread/draft scaffolding for one multi-turn memory chain."""
    used_model = model_override or chain.model
    doc_ids = lookup.resolve_doc_ids(chain.arxiv_ids, chain.paper_titles)
    async with AsyncSessionLocal() as db:
        if chain.workspace == "reading":
            session_obj = ResearchSessionModel(
                id=uuid4(),
                user_id=lookup.user.id,
                title=f"[Eval QC] Reading Multi-Turn Memory ({chain.id})",
                workspace_type="reading",
                active_document_id=doc_ids[0] if doc_ids else None,
            )
            db.add(session_obj)
            await db.flush()
            for idx, did in enumerate(doc_ids[:5]):
                db.add(
                    SessionDocumentModel(
                        session_id=session_obj.id,
                        document_id=did,
                        display_order=idx,
                    )
                )
            reading_thread = SessionThreadModel(
                id=uuid4(),
                session_id=session_obj.id,
                user_id=lookup.user.id,
                title=f"[Eval QC] Reading Multi-Turn Memory ({chain.id})",
            )
            db.add(reading_thread)
            await db.commit()
            return MemoryChainContext(
                chain=chain,
                used_model=used_model,
                user_id=lookup.user.id,
                user_email=lookup.user.email,
                doc_ids=doc_ids,
                session_id=session_obj.id,
                thread_id=reading_thread.id,
                cleanup_session_id=session_obj.id,
                cleanup_reading_thread_id=reading_thread.id,
            )

        if chain.workspace == "writing":
            tpl = lookup.resolve_template_draft(chain.draft_title)
            writing_draft = DraftModel(
                id=uuid4(),
                user_id=lookup.user.id,
                title=f"[Eval QC] Writing Multi-Turn Memory ({chain.id})",
                content=(
                    tpl.content
                    if tpl
                    else (
                        "\\documentclass{article}\n\\begin{document}\n"
                        "Memory chain.\n\\end{document}\n"
                    )
                ),
                bib_content=tpl.bib_content if tpl else "",
                format="latex",
                template="article",
                version=1,
            )
            db.add(writing_draft)
            await db.flush()
            session_obj = ResearchSessionModel(
                id=uuid4(),
                user_id=lookup.user.id,
                draft_id=writing_draft.id,
                title=f"[Eval QC] Writing Multi-Turn Memory ({chain.id})",
                workspace_type="writing",
            )
            db.add(session_obj)
            await db.commit()
            return MemoryChainContext(
                chain=chain,
                used_model=used_model,
                user_id=lookup.user.id,
                user_email=lookup.user.email,
                doc_ids=doc_ids,
                session_id=session_obj.id,
                thread_id=session_obj.id,
                draft_id=writing_draft.id,
                cleanup_session_id=session_obj.id,
                cleanup_draft_id=writing_draft.id,
            )

        ws_title = (
            f"[Eval QC] Notes Multi-Turn Memory ({chain.id})"
            if chain.workspace == "notes"
            else f"[Eval QC] Graph Multi-Turn Memory ({chain.id})"
        )
        session_obj = ResearchSessionModel(
            id=uuid4(),
            user_id=lookup.user.id,
            title=ws_title,
            workspace_type=chain.workspace,
        )
        db.add(session_obj)
        await db.commit()

        chain_note_ids: list[str] = []
        if chain.workspace == "notes":
            for nid_doc in doc_ids:
                for n in lookup.notes:
                    if n.document_id == nid_doc:
                        chain_note_ids.append(str(n.id))
                        break

        return MemoryChainContext(
            chain=chain,
            used_model=used_model,
            user_id=lookup.user.id,
            user_email=lookup.user.email,
            doc_ids=doc_ids,
            session_id=session_obj.id,
            thread_id=session_obj.id,
            chain_note_ids=chain_note_ids,
            cleanup_session_id=session_obj.id,
        )


async def execute_memory_chain_turn(
    ctx: MemoryChainContext,
    cp: GoldenMemoryTurnCheckpoint,
    *,
    ai_tracing: AITracingService,
    judge_client: Any,
) -> tuple[CaseEvalResult, dict[str, Any] | None]:
    """Execute one sequential turn inside a memory chain using a fresh AsyncSessionLocal()."""
    root_name_map = {
        "reading": "reading.chat.turn",
        "notes": "notes.study.turn",
        "graph": "graph.assistant.turn",
        "writing": "writing.coauthor.turn",
    }
    try:
        async with AsyncSessionLocal() as db:
            try:
                worker_user = await db.get(UserModel, ctx.user_id)
                if worker_user is None:
                    raise RuntimeError(
                        f"User {ctx.user_id} not found for memory chain turn {cp.id}"
                    )

                async with asyncio.timeout(TURN_TIMEOUT_SECONDS):
                    if ctx.chain.workspace == "reading":
                        run_out = await _run_reading_turn(
                            db=db,
                            user_id=ctx.user_id,
                            session_id=ctx.session_id,
                            thread_id=ctx.thread_id,
                            prompt=cp.prompt,
                            model=ctx.used_model,
                            doc_ids=ctx.doc_ids,
                            ai_tracing=ai_tracing,
                        )
                    elif ctx.chain.workspace == "notes":
                        note_uuids = [UUID(nid) for nid in ctx.chain_note_ids]
                        chain_notes: list[ResearchNoteModel] = []
                        if note_uuids:
                            fetched = (
                                (
                                    await db.execute(
                                        select(ResearchNoteModel).where(
                                            ResearchNoteModel.id.in_(note_uuids)
                                        )
                                    )
                                )
                                .scalars()
                                .all()
                            )
                            by_id = {str(n.id): n for n in fetched}
                            chain_notes = [by_id[nid] for nid in ctx.chain_note_ids if nid in by_id]
                        run_out = await _run_notes_turn(
                            db=db,
                            user_id=ctx.user_id,
                            thread_id=ctx.thread_id,
                            prompt=cp.prompt,
                            model=ctx.used_model,
                            selected_note_ids=ctx.chain_note_ids,
                            synthesis_config=None,
                            ai_tracing=ai_tracing,
                            notes=chain_notes,
                        )
                    elif ctx.chain.workspace == "graph":
                        run_out = await _run_graph_turn(
                            db=db,
                            user=worker_user,
                            thread_id=ctx.thread_id,
                            prompt=cp.prompt,
                            model=ctx.used_model,
                            folder_id=None,
                            ai_tracing=ai_tracing,
                        )
                    else:
                        assert ctx.draft_id is not None
                        session_obj = await db.get(ResearchSessionModel, ctx.session_id)
                        if session_obj is None:
                            raise RuntimeError(f"Writing session {ctx.session_id} missing.")
                        run_out = await _run_writing_turn(
                            db=db,
                            user=worker_user,
                            draft_id=ctx.draft_id,
                            thread=session_obj,
                            prompt=cp.prompt,
                            model=ctx.used_model,
                            ai_tracing=ai_tracing,
                        )

                async with asyncio.timeout(JUDGE_TIMEOUT_SECONDS):
                    judge = await evaluate_with_llm_judge(
                        checkpoint=cp,
                        chain=ctx.chain,
                        answer=run_out["answer"],
                        retrieved_evidence=run_out["evidence_summary"],
                        trace_id=run_out["trace_id"],
                        session_id=run_out["session_id"],
                        judge_client=judge_client,
                        ai_tracing=ai_tracing,
                    )

                status = judge.verdict
                fail_reason = None if status == "PASS" else judge.rationale
                extra_meta: dict[str, Any] = {}
                if cp.phase == "long_term_compaction":
                    db_rec = (
                        await db.get(SessionThreadModel, ctx.thread_id)
                        if ctx.chain.workspace == "reading"
                        else await db.get(ResearchSessionModel, ctx.thread_id)
                    )
                    if db_rec is not None:
                        await db.refresh(db_rec)
                    db_summary = (getattr(db_rec, "memory_summary", None) or "").strip()
                    db_turn_cnt = int(getattr(db_rec, "memory_summary_turn_count", 0) or 0)
                    min_turns = 6 if cp.turn_number >= 11 else (5 if cp.turn_number == 10 else 1)
                    compaction_ok = bool(db_summary) and db_turn_cnt >= min_turns
                    extra_meta["db_memory_summary_turn_count"] = db_turn_cnt
                    extra_meta["db_memory_compacted"] = compaction_ok
                    if not compaction_ok:
                        status = "FAIL"
                        comp_err = (
                            "DB long-term compaction failed "
                            f"(memory_summary_turn_count={db_turn_cnt}, expected>={min_turns}, "
                            f"has_summary={bool(db_summary)})."
                        )
                        fail_reason = f"{fail_reason} | {comp_err}" if fail_reason else comp_err

                return (
                    CaseEvalResult(
                        case_id=cp.id,
                        suite="memory",
                        workspace=ctx.chain.workspace,
                        title=f"{ctx.chain.title} — Turn {cp.turn_number}",
                        model=ctx.used_model,
                        status=status,
                        turn_number=cp.turn_number,
                        session_id=run_out["session_id"],
                        trace_id=run_out["trace_id"],
                        latency_ms=run_out["latency_ms"],
                        retrieval_count=run_out["retrieval_count"],
                        answer_preview=run_out["answer"][:240],
                        judge=judge,
                        failure_reason=fail_reason,
                        extra=extra_meta,
                    ),
                    {
                        "trace_id": run_out["trace_id"],
                        "session_id": run_out["session_id"],
                        "expected_memory_mode": cp.expected_memory_mode,
                        "expected_long_term_digest_used": cp.expected_long_term_digest_used,
                        "expected_qc_verdict": "PASS",
                        "expected_root_name": root_name_map[ctx.chain.workspace],
                    },
                )
            except Exception as exc:
                await db.rollback()
                return (
                    CaseEvalResult(
                        case_id=cp.id,
                        suite="memory",
                        workspace=ctx.chain.workspace,
                        title=f"{ctx.chain.title} — Turn {cp.turn_number}",
                        model=ctx.used_model,
                        status="FAIL",
                        turn_number=cp.turn_number,
                        session_id=str(ctx.thread_id),
                        failure_reason=f"{type(exc).__name__}: {exc}",
                    ),
                    None,
                )
    except Exception as exc:
        return (
            CaseEvalResult(
                case_id=cp.id,
                suite="memory",
                workspace=ctx.chain.workspace,
                title=f"{ctx.chain.title} — Turn {cp.turn_number}",
                model=ctx.used_model,
                status="FAIL",
                turn_number=cp.turn_number,
                session_id=str(ctx.thread_id),
                failure_reason=f"DB session lifecycle error ({type(exc).__name__}: {exc})",
            ),
            None,
        )


async def cleanup_memory_chain_context(
    ctx: MemoryChainContext,
    *,
    save_review_artifacts: bool = False,
) -> None:
    """Clean up temporary DB records created for a memory chain."""
    if save_review_artifacts:
        return
    try:
        async with AsyncSessionLocal() as db:
            await _delete_eval_records(
                db,
                reading_thread_id=ctx.cleanup_reading_thread_id,
                session_id=ctx.cleanup_session_id,
                draft_id=ctx.cleanup_draft_id,
            )
    except Exception:
        pass


async def _run_live_eval_body(
    *,
    email: str,
    suite: str,
    save_review_artifacts: bool,
    verify_langfuse: bool,
    model_override: str | None,
    case_ids: set[str] | None,
    pack: Any,
    ai_tracing: AITracingService,
    judge_client: Any,
    results: list[CaseEvalResult],
    pending_audits: list[tuple[int, dict[str, Any]]],
    selected_suites: set[str],
    _matches_filter: Callable[[str], bool],
    _write_report_files: Callable[[list[CaseEvalResult]], EvalRunReport],
    _record_result: Callable[[CaseEvalResult, dict[str, Any] | None], None],
) -> EvalRunReport:
    lookup = await load_live_corpus_lookup(email)
    if save_review_artifacts and not case_ids:
        await cleanup_eval_qc_artifacts_for_user(email, selected_suites)

    for suite_key in ("reading", "notes", "graph", "writing"):
        suite_cases = [c for c in pack.by_suite(suite_key) if _matches_filter(c.id)]
        for case in suite_cases:
            res, audit_kw = await execute_single_eval_case(
                case,
                lookup=lookup,
                ai_tracing=ai_tracing,
                judge_client=judge_client,
                model_override=model_override,
                save_review_artifacts=save_review_artifacts,
            )
            _record_result(res, audit_kw)
        if suite_cases:
            _write_report_files(results)

    memory_chains = [
        ch
        for ch in pack.memory_chains
        if not case_ids or any(cp.id in case_ids for cp in ch.turns) or ch.id in case_ids
    ]
    for chain in memory_chains:
        ctx = await init_memory_chain_context(
            chain,
            lookup=lookup,
            model_override=model_override,
        )
        try:
            for cp in chain.turns:
                res, audit_kw = await execute_memory_chain_turn(
                    ctx,
                    cp,
                    ai_tracing=ai_tracing,
                    judge_client=judge_client,
                )
                _record_result(res, audit_kw)
        finally:
            await cleanup_memory_chain_context(ctx, save_review_artifacts=save_review_artifacts)
    if memory_chains:
        _write_report_files(results)

    for probe in [p for p in pack.by_suite("qc_faults") if _matches_filter(p.id)]:
        res, audit_kw = await execute_single_eval_case(
            probe,
            lookup=lookup,
            ai_tracing=ai_tracing,
            judge_client=judge_client,
            model_override=model_override,
            save_review_artifacts=save_review_artifacts,
        )
        _record_result(res, audit_kw)

    ai_tracing.flush()

    if verify_langfuse and pending_audits:
        print(
            f"[eval] Flushing and waiting 6s before auditing "
            f"{len(pending_audits)} Langfuse traces...",
            flush=True,
        )
        await asyncio.sleep(6.0)
        ai_tracing.flush()
        with httpx.Client(timeout=20.0) as lf_http:
            audit_pending_traces_v2(
                results=results,
                pending_audits=pending_audits,
                http_client=lf_http,
            )

    return _write_report_files(results)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run Honest Tier-2 Live 4-AI Evaluation with LLM Judge & Langfuse V2 QC Audit."
    )
    parser.add_argument("--email", default=DEFAULT_USER_EMAIL, help="Target seeded user email.")
    parser.add_argument(
        "--suite",
        default="all",
        choices=["reading", "notes", "graph", "writing", "memory", "qc_faults", "all"],
        help="Evaluation suite to execute.",
    )
    parser.add_argument(
        "--save-review-artifacts",
        action="store_true",
        help="Idempotently persist [Eval QC] review sessions/threads in DB for UI inspection.",
    )
    parser.add_argument(
        "--verify-langfuse",
        action="store_true",
        help="Audit every trace against live Langfuse /api/public/v2/observations.",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="Optional GPT-6 model override (defaults to each testcase's model).",
    )
    parser.add_argument(
        "--case-id",
        action="append",
        default=[],
        help="Optional comma-separated or repeated case IDs to filter execution.",
    )
    args = parser.parse_args()
    if args.model is not None and args.model not in ALLOWED_GPT6_MODELS:
        allowed_str = sorted(ALLOWED_GPT6_MODELS)
        raise SystemExit(f"Unsupported model {args.model!r}. Allowed: {allowed_str}")

    case_ids: set[str] = set()
    for raw in args.case_id or []:
        for tok in str(raw).split(","):
            if tok.strip():
                case_ids.add(tok.strip())

    report = asyncio.run(
        run_live_evaluation(
            email=args.email,
            suite=args.suite,
            save_review_artifacts=bool(args.save_review_artifacts),
            verify_langfuse=bool(args.verify_langfuse),
            model_override=args.model,
            case_ids=case_ids or None,
        )
    )
    print(
        f"4-AI Live Eval ({report.suite}): total={report.total_checkpoints}, "
        f"PASS={report.passed_count}, WARN={report.warn_count}, FAIL={report.failed_count}"
    )


if __name__ == "__main__":
    main()
