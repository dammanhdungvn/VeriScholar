"""AI Observability and Tracing Service using Langfuse with Fail-Safe & Privacy Protections.

Features:
- Fail-Safe & No-Op Facade: Any tracing failure is swallowed safely; core business flows never fail.
- HMAC-SHA256 User Pseudonymization: User identifiers are salted and hashed before sending.
- Zero Data Retention (ZDR): Sensitive payload masking (inputs, outputs, manuscript texts).
- Secret Scrubber: Cleanses Bearer tokens, OpenAI keys, and JWTs from traces and error messages.
- Async & Sync Context Manager support: Compatible with both `with` and `async with`.
"""

import contextvars
import hashlib
import hmac
import inspect
import os
import random
import re
import time
from collections.abc import Mapping, Sequence
from contextlib import AbstractAsyncContextManager, AbstractContextManager, nullcontext
from dataclasses import dataclass
from typing import Any, Literal
from uuid import UUID

import structlog
from api.core.config import settings

logger = structlog.get_logger("api.services.ai_tracing")

ContentMode = Literal["full", "redacted", "metadata_only"]

# Active trace context propagation across asynchronous / nested execution
_active_trace_context: contextvars.ContextVar[dict[str, Any] | None] = contextvars.ContextVar(
    "_active_trace_context", default=None
)
_active_request_id: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "_active_request_id", default=None
)
_active_request_trace_id: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "_active_request_trace_id", default=None
)


def set_request_tracing_context(
    request_id: str | None,
) -> tuple[contextvars.Token[str | None], contextvars.Token[str | None]]:
    """Bind request_id and reset request-scoped Langfuse trace_id for HTTP correlation."""
    t_req = _active_request_id.set(request_id)
    t_tid = _active_request_trace_id.set(None)
    return t_req, t_tid


def reset_request_tracing_context(
    tokens: tuple[contextvars.Token[str | None], contextvars.Token[str | None]],
) -> None:
    """Restore request-scoped correlation contextvars."""
    t_req, t_tid = tokens
    _active_request_id.reset(t_req)
    _active_request_trace_id.reset(t_tid)


def get_active_request_id() -> str | None:
    return _active_request_id.get()


def get_active_request_trace_id() -> str | None:
    return _active_request_trace_id.get() or resolve_active_trace_id()


def get_active_trace_context() -> dict[str, Any] | None:
    """Return active trace context dictionary if currently inside a trace."""
    return _active_trace_context.get()


def _clean_trace_id(val: Any) -> str | None:
    """Return a trimmed string trace_id (<= 64 chars) or None for non-strings/mocks."""
    if isinstance(val, str):
        cleaned = val.strip()
        if cleaned:
            return cleaned[:64]
    return None


def resolve_active_trace_id(
    ai_tracing: Any = None,
    span: Any = None,
) -> str | None:
    """Resolve the active Langfuse/OTel trace_id from span, tracing service, or contextvar."""
    if span is not None:
        tid = _clean_trace_id(getattr(span, "trace_id", None))
        if tid:
            return tid
        raw_span = getattr(span, "_raw_span", None)
        if raw_span is not None:
            tid = _clean_trace_id(getattr(raw_span, "trace_id", None))
            if tid:
                return tid
        span_ctx = getattr(span, "context", None)
        if isinstance(span_ctx, Mapping):
            tid = _clean_trace_id(span_ctx.get("trace_id"))
            if tid:
                return tid

    if ai_tracing is not None:
        client = getattr(ai_tracing, "client", None)
        if client is not None:
            client_get_tid = getattr(client, "get_current_trace_id", None)
            if callable(client_get_tid):
                try:
                    tid = _clean_trace_id(client_get_tid())
                    if tid:
                        return tid
                except Exception:
                    pass
        # Support mocked ai_tracing services exposing get_current_trace_id directly
        svc_get_tid = getattr(ai_tracing, "get_current_trace_id", None)
        if callable(svc_get_tid) and not isinstance(ai_tracing, AITracingService):
            try:
                tid = _clean_trace_id(svc_get_tid())
                if tid:
                    return tid
            except Exception:
                pass

    active = _active_trace_context.get()
    if isinstance(active, Mapping):
        tid = _clean_trace_id(active.get("trace_id"))
        if tid:
            return tid

    return None


# Sensitive text & PII scrubbing patterns
_BEARER_PATTERN = re.compile(r"Bearer\s+[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE)
_OPENAI_KEY_PATTERN = re.compile(r"sk-[a-zA-Z0-9_\-]{16,}")
_GEMINI_KEY_PATTERN = re.compile(r"AIzaSy[a-zA-Z0-9_\-]{33}")
_GITHUB_TOKEN_PATTERN = re.compile(r"gh[pousr][_\-][a-zA-Z0-9]{20,}")
_JWT_PATTERN = re.compile(r"eyJ[a-zA-Z0-9_\-]+\.eyJ[a-zA-Z0-9_\-]+\.[a-zA-Z0-9_\-]+")
_PASSWORD_URI_PATTERN = re.compile(r"://([^:]+):([^@]+)@")
_EMAIL_PATTERN = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
_PHONE_PATTERN = re.compile(
    r"(?<!\w)(?:\+?\d{1,3}[\s.\-]?)?(?:\(?\d{3}\)?[\s.\-]?)\d{3}[\s.\-]?\d{4}(?!\w)"
)
_PSEUDONYMIZED_USER_PATTERN = re.compile(r"^usr_[0-9a-f]{64}$")

ALLOWLISTED_TECHNICAL_KEYS: frozenset[str] = frozenset(
    {
        "workspace",
        "feature",
        "route",
        "request_id",
        "session_id",
        "document_id",
        "draft_id",
        "folder_id",
        "user_id_hash",
        "model",
        "reasoning_effort",
        "status",
        "error_code",
        "tool_name",
        "stage",
        "language",
        "fallback_triggered",
        "prompt_name",
        "prompt_version",
        "environment",
        "tags",
        "provider",
        "mode",
        "cache_status",
        "rerank_id",
        "app_id",
        "dataset_version",
        "kb_id",
        "kb_name",
        "version",
        "as_type",
        "category",
    }
)


def scrub_sensitive_text(text: str | None, *, scrub_pii: bool = False) -> str:
    """Scrub tokens, API keys, passwords, JWTs (and optional PII) from arbitrary strings."""
    if not text:
        return ""
    result = _BEARER_PATTERN.sub("Bearer [REDACTED]", text)
    result = _OPENAI_KEY_PATTERN.sub("sk-[REDACTED]", result)
    result = _GEMINI_KEY_PATTERN.sub("AIzaSy[REDACTED]", result)
    result = _GITHUB_TOKEN_PATTERN.sub("gh-[REDACTED]", result)
    result = _JWT_PATTERN.sub("[REDACTED_JWT]", result)
    result = _PASSWORD_URI_PATTERN.sub(r"://\1:[REDACTED]@", result)
    if scrub_pii:
        result = _EMAIL_PATTERN.sub("[REDACTED_EMAIL]", result)
        result = _PHONE_PATTERN.sub("[REDACTED_PHONE]", result)
    return result


def pseudonymize_user_id(user_id: UUID | str | None, secret_key: str | None = None) -> str | None:
    """Hash user ID once using HMAC-SHA256 (idempotent for already-pseudonymized values)."""
    if not user_id:
        return None
    user_str = str(user_id).strip()
    if not user_str:
        return None
    if _PSEUDONYMIZED_USER_PATTERN.match(user_str):
        return user_str
    salt = (secret_key or settings.JWT_SECRET_KEY).encode("utf-8")
    digest = hmac.new(salt, user_str.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"usr_{digest}"


def sanitize_payload(
    data: Any,
    content_mode: ContentMode | str = "redacted",
    snippet_chars: int = 500,
    _key: str | None = None,
) -> Any:
    """Sanitize trace payloads according to environment-aware LANGFUSE_CONTENT_MODE.

    - `full`: Scrubs secrets only, preserving full prompts/chunks/outputs for dev/staging debugging.
    - `redacted`: Preserves allowlisted technical keys intact; scrubs secrets + PII and truncates
      long free-text payloads with SHA-256 fingerprint for safe production diagnostics.
    - `metadata_only`: Preserves allowlisted technical keys intact; masks all free-text strings
      to length + SHA-256 fingerprint (strict ZDR).
    """
    if data is None:
        return None

    mode = str(content_mode or "redacted").lower()

    if isinstance(data, str):
        if len(data) == 0:
            return ""
        is_allowlisted = _key in ALLOWLISTED_TECHNICAL_KEYS
        if mode == "full" or is_allowlisted:
            return scrub_sensitive_text(data, scrub_pii=False)
        digest = hashlib.sha256(data.encode("utf-8", errors="ignore")).hexdigest()[:8]
        if mode == "metadata_only":
            return f"[MASKED_DATA: chars={len(data)}, sha256={digest}]"
        # mode == "redacted"
        cleaned = scrub_sensitive_text(data, scrub_pii=True)
        if snippet_chars > 0 and len(cleaned) > snippet_chars:
            return f"{cleaned[:snippet_chars]}... [TRUNCATED: chars={len(data)}, sha256={digest}]"
        return cleaned

    if isinstance(data, Mapping):
        return {
            k: sanitize_payload(
                v,
                content_mode=mode,
                snippet_chars=snippet_chars,
                _key=str(k),
            )
            for k, v in data.items()
        }

    if isinstance(data, (bytes, bytearray)):
        return f"[BINARY_DATA: bytes={len(data)}]"

    if hasattr(data, "model_dump") and callable(data.model_dump):
        try:
            return sanitize_payload(
                data.model_dump(),
                content_mode=mode,
                snippet_chars=snippet_chars,
                _key=_key,
            )
        except Exception:
            pass

    if isinstance(data, Sequence) and not isinstance(data, (bytes, bytearray)):
        return [
            sanitize_payload(
                item,
                content_mode=mode,
                snippet_chars=snippet_chars,
                _key=_key,
            )
            for item in data
        ]

    return data


def mask_payload(data: Any, mask_enabled: bool = True) -> Any:
    """Backward-compatible wrapper around sanitize_payload."""
    return sanitize_payload(
        data,
        content_mode="metadata_only" if mask_enabled else "full",
    )


@dataclass(frozen=True)
class PromptRef:
    """Reference linking a generation span to prompt name/version and optional prompt object."""

    name: str
    version: str
    prompt_obj: Any = None

    @classmethod
    def from_text(
        cls,
        name: str,
        template_text: str,
        *,
        version: str | None = None,
        prompt_obj: Any = None,
    ) -> "PromptRef":
        computed_ver = (
            version
            or f"sha256:{hashlib.sha256((template_text or '').encode('utf-8')).hexdigest()[:12]}"
        )
        return cls(name=name, version=computed_ver, prompt_obj=prompt_obj)


@dataclass(frozen=True)
class NormalizedUsage:
    """Canonical token usage normalized across OpenAI Responses, Chat, and Embeddings APIs."""

    input_tokens: int = 0
    cached_input_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0
    total_tokens: int = 0

    def to_langfuse_usage_details(self) -> dict[str, int]:
        """Return canonical Langfuse v3/v5 usage_details without duplicated keys."""
        non_cached_input = max(0, self.input_tokens - self.cached_input_tokens)
        total = self.total_tokens or (self.input_tokens + self.output_tokens)
        details: dict[str, int] = {
            "input": non_cached_input,
            "output": self.output_tokens,
            "total": total,
        }
        if self.cached_input_tokens > 0:
            details["input_cache_read"] = self.cached_input_tokens
        if self.reasoning_tokens > 0:
            details["output_reasoning"] = self.reasoning_tokens
        return details


def _get_attr_or_key(obj: Any, key: str, default: Any = None) -> Any:
    if obj is None:
        return default
    if isinstance(obj, Mapping):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _to_int(val: Any) -> int:
    if isinstance(val, bool) or not isinstance(val, (int, float, str)):
        return 0
    try:
        return max(0, int(val or 0))
    except (TypeError, ValueError):
        return 0


def extract_openai_usage(response_or_usage: Any) -> NormalizedUsage:
    """Extract canonical token usage from OpenAI Responses, Chat, or Embeddings payloads."""
    if response_or_usage is None:
        return NormalizedUsage()

    usage_obj = _get_attr_or_key(response_or_usage, "usage", None)
    if usage_obj is None:
        # Handle Responses streaming event `response.completed` wrapping `.response.usage`
        nested_resp = _get_attr_or_key(response_or_usage, "response", None)
        if nested_resp is not None:
            usage_obj = _get_attr_or_key(nested_resp, "usage", None)
    if usage_obj is None:
        usage_obj = response_or_usage

    input_tokens = _to_int(
        _get_attr_or_key(usage_obj, "input_tokens", None)
        if _get_attr_or_key(usage_obj, "input_tokens", None) is not None
        else _get_attr_or_key(usage_obj, "prompt_tokens", 0)
    )
    output_tokens = _to_int(
        _get_attr_or_key(usage_obj, "output_tokens", None)
        if _get_attr_or_key(usage_obj, "output_tokens", None) is not None
        else _get_attr_or_key(usage_obj, "completion_tokens", 0)
    )

    in_details = _get_attr_or_key(usage_obj, "input_tokens_details", None) or _get_attr_or_key(
        usage_obj, "prompt_tokens_details", None
    )
    cached_tokens = _to_int(
        _get_attr_or_key(in_details, "cached_tokens", None)
        if _get_attr_or_key(in_details, "cached_tokens", None) is not None
        else _get_attr_or_key(usage_obj, "cached_tokens", 0)
    )

    out_details = _get_attr_or_key(usage_obj, "output_tokens_details", None) or _get_attr_or_key(
        usage_obj, "completion_tokens_details", None
    )
    reasoning_tokens = _to_int(
        _get_attr_or_key(out_details, "reasoning_tokens", None)
        if _get_attr_or_key(out_details, "reasoning_tokens", None) is not None
        else _get_attr_or_key(usage_obj, "reasoning_tokens", 0)
    )

    total_tokens = _to_int(_get_attr_or_key(usage_obj, "total_tokens", 0))
    if total_tokens == 0 and (input_tokens or output_tokens):
        total_tokens = input_tokens + output_tokens

    return NormalizedUsage(
        input_tokens=input_tokens,
        cached_input_tokens=min(cached_tokens, input_tokens) if input_tokens else cached_tokens,
        output_tokens=output_tokens,
        reasoning_tokens=reasoning_tokens,
        total_tokens=total_tokens,
    )


class UsageAccumulator:
    """Accumulates token usage across multi-turn agentic ReAct tool loops."""

    def __init__(self) -> None:
        self.total_input_tokens = 0
        self.total_cached_tokens = 0
        self.total_output_tokens = 0
        self.total_reasoning_tokens = 0
        self.total_tokens = 0
        self.llm_steps = 0

    def add(self, usage: NormalizedUsage) -> None:
        if (
            usage.input_tokens == 0
            and usage.output_tokens == 0
            and usage.total_tokens == 0
            and usage.reasoning_tokens == 0
        ):
            return
        self.total_input_tokens += usage.input_tokens
        self.total_cached_tokens += usage.cached_input_tokens
        self.total_output_tokens += usage.output_tokens
        self.total_reasoning_tokens += usage.reasoning_tokens
        self.total_tokens += usage.total_tokens or (usage.input_tokens + usage.output_tokens)
        self.llm_steps += 1

    @property
    def cache_hit_ratio(self) -> float:
        if self.total_input_tokens <= 0:
            return 0.0
        return round(self.total_cached_tokens / self.total_input_tokens, 4)

    def to_normalized_usage(self) -> NormalizedUsage:
        return NormalizedUsage(
            input_tokens=self.total_input_tokens,
            cached_input_tokens=self.total_cached_tokens,
            output_tokens=self.total_output_tokens,
            reasoning_tokens=self.total_reasoning_tokens,
            total_tokens=self.total_tokens,
        )

    def to_metadata(self) -> dict[str, Any]:
        return {
            "total_input_tokens": self.total_input_tokens,
            "total_cached_tokens": self.total_cached_tokens,
            "total_output_tokens": self.total_output_tokens,
            "total_reasoning_tokens": self.total_reasoning_tokens,
            "total_tokens": self.total_tokens,
            "llm_steps": self.llm_steps,
            "cache_hit_ratio": self.cache_hit_ratio,
        }


def build_trace_tags(
    *,
    workspace: str,
    model: str | None = None,
    status: str = "ok",
    cache_status: str | None = None,
    environment: str | None = None,
    extra: Sequence[str] | None = None,
) -> list[str]:
    """Build standardized, filterable Langfuse trace tags."""
    env_label = environment or settings.LANGFUSE_ENVIRONMENT or settings.ENVIRONMENT
    tags = [
        f"env:{env_label}",
        f"workspace:{workspace}",
        f"status:{status}",
    ]
    if model:
        tags.append(f"model:{model}")
    if cache_status:
        tags.append(f"cache:{cache_status}")
    if extra:
        for item in extra:
            if item and item not in tags:
                tags.append(item)
    return tags


class BaseTraceSpan(AbstractContextManager, AbstractAsyncContextManager):
    """Abstract base protocol for trace and span execution contexts."""

    def __init__(
        self,
        session_id: str | None = None,
        user_id: str | None = None,
        tags: list[str] | None = None,
        version: str | None = None,
    ) -> None:
        self.session_id = session_id
        self.user_id = user_id
        self.tags = tags
        self.version = version
        self.trace_id: str | None = None

    def set_input(self, input_data: Any) -> None:
        pass

    def set_output(self, output_data: Any) -> None:
        pass

    def set_metadata(self, metadata: dict[str, Any]) -> None:
        pass

    def set_usage(
        self,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        total_tokens: int = 0,
        reasoning_tokens: int = 0,
        cached_input_tokens: int = 0,
    ) -> None:
        pass

    def set_normalized_usage(self, usage: NormalizedUsage) -> None:
        pass

    def mark_fallback(
        self,
        reason: str,
        error_code: str | None = None,
        level: str = "WARNING",
    ) -> None:
        pass

    def score(
        self,
        name: str,
        value: float | str,
        comment: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        pass

    def score_trace(
        self,
        name: str,
        value: float | str,
        comment: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        pass

    def update(
        self,
        *,
        name: str | None = None,
        input: Any = None,
        output: Any = None,
        metadata: dict[str, Any] | None = None,
        level: str | None = None,
        status_message: str | None = None,
        model: str | None = None,
        usage_details: dict[str, int] | None = None,
        **kwargs: Any,
    ) -> None:
        pass

    def record_exception(self, exc: Exception) -> None:
        pass

    def end(self) -> None:
        pass

    def span(
        self,
        name: str,
        input: Any = None,
        output: Any = None,
        metadata: dict[str, Any] | None = None,
        as_type: str = "span",
        session_id: str | None = None,
        user_id: str | None = None,
        tags: list[str] | None = None,
        version: str | None = None,
        **kwargs: Any,
    ) -> "BaseTraceSpan":
        return self


class NoOpTraceSpan(BaseTraceSpan):
    """No-Op span returned when Langfuse is disabled or sampled out."""

    def __init__(
        self,
        context: dict[str, Any] | None = None,
        session_id: str | None = None,
        user_id: str | None = None,
        tags: list[str] | None = None,
        version: str | None = None,
    ) -> None:
        super().__init__(
            session_id=session_id,
            user_id=user_id,
            tags=tags,
            version=version,
        )
        self.context = context
        if isinstance(context, Mapping):
            self.trace_id = _clean_trace_id(context.get("trace_id"))
        self._token: Any = None

    def __enter__(self) -> "NoOpTraceSpan":
        if self.context is not None:
            self._token = _active_trace_context.set(self.context)
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> bool:
        if self._token is not None:
            _active_trace_context.reset(self._token)
            self._token = None
        return False

    async def __aenter__(self) -> "NoOpTraceSpan":
        return self.__enter__()

    async def __aexit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> bool:
        return self.__exit__(exc_type, exc_val, exc_tb)

    def span(
        self,
        name: str,
        input: Any = None,
        output: Any = None,
        metadata: dict[str, Any] | None = None,
        as_type: str = "span",
        session_id: str | None = None,
        user_id: str | None = None,
        tags: list[str] | None = None,
        version: str | None = None,
        **kwargs: Any,
    ) -> "BaseTraceSpan":
        active = _active_trace_context.get()
        return NoOpTraceSpan(
            session_id=session_id
            or self.session_id
            or (active.get("session_id") if active else None),
            user_id=user_id or self.user_id or (active.get("user_id") if active else None),
            tags=tags or self.tags or (active.get("tags") if active else None),
            version=version or self.version or (active.get("version") if active else None),
        )


class LangfuseTraceSpan(BaseTraceSpan):
    """Active trace/span context manager delegating to Langfuse SDK."""

    def __init__(
        self,
        client: Any,
        name: str,
        as_type: str = "span",
        input_data: Any = None,
        output_data: Any = None,
        metadata: dict[str, Any] | None = None,
        mask_enabled: bool = True,
        content_mode: ContentMode | str | None = None,
        snippet_chars: int = 500,
        is_root: bool = False,
        prompt_obj: Any = None,
        model: str | None = None,
        model_parameters: dict[str, Any] | None = None,
        usage_details: dict[str, int] | None = None,
        user_id: str | None = None,
        session_id: str | None = None,
        tags: list[str] | None = None,
        version: str | None = None,
        context: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            session_id=session_id,
            user_id=pseudonymize_user_id(user_id) if user_id else None,
            tags=tags,
            version=version,
        )
        self.client = client
        self.name = name
        self.as_type = as_type
        self.mask_enabled = mask_enabled
        self.content_mode: str = (
            str(content_mode)
            if content_mode is not None
            else ("metadata_only" if mask_enabled else "full")
        )
        self.snippet_chars = snippet_chars
        self.is_root = is_root
        self.prompt_obj = prompt_obj
        self.model = model
        self.model_parameters = model_parameters
        self.usage_details = usage_details
        self.context = context
        self.initial_input = sanitize_payload(
            input_data,
            content_mode=self.content_mode,
            snippet_chars=self.snippet_chars,
        )
        self.initial_output = sanitize_payload(
            output_data,
            content_mode=self.content_mode,
            snippet_chars=self.snippet_chars,
        )
        self.metadata = (
            sanitize_payload(
                metadata,
                content_mode=self.content_mode,
                snippet_chars=self.snippet_chars,
            )
            if metadata
            else {}
        )
        self._cm: Any = None
        self._raw_span: Any = None
        self._token: Any = None

    def __enter__(self) -> "LangfuseTraceSpan":
        if self.context is not None:
            self._token = _active_trace_context.set(self.context)
        try:
            obs_kwargs: dict[str, Any] = {
                "name": self.name,
                "as_type": self.as_type,
                "input": self.initial_input,
                "output": self.initial_output,
                "metadata": self.metadata,
                "model": self.model,
                "model_parameters": self.model_parameters,
                "usage_details": self.usage_details,
                "version": self.version,
            }
            if self.prompt_obj is not None:
                obs_kwargs["prompt"] = self.prompt_obj

            self._cm = self.client.start_as_current_observation(**obs_kwargs)
            self._raw_span = self._cm.__enter__()

            resolved_tid = _clean_trace_id(getattr(self._raw_span, "trace_id", None))
            if not resolved_tid:
                get_tid = getattr(self.client, "get_current_trace_id", None)
                if callable(get_tid):
                    try:
                        resolved_tid = _clean_trace_id(get_tid())
                    except Exception:
                        resolved_tid = None
            if resolved_tid:
                self.trace_id = resolved_tid
                if isinstance(self.context, dict):
                    self.context["trace_id"] = resolved_tid
                if self.is_root or _active_request_trace_id.get() is None:
                    _active_request_trace_id.set(resolved_tid)

            # Propagate first-class OpenTelemetry attributes for Langfuse
            # users/sessions/tags dashboards — strictly reserving AS_ROOT & TRACE_NAME for roots.
            if self._raw_span is not None and hasattr(self._raw_span, "_otel_span"):
                otel_span = self._raw_span._otel_span
                if otel_span and hasattr(otel_span, "is_recording") and otel_span.is_recording():
                    try:
                        from langfuse import LangfuseOtelSpanAttributes as A

                        if self.is_root:
                            if self.name:
                                otel_span.set_attribute(A.TRACE_NAME, self.name)
                            otel_span.set_attribute(A.AS_ROOT, True)
                        if self.user_id:
                            otel_span.set_attribute(A.TRACE_USER_ID, str(self.user_id))
                        if self.session_id:
                            otel_span.set_attribute(A.TRACE_SESSION_ID, str(self.session_id))
                        if self.tags:
                            otel_span.set_attribute(A.TRACE_TAGS, self.tags)
                        if self.version:
                            otel_span.set_attribute(A.RELEASE, self.version)
                    except Exception:
                        pass
        except Exception as ex:
            logger.warning(
                "langfuse_observation_start_failed",
                name=self.name,
                error=scrub_sensitive_text(str(ex)),
            )
            self._cm = None
            self._raw_span = None
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> bool:
        try:
            if exc_val is not None and self._raw_span is not None:
                err_msg = scrub_sensitive_text(f"{type(exc_val).__name__}: {str(exc_val)}")
                try:
                    self._raw_span.update(
                        level="ERROR",
                        status_message=err_msg,
                    )
                except Exception:
                    pass
            if self._cm is not None:
                self._cm.__exit__(exc_type, exc_val, exc_tb)
        except Exception as ex:
            logger.warning(
                "langfuse_observation_exit_failed",
                name=self.name,
                error=scrub_sensitive_text(str(ex)),
            )
        finally:
            if hasattr(self, "_token") and self._token is not None:
                _active_trace_context.reset(self._token)
                self._token = None
            self._cm = None
            self._raw_span = None
        return False

    async def __aenter__(self) -> "LangfuseTraceSpan":
        return self.__enter__()

    async def __aexit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> bool:
        return self.__exit__(exc_type, exc_val, exc_tb)

    def set_input(self, input_data: Any) -> None:
        self.update(input=input_data)

    def set_output(self, output_data: Any) -> None:
        self.update(output=output_data)

    def set_metadata(self, metadata: dict[str, Any]) -> None:
        self.update(metadata=metadata)

    def set_usage(
        self,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        total_tokens: int = 0,
        reasoning_tokens: int = 0,
        cached_input_tokens: int = 0,
    ) -> None:
        normalized = NormalizedUsage(
            input_tokens=prompt_tokens,
            cached_input_tokens=cached_input_tokens,
            output_tokens=completion_tokens,
            reasoning_tokens=reasoning_tokens,
            total_tokens=total_tokens or (prompt_tokens + completion_tokens),
        )
        self.set_normalized_usage(normalized)

    def set_normalized_usage(self, usage: NormalizedUsage) -> None:
        self.update(usage_details=usage.to_langfuse_usage_details())

    def mark_fallback(
        self,
        reason: str,
        error_code: str | None = None,
        level: str = "WARNING",
    ) -> None:
        meta: dict[str, Any] = {
            "fallback_triggered": True,
            "fallback_reason": scrub_sensitive_text(reason),
        }
        if error_code:
            meta["error_code"] = error_code
        self.update(
            level=level,
            status_message=scrub_sensitive_text(reason),
            metadata=meta,
        )

    def score(
        self,
        name: str,
        value: float | str,
        comment: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Record an evaluation score on this observation."""
        if self._raw_span is None:
            return
        try:
            scrub_pii = self.content_mode != "full"
            clean_comment = scrub_sensitive_text(comment, scrub_pii=scrub_pii) if comment else None
            clean_meta = (
                sanitize_payload(
                    metadata,
                    content_mode=self.content_mode,
                    snippet_chars=self.snippet_chars,
                )
                if metadata
                else None
            )
            if hasattr(self._raw_span, "score"):
                self._raw_span.score(
                    name=name,
                    value=value,
                    comment=clean_comment,
                    metadata=clean_meta,
                )
            elif hasattr(self._raw_span, "score_trace"):
                self._raw_span.score_trace(
                    name=name,
                    value=value,
                    comment=clean_comment,
                    metadata=clean_meta,
                )
        except Exception as ex:
            logger.debug("span_score_failed", name=name, error=str(ex))

    def score_trace(
        self,
        name: str,
        value: float | str,
        comment: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Record an evaluation score on the root trace."""
        if self._raw_span is None:
            return
        try:
            scrub_pii = self.content_mode != "full"
            clean_comment = scrub_sensitive_text(comment, scrub_pii=scrub_pii) if comment else None
            clean_meta = (
                sanitize_payload(
                    metadata,
                    content_mode=self.content_mode,
                    snippet_chars=self.snippet_chars,
                )
                if metadata
                else None
            )
            if hasattr(self._raw_span, "score_trace"):
                self._raw_span.score_trace(
                    name=name,
                    value=value,
                    comment=clean_comment,
                    metadata=clean_meta,
                )
        except Exception as ex:
            logger.debug("trace_score_failed", name=name, error=str(ex))

    def record_exception(self, exc: Exception) -> None:
        if self._raw_span is None:
            return
        try:
            sanitized = scrub_sensitive_text(f"{type(exc).__name__}: {str(exc)}")
            self._raw_span.update(level="ERROR", status_message=sanitized)
        except Exception as ex:
            logger.debug("record_exception_failed", error=str(ex))

    def update(
        self,
        *,
        name: str | None = None,
        input: Any = None,
        output: Any = None,
        metadata: dict[str, Any] | None = None,
        level: str | None = None,
        status_message: str | None = None,
        model: str | None = None,
        usage_details: dict[str, int] | None = None,
        **kwargs: Any,
    ) -> None:
        if self._raw_span is None:
            return
        try:
            masked_in = (
                sanitize_payload(
                    input,
                    content_mode=self.content_mode,
                    snippet_chars=self.snippet_chars,
                )
                if input is not None
                else None
            )
            masked_out = (
                sanitize_payload(
                    output,
                    content_mode=self.content_mode,
                    snippet_chars=self.snippet_chars,
                )
                if output is not None
                else None
            )
            clean_meta = (
                sanitize_payload(
                    metadata,
                    content_mode=self.content_mode,
                    snippet_chars=self.snippet_chars,
                )
                if metadata is not None
                else None
            )
            clean_status = scrub_sensitive_text(status_message) if status_message else None

            update_kwargs: dict[str, Any] = {}
            if name is not None:
                update_kwargs["name"] = name
            if masked_in is not None:
                update_kwargs["input"] = masked_in
            if masked_out is not None:
                update_kwargs["output"] = masked_out
            if clean_meta is not None:
                update_kwargs["metadata"] = clean_meta
            if level is not None:
                update_kwargs["level"] = level
            if clean_status is not None:
                update_kwargs["status_message"] = clean_status
            if model is not None:
                update_kwargs["model"] = model
            if usage_details is not None:
                update_kwargs["usage_details"] = usage_details

            self._raw_span.update(**update_kwargs)
        except Exception as ex:
            logger.warning(
                "langfuse_span_update_failed",
                name=self.name,
                error=scrub_sensitive_text(str(ex)),
            )

    def end(self) -> None:
        if self._raw_span is None:
            return
        try:
            self._raw_span.end()
        except Exception as ex:
            logger.debug("langfuse_span_end_failed", error=str(ex))

    def span(
        self,
        name: str,
        input: Any = None,
        output: Any = None,
        metadata: dict[str, Any] | None = None,
        as_type: str = "span",
        session_id: str | None = None,
        user_id: str | None = None,
        tags: list[str] | None = None,
        version: str | None = None,
        **kwargs: Any,
    ) -> BaseTraceSpan:
        active = _active_trace_context.get()
        inherited_session = (
            str(session_id)
            if session_id
            else (self.session_id or (active.get("session_id") if active else None))
        )
        inherited_user = (
            str(user_id)
            if user_id
            else (self.user_id or (active.get("user_id") if active else None))
        )
        inherited_tags = tags or self.tags or (active.get("tags") if active else None)
        inherited_version = version or self.version or (active.get("version") if active else None)

        if not self.client:
            return NoOpTraceSpan(
                session_id=inherited_session,
                user_id=inherited_user,
                tags=inherited_tags,
                version=inherited_version,
            )
        meta = dict(metadata or {})
        if inherited_session and "session_id" not in meta:
            meta["session_id"] = inherited_session
        if inherited_user and "user_id_hash" not in meta:
            meta["user_id_hash"] = pseudonymize_user_id(inherited_user)
        if inherited_tags and "tags" not in meta:
            meta["tags"] = inherited_tags

        return LangfuseTraceSpan(
            client=self.client,
            name=name,
            as_type=as_type,
            input_data=input,
            output_data=output,
            metadata=meta,
            mask_enabled=self.mask_enabled,
            content_mode=self.content_mode,
            snippet_chars=self.snippet_chars,
            is_root=False,
            prompt_obj=kwargs.get("prompt_obj"),
            user_id=inherited_user,
            session_id=inherited_session,
            tags=inherited_tags,
            version=inherited_version,
            model=kwargs.get("model"),
            model_parameters=kwargs.get("model_parameters"),
            usage_details=kwargs.get("usage_details"),
        )


_SHARED_LANGFUSE_CLIENTS: dict[tuple[str, str, str, float], Any] = {}
_DEFAULT_AI_TRACING_SERVICE: "AITracingService | None" = None


def get_ai_tracing_service() -> "AITracingService":
    """Return the process-wide singleton AITracingService instance."""
    global _DEFAULT_AI_TRACING_SERVICE
    if _DEFAULT_AI_TRACING_SERVICE is None:
        _DEFAULT_AI_TRACING_SERVICE = AITracingService()
    return _DEFAULT_AI_TRACING_SERVICE


class AITracingService:
    """Primary facade for AI Observability and Distributed Tracing.

    Guarantees:
    - Never raises unhandled exceptions to callers (Fail-Safe).
    - Returns NoOpTraceSpan when disabled, sample rate skips, or initialization fails.
    - Anonymizes user identifiers with HMAC-SHA256.
    - Masks inputs/outputs when configured (Zero Data Retention).
    """

    def __init__(
        self,
        enabled: bool | None = None,
        public_key: str | None = None,
        secret_key: str | None = None,
        host: str | None = None,
        sample_rate: float | None = None,
        mask_input_output: bool | None = None,
        content_mode: ContentMode | str | None = None,
        snippet_chars: int | None = None,
        environment: str | None = None,
    ) -> None:
        self.enabled = enabled if enabled is not None else settings.LANGFUSE_ENABLED
        self.public_key = public_key or settings.LANGFUSE_PUBLIC_KEY
        self.secret_key = secret_key or (
            settings.LANGFUSE_SECRET_KEY.get_secret_value()
            if settings.LANGFUSE_SECRET_KEY
            else None
        )
        self.host = host or settings.LANGFUSE_HOST
        self.sample_rate = sample_rate if sample_rate is not None else settings.LANGFUSE_SAMPLE_RATE
        if content_mode is not None:
            self.content_mode: str = str(content_mode)
        elif mask_input_output is not None:
            self.content_mode = "metadata_only" if mask_input_output else "full"
        else:
            self.content_mode = str(settings.LANGFUSE_CONTENT_MODE or "full")
        self.mask_input_output = (
            mask_input_output
            if mask_input_output is not None
            else (self.content_mode == "metadata_only")
        )
        self.snippet_chars = (
            snippet_chars if snippet_chars is not None else settings.LANGFUSE_REDACTED_SNIPPET_CHARS
        )
        self.environment = environment or settings.LANGFUSE_ENVIRONMENT or settings.ENVIRONMENT

        self.client: Any = None
        self._initialize_client()

    def _initialize_client(self) -> None:
        is_test_env = settings.ENVIRONMENT == "test" or bool(os.getenv("PYTEST_CURRENT_TEST"))
        if not self.enabled or is_test_env:
            logger.info("ai_tracing_disabled_noop_mode")
            return

        if not self.public_key or not self.secret_key:
            logger.warning(
                "ai_tracing_enabled_missing_credentials",
                has_public_key=bool(self.public_key),
                has_secret_key=bool(self.secret_key),
            )
            return

        cache_key = (
            str(self.public_key),
            str(self.host),
            str(self.environment),
            float(self.sample_rate),
        )
        cached_client = _SHARED_LANGFUSE_CLIENTS.get(cache_key)
        if cached_client is not None:
            self.client = cached_client
            return

        try:
            from langfuse import Langfuse

            # Initialize shared Langfuse client with fail-safe configuration
            client = Langfuse(
                public_key=self.public_key,
                secret_key=self.secret_key,
                host=self.host,
                environment=self.environment,
                sample_rate=self.sample_rate,
                tracing_enabled=True,
            )
            _SHARED_LANGFUSE_CLIENTS[cache_key] = client
            self.client = client
            logger.info(
                "ai_tracing_initialized",
                host=self.host,
                environment=self.environment,
                sample_rate=self.sample_rate,
                content_mode=self.content_mode,
                mask_input_output=self.mask_input_output,
            )
        except Exception as ex:
            logger.warning(
                "ai_tracing_initialization_failed_fallback_noop",
                error=scrub_sensitive_text(str(ex)),
            )
            self.client = None

    def _should_sample(self, custom_sample_rate: float | None = None) -> bool:
        """Evaluate probabilistic sampling."""
        rate = custom_sample_rate if custom_sample_rate is not None else self.sample_rate
        if rate >= 1.0:
            return True
        if rate <= 0.0:
            return False
        return random.random() < rate

    def trace(
        self,
        name: str,
        session_id: UUID | str | None = None,
        user_id: UUID | str | None = None,
        document_id: UUID | str | None = None,
        metadata: dict[str, Any] | None = None,
        tags: list[str] | None = None,
        input: Any = None,
        output: Any = None,
        sample_rate: float | None = None,
        version: str | None = None,
    ) -> BaseTraceSpan:
        """Start a root AI trace context manager.

        Args:
            name: Logical operation name (e.g., 'session_chat', 'note_synthesis').
            session_id: Optional research session identifier.
            user_id: Authenticated user ID (will be pseudonymized via HMAC-SHA256).
            document_id: Focused document ID if applicable.
            metadata: Custom execution metadata dictionary.
            tags: List of categorization tags.
            input: Initial input payload.
            output: Initial output payload.
            sample_rate: Optional per-trace sampling override.

        Returns:
            A BaseTraceSpan supporting both `with` and `async with`.
        """
        pseudonymized_user = pseudonymize_user_id(user_id)
        req_id = get_active_request_id()
        ctx = {
            "session_id": str(session_id) if session_id else None,
            "user_id": pseudonymized_user,
            "tags": tags,
            "version": version or getattr(settings, "VERSION", "0.1.0"),
            "trace_name": name,
            "request_id": req_id,
        }

        if not self.client or not self._should_sample(sample_rate):
            return NoOpTraceSpan(
                context=ctx,
                session_id=ctx["session_id"],
                user_id=ctx["user_id"],
                tags=tags,
                version=ctx["version"],
            )

        meta = dict(metadata or {})
        if pseudonymized_user:
            meta["user_id_hash"] = pseudonymized_user
        if session_id:
            meta["session_id"] = str(session_id)
        if document_id:
            meta["document_id"] = str(document_id)
        if req_id and "request_id" not in meta:
            meta["request_id"] = req_id
        if tags:
            meta["tags"] = tags
        meta["environment"] = self.environment

        return LangfuseTraceSpan(
            client=self.client,
            name=name,
            as_type="chain",
            input_data=input,
            output_data=output,
            metadata=meta,
            mask_enabled=self.mask_input_output,
            content_mode=self.content_mode,
            snippet_chars=self.snippet_chars,
            is_root=True,
            user_id=pseudonymized_user,
            session_id=str(session_id) if session_id else None,
            tags=tags,
            version=ctx["version"],
            context=ctx,
        )

    def span(
        self,
        name: str,
        input: Any = None,
        output: Any = None,
        metadata: dict[str, Any] | None = None,
        as_type: str = "span",
        session_id: UUID | str | None = None,
        user_id: UUID | str | None = None,
        tags: list[str] | None = None,
        version: str | None = None,
        model: str | None = None,
        model_parameters: dict[str, Any] | None = None,
        usage_details: dict[str, int] | None = None,
        **kwargs: Any,
    ) -> BaseTraceSpan:
        """Start a nested span context within an active trace."""
        active = _active_trace_context.get()
        inherited_session = (
            str(session_id) if session_id else (active.get("session_id") if active else None)
        )
        inherited_user = str(user_id) if user_id else (active.get("user_id") if active else None)
        inherited_tags = tags or (active.get("tags") if active else None)
        inherited_version = version or (active.get("version") if active else None)

        if not self.client:
            return NoOpTraceSpan(
                session_id=inherited_session,
                user_id=inherited_user,
                tags=inherited_tags,
                version=inherited_version,
            )

        meta = dict(metadata or {})
        if inherited_session and "session_id" not in meta:
            meta["session_id"] = inherited_session
        if inherited_user and "user_id_hash" not in meta:
            meta["user_id_hash"] = pseudonymize_user_id(inherited_user)
        if inherited_tags and "tags" not in meta:
            meta["tags"] = inherited_tags

        return LangfuseTraceSpan(
            client=self.client,
            name=name,
            as_type=as_type,
            input_data=input,
            output_data=output,
            metadata=meta,
            mask_enabled=self.mask_input_output,
            content_mode=self.content_mode,
            snippet_chars=self.snippet_chars,
            is_root=False,
            prompt_obj=kwargs.get("prompt_obj"),
            model=model,
            model_parameters=model_parameters,
            usage_details=usage_details,
            user_id=inherited_user,
            session_id=inherited_session,
            tags=inherited_tags,
            version=inherited_version,
        )

    def retriever(
        self,
        name: str = "retrieval",
        input: Any = None,
        output: Any = None,
        metadata: dict[str, Any] | None = None,
        session_id: UUID | str | None = None,
        user_id: UUID | str | None = None,
        tags: list[str] | None = None,
        version: str | None = None,
    ) -> BaseTraceSpan:
        """Start a specialized retriever observation for vector/chunk retrieval."""
        return self.span(
            name=name,
            input=input,
            output=output,
            metadata=metadata,
            as_type="retriever",
            session_id=session_id,
            user_id=user_id,
            tags=tags,
            version=version,
        )

    def guardrail(
        self,
        name: str = "guardrail",
        input: Any = None,
        output: Any = None,
        metadata: dict[str, Any] | None = None,
        session_id: UUID | str | None = None,
        user_id: UUID | str | None = None,
        tags: list[str] | None = None,
        version: str | None = None,
    ) -> BaseTraceSpan:
        """Start a specialized guardrail observation for safety and grounding checks."""
        return self.span(
            name=name,
            input=input,
            output=output,
            metadata=metadata,
            as_type="guardrail",
            session_id=session_id,
            user_id=user_id,
            tags=tags,
            version=version,
        )

    def tool(
        self,
        name: str = "tool",
        input: Any = None,
        output: Any = None,
        metadata: dict[str, Any] | None = None,
        session_id: UUID | str | None = None,
        user_id: UUID | str | None = None,
        tags: list[str] | None = None,
        version: str | None = None,
    ) -> BaseTraceSpan:
        """Start a specialized tool observation for deterministic compute and external tools."""
        return self.span(
            name=name,
            input=input,
            output=output,
            metadata=metadata,
            as_type="tool",
            session_id=session_id,
            user_id=user_id,
            tags=tags,
            version=version,
        )

    def generation(
        self,
        name: str,
        model: str | None = None,
        model_parameters: dict[str, Any] | None = None,
        input: Any = None,
        output: Any = None,
        usage_details: dict[str, int] | None = None,
        metadata: dict[str, Any] | None = None,
        session_id: UUID | str | None = None,
        user_id: UUID | str | None = None,
        tags: list[str] | None = None,
        version: str | None = None,
        prompt_ref: PromptRef | None = None,
        prompt: Any = None,
    ) -> BaseTraceSpan:
        """Start a nested generation span for LLM calls with optional PromptRef linking."""
        meta = dict(metadata or {})
        resolved_prompt_obj = prompt
        if prompt_ref is not None:
            meta["prompt_name"] = prompt_ref.name
            meta["prompt_version"] = prompt_ref.version
            if resolved_prompt_obj is None:
                resolved_prompt_obj = prompt_ref.prompt_obj
        return self.span(
            name=name,
            input=input,
            output=output,
            metadata=meta,
            as_type="generation",
            session_id=session_id,
            user_id=user_id,
            tags=tags,
            version=version,
            model=model,
            model_parameters=model_parameters,
            usage_details=usage_details,
            prompt_obj=resolved_prompt_obj,
        )

    def embedding(
        self,
        name: str = "embedding",
        model: str | None = None,
        input: Any = None,
        output: Any = None,
        usage_details: dict[str, int] | None = None,
        metadata: dict[str, Any] | None = None,
        session_id: UUID | str | None = None,
        user_id: UUID | str | None = None,
        tags: list[str] | None = None,
        version: str | None = None,
    ) -> BaseTraceSpan:
        """Start a specialized embedding observation for dense vector generation."""
        return self.span(
            name=name,
            input=input,
            output=output,
            metadata=metadata,
            as_type="embedding",
            session_id=session_id,
            user_id=user_id,
            tags=tags,
            version=version,
            model=model,
            usage_details=usage_details,
        )

    def record_online_scores(
        self,
        scores: Mapping[str, float],
        *,
        trace_id: str | None = None,
        session_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Attach batch online RAG/Agent quality scores safely onto the active trace."""
        resolved_tid = trace_id or self.get_current_trace_id()
        for score_name, score_val in scores.items():
            try:
                self.record_score(
                    name=score_name,
                    value=float(score_val),
                    trace_id=resolved_tid,
                    session_id=session_id,
                    metadata=metadata,
                )
            except Exception as ex:
                logger.debug("online_score_record_failed", name=score_name, error=str(ex))

    def get_current_trace_id(self, span: Any = None) -> str | None:
        """Resolve active trace_id from the given span, Langfuse client, or active context."""
        return resolve_active_trace_id(ai_tracing=self, span=span)

    def record_score(
        self,
        name: str,
        value: float,
        trace_id: str | None = None,
        session_id: str | None = None,
        comment: str | None = None,
        metadata: dict[str, Any] | None = None,
        score_id: str | None = None,
        unmask_metadata_keys: set[str] | None = None,
        omit_comment_under_zdr: bool = False,
    ) -> bool:
        """Record user feedback, evaluation, or benchmark score to Langfuse."""
        if not self.client:
            return False
        try:
            scrub_pii = self.content_mode != "full"
            if (
                self.mask_input_output or self.content_mode == "metadata_only"
            ) and omit_comment_under_zdr:
                safe_comment: str | None = None
            else:
                safe_comment = (
                    scrub_sensitive_text(comment, scrub_pii=scrub_pii) if comment else None
                )

            safe_metadata: dict[str, Any] | None = None
            if metadata:
                if (
                    self.mask_input_output or self.content_mode == "metadata_only"
                ) and unmask_metadata_keys:
                    safe_metadata = {
                        k: (
                            scrub_sensitive_text(v, scrub_pii=scrub_pii)
                            if isinstance(v, str)
                            else v
                        )
                        if k in unmask_metadata_keys
                        else sanitize_payload(
                            v,
                            content_mode="metadata_only",
                            snippet_chars=self.snippet_chars,
                            _key=str(k),
                        )
                        for k, v in metadata.items()
                    }
                else:
                    safe_metadata = sanitize_payload(
                        metadata,
                        content_mode=self.content_mode,
                        snippet_chars=self.snippet_chars,
                    )

            create_kwargs: dict[str, Any] = {
                "name": name,
                "value": value,
                "trace_id": trace_id,
                "session_id": str(session_id) if session_id else None,
                "comment": safe_comment,
                "metadata": safe_metadata,
            }
            if score_id:
                try:
                    params = inspect.signature(self.client.create_score).parameters
                except (TypeError, ValueError):
                    params = {}
                if "score_id" in params:
                    create_kwargs["score_id"] = score_id
                elif "id" in params:
                    create_kwargs["id"] = score_id
                else:
                    # Langfuse Python SDK v5 accepts `score_id` (serialized to API `id`)
                    create_kwargs["score_id"] = score_id

            self.client.create_score(**create_kwargs)
            return True
        except Exception as ex:
            logger.warning(
                "langfuse_create_score_failed",
                name=name,
                error=scrub_sensitive_text(str(ex)),
            )
            return False

    def delete_score(self, score_id: str) -> bool:
        """Delete a Langfuse score by deterministic score_id (best-effort, fail-safe)."""
        if not self.client or not score_id:
            return False
        try:
            delete_fn: Any = None
            direct_delete = getattr(self.client, "delete_score", None)
            if callable(direct_delete):
                delete_fn = direct_delete
            else:
                api_client = getattr(self.client, "api", None)
                if api_client is not None:
                    scores_client = getattr(api_client, "scores", None)
                    if scores_client is not None and callable(
                        getattr(scores_client, "delete", None)
                    ):
                        delete_fn = scores_client.delete
                    else:
                        score_v2_client = getattr(api_client, "score_v_2", None)
                        if score_v2_client is not None and callable(
                            getattr(score_v2_client, "delete", None)
                        ):
                            delete_fn = score_v2_client.delete

            if delete_fn is None:
                logger.warning(
                    "langfuse_delete_score_unsupported",
                    score_id=score_id,
                )
                return False

            delete_fn(score_id)
            return True
        except Exception as ex:
            logger.warning(
                "langfuse_delete_score_failed",
                score_id=score_id,
                error=scrub_sensitive_text(str(ex)),
            )
            return False

    def flush(self) -> None:
        """Safely flush queued telemetry events to the Langfuse backend."""
        if not self.client:
            return
        try:
            self.client.flush()
        except Exception as ex:
            logger.warning(
                "ai_tracing_flush_failed",
                error=scrub_sensitive_text(str(ex)),
            )

    def shutdown(self) -> None:
        """Safely shutdown client and flush remaining events."""
        if not self.client:
            return
        try:
            self.client.shutdown()
        except Exception as ex:
            logger.warning(
                "ai_tracing_shutdown_failed",
                error=scrub_sensitive_text(str(ex)),
            )

    @staticmethod
    def format_ragflow_chunks(
        chunks: Sequence[Mapping[str, Any]] | list[dict[str, Any]],
        kb_id: str = "",
        kb_name: str = "",
    ) -> list[dict[str, Any]]:
        """Normalize raw chunks into 16-field RAGFlow schema."""
        return format_ragflow_chunks(chunks, kb_id=kb_id, kb_name=kb_name)

    @staticmethod
    def format_ragflow_retrieval_io(
        question: str,
        chunks: Sequence[Mapping[str, Any]] | list[dict[str, Any]],
        kb_id: str = "",
        kb_name: str = "",
        app_id: str = "verischolar-rag",
        dataset_version: str = "Live",
        rerank_id: str = "flashrank-ms-marco-MiniLM-L-12-v2",
        url: str = "internal://pgvector-ragflow/v1/retrieval",
        elapsed_ms: float = 0.0,
        timeout_ms: int = 2500,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Format inputs and outputs for knowledge_base.ragflow retriever observation."""
        return format_ragflow_retrieval_io(
            question=question,
            chunks=chunks,
            kb_id=kb_id,
            kb_name=kb_name,
            app_id=app_id,
            dataset_version=dataset_version,
            rerank_id=rerank_id,
            url=url,
            elapsed_ms=elapsed_ms,
            timeout_ms=timeout_ms,
        )

    async def traced_post(
        self,
        client: Any,
        url: str,
        headers: dict[str, str] | None = None,
        json_payload: dict[str, Any] | None = None,
        span: Any = None,
        *,
        parent_span: Any = None,
        timeout: float | None = None,
        **kwargs: Any,
    ) -> Any:
        """Execute HTTP POST wrapped in a child span named 'POST'."""
        target_span = span if span is not None else (parent_span or self)
        return await traced_post(
            client=client,
            url=url,
            headers=headers,
            json_payload=json_payload,
            span=target_span,
            timeout=timeout,
            **kwargs,
        )


def _is_int_convertible(val: Any) -> bool:
    try:
        int(val)
        return True
    except (ValueError, TypeError):
        return False


def _to_float_score(val: Any) -> float:
    try:
        return float(val) if val is not None else 0.0
    except (ValueError, TypeError):
        return 0.0


def format_ragflow_chunks(
    chunks: Sequence[Mapping[str, Any]] | list[dict[str, Any]],
    kb_id: str = "",
    kb_name: str = "",
) -> list[dict[str, Any]]:
    """Normalize raw chunk dictionaries into the canonical 16-field RAGFlow schema.

    Fields:
    - chunk_id: str
    - doc_id: str
    - doc_type_kwd: str (default 'academic_paper')
    - docnm_kwd: str
    - image_id: str
    - important_kwd: list[str]
    - kb_id: str
    - kb_name: str
    - mom_id: str
    - page_citation: list[int]
    - positions: list
    - content_ltks: str
    - content_with_weight: str
    - similarity: float (rounded to 4 decimals)
    - term_similarity: float (rounded to 4 decimals)
    - vector_similarity: float (rounded to 4 decimals)
    """
    formatted: list[dict[str, Any]] = []
    for c in chunks:
        if not isinstance(c, Mapping):
            continue

        chunk_id = str(c.get("chunk_id") or c.get("id") or "")
        doc_id = str(c.get("doc_id") or c.get("document_id") or "")
        doc_type_kwd = str(c.get("doc_type_kwd") or c.get("chunk_type") or "academic_paper")
        docnm_kwd = str(c.get("docnm_kwd") or c.get("document_title") or c.get("title") or "")
        image_id = str(c.get("image_id") or "")

        # important_kwd
        raw_kw = c.get("important_kwd")
        if raw_kw is not None:
            if isinstance(raw_kw, (list, tuple, set)):
                important_kwd = [str(k) for k in raw_kw]
            elif isinstance(raw_kw, str):
                important_kwd = [k.strip() for k in raw_kw.split(",") if k.strip()]
            else:
                important_kwd = [str(raw_kw)]
        else:
            fallback_kw = c.get("keywords") or c.get("key_phrases") or []
            if isinstance(fallback_kw, (list, tuple, set)):
                important_kwd = [str(k) for k in fallback_kw]
            else:
                important_kwd = []

        item_kb_id = str(c.get("kb_id") or kb_id or "")
        item_kb_name = str(c.get("kb_name") or kb_name or "")
        mom_id = str(c.get("mom_id") or c.get("section_category") or c.get("section_heading") or "")

        # page_citation
        raw_page_cit = c.get("page_citation")
        if raw_page_cit is not None:
            if isinstance(raw_page_cit, (list, tuple, set)):
                page_citation = [int(p) for p in raw_page_cit if _is_int_convertible(p)]
            elif _is_int_convertible(raw_page_cit):
                page_citation = [int(raw_page_cit)]
            else:
                page_citation = []
        elif c.get("page_number") is not None and _is_int_convertible(c.get("page_number")):
            page_citation = [int(c["page_number"])]
        elif c.get("page") is not None and _is_int_convertible(c.get("page")):
            page_citation = [int(c["page"])]
        else:
            extracted_pages: list[int] = []
            boxes = c.get("positions") or c.get("bounding_boxes") or c.get("bbox") or []
            if isinstance(boxes, (list, tuple)):
                for b in boxes:
                    if isinstance(b, (list, tuple)) and len(b) >= 5 and _is_int_convertible(b[4]):
                        p_num = int(b[4])
                        if p_num not in extracted_pages:
                            extracted_pages.append(p_num)
            page_citation = extracted_pages

        positions = list(c.get("positions") or c.get("bounding_boxes") or c.get("bbox") or [])

        # content_ltks
        if c.get("content_ltks"):
            content_ltks = str(c["content_ltks"])
        else:
            raw_text = str(c.get("content") or c.get("text") or "")
            tokens = re.findall(r"\w+", raw_text.lower())
            content_ltks = " ".join(tokens)

        # content_with_weight
        if c.get("content_with_weight"):
            content_with_weight = str(c["content_with_weight"])
        else:
            sec_heading = str(
                c.get("section_heading") or c.get("mom_id") or c.get("section_category") or ""
            ).strip()
            raw_content = str(c.get("content") or c.get("text") or "").strip()
            docnm = docnm_kwd.strip()

            header_lines: list[str] = []
            if docnm:
                header_lines.append(f"Title: {docnm}")
            if sec_heading:
                header_lines.append(f"# {sec_heading}")

            if header_lines and raw_content:
                content_with_weight = "\n".join(header_lines) + f"\n\n{raw_content}"
            elif header_lines:
                content_with_weight = "\n".join(header_lines)
            else:
                content_with_weight = raw_content

        # Scores
        raw_v_sim = (
            c.get("vector_similarity")
            if c.get("vector_similarity") is not None
            else (
                c.get("cosine_sim") if c.get("cosine_sim") is not None else c.get("max_cosine_sim")
            )
        )
        vector_similarity = round(_to_float_score(raw_v_sim), 4)

        raw_t_sim = (
            c.get("term_similarity")
            if c.get("term_similarity") is not None
            else (c.get("fts_score") if c.get("fts_score") is not None else c.get("fts_rank"))
        )
        term_similarity = round(_to_float_score(raw_t_sim), 4)

        raw_sim = (
            c.get("similarity")
            if c.get("similarity") is not None
            else (
                c.get("rerank_score")
                if c.get("rerank_score") is not None
                else (
                    c.get("rrf_score")
                    if c.get("rrf_score") is not None
                    else (
                        c.get("vector_similarity")
                        if c.get("vector_similarity") is not None
                        else (
                            c.get("cosine_sim")
                            if c.get("cosine_sim") is not None
                            else c.get("max_cosine_sim")
                        )
                    )
                )
            )
        )
        similarity = round(_to_float_score(raw_sim), 4)

        formatted.append(
            {
                "chunk_id": chunk_id,
                "doc_id": doc_id,
                "doc_type_kwd": doc_type_kwd,
                "docnm_kwd": docnm_kwd,
                "image_id": image_id,
                "important_kwd": important_kwd,
                "kb_id": item_kb_id,
                "kb_name": item_kb_name,
                "mom_id": mom_id,
                "page_citation": page_citation,
                "positions": positions,
                "content_ltks": content_ltks,
                "content_with_weight": content_with_weight,
                "similarity": similarity,
                "term_similarity": term_similarity,
                "vector_similarity": vector_similarity,
            }
        )

    return formatted


def format_ragflow_retrieval_io(
    question: str,
    chunks: Sequence[Mapping[str, Any]] | list[dict[str, Any]],
    kb_id: str = "",
    kb_name: str = "",
    app_id: str = "verischolar-rag",
    dataset_version: str = "Live",
    rerank_id: str = "flashrank-ms-marco-MiniLM-L-12-v2",
    url: str = "internal://pgvector-ragflow/v1/retrieval",
    elapsed_ms: float = 0.0,
    timeout_ms: int = 2500,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Format inputs and outputs for knowledge_base.ragflow retriever observation."""
    formatted_chunks = format_ragflow_chunks(chunks, kb_id=kb_id, kb_name=kb_name)
    input_payload = {
        "url": url,
        "app_id": app_id,
        "dataset_version": dataset_version,
        "timeout_ms": timeout_ms,
        "payload": {
            "question": question,
            "rerank_id": rerank_id,
        },
    }
    output_payload = {
        "status_code": 200,
        "elapsed_ms": elapsed_ms,
        "body": {
            "code": 0,
            "data": {
                "chunks": formatted_chunks,
                "total": len(formatted_chunks),
            },
        },
    }
    return input_payload, output_payload


async def traced_post(
    client: Any,
    url: str,
    headers: dict[str, str] | None = None,
    json_payload: dict[str, Any] | None = None,
    span: Any = None,
    *,
    parent_span: Any = None,
    timeout: float | None = None,
    **kwargs: Any,
) -> Any:
    """Async helper executing HTTP POST wrapped in a child span named 'POST'.

    Records url and sanitized payload as input, measures elapsed_ms, extracts
    token usage if present, and records status_code, elapsed_ms, and response
    summary in span output.
    """
    target_span = span if span is not None else parent_span
    clean_url = scrub_sensitive_text(url)
    clean_payload = (
        mask_payload(json_payload, mask_enabled=False) if json_payload is not None else {}
    )
    span_input = {"url": clean_url, "payload": clean_payload}

    child_span = None
    if target_span is not None:
        if hasattr(target_span, "span") and callable(target_span.span):
            child_span = target_span.span(name="POST", input=span_input)
        else:
            child_span = target_span
            if hasattr(child_span, "set_input"):
                child_span.set_input(span_input)

    start_time = time.perf_counter()
    post_kwargs: dict[str, Any] = {}
    if headers is not None:
        post_kwargs["headers"] = headers
    if json_payload is not None:
        post_kwargs["json"] = json_payload
    if timeout is not None:
        post_kwargs["timeout"] = timeout
    post_kwargs.update({k: v for k, v in kwargs.items() if k not in ("span", "parent_span")})

    is_managed_span = (
        child_span is not None
        and child_span is not target_span
        and hasattr(child_span, "__enter__")
        and hasattr(child_span, "__exit__")
    )

    ctx = child_span if is_managed_span else nullcontext(child_span)

    with ctx:
        try:
            resp = await client.post(url, **post_kwargs)
            elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)
            status_code = getattr(resp, "status_code", 200)

            body: Any = None
            if hasattr(resp, "json") and callable(resp.json):
                try:
                    body = resp.json()
                except Exception:
                    body = getattr(resp, "text", "")[:500]
            elif hasattr(resp, "text"):
                body = resp.text[:500]

            out_payload: dict[str, Any] = {
                "status_code": status_code,
                "elapsed_ms": elapsed_ms,
                "url": clean_url,
                "payload": clean_payload,
                "body": body,
            }

            if isinstance(body, dict) and "usage" in body and isinstance(body["usage"], dict):
                usage_dict = body["usage"]
                out_payload["usage"] = usage_dict
                prompt_tokens = (
                    usage_dict.get("prompt_tokens") or usage_dict.get("input_tokens") or 0
                )
                completion_tokens = (
                    usage_dict.get("completion_tokens") or usage_dict.get("output_tokens") or 0
                )
                total_tokens = usage_dict.get("total_tokens") or (prompt_tokens + completion_tokens)
                reasoning_tokens = usage_dict.get("reasoning_tokens") or 0

                if child_span is not None and hasattr(child_span, "set_usage"):
                    child_span.set_usage(
                        prompt_tokens=prompt_tokens,
                        completion_tokens=completion_tokens,
                        total_tokens=total_tokens,
                        reasoning_tokens=reasoning_tokens,
                    )
                if (
                    target_span is not None
                    and target_span is not child_span
                    and hasattr(target_span, "set_usage")
                ):
                    target_span.set_usage(
                        prompt_tokens=prompt_tokens,
                        completion_tokens=completion_tokens,
                        total_tokens=total_tokens,
                        reasoning_tokens=reasoning_tokens,
                    )

            if child_span is not None:
                if hasattr(child_span, "set_output"):
                    child_span.set_output(out_payload)
                if hasattr(child_span, "update") and status_code >= 400:
                    child_span.update(level="ERROR", status_message=f"HTTP {status_code}")

            return resp
        except Exception as ex:
            elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)
            if child_span is not None:
                if hasattr(child_span, "record_exception"):
                    child_span.record_exception(ex)
                if hasattr(child_span, "set_output"):
                    child_span.set_output(
                        {
                            "status_code": 500,
                            "elapsed_ms": elapsed_ms,
                            "url": clean_url,
                            "payload": clean_payload,
                            "error": scrub_sensitive_text(str(ex)),
                        }
                    )
            raise

    @staticmethod
    def build_reasoning_trace_metadata(
        model: str,
        reasoning_effort: str | None,
        thought_duration_seconds: float | None,
        worked_seconds: float | None = None,
        **extra: Any,
    ) -> dict[str, Any]:
        """Build normalized reasoning trace metadata for Langfuse spans and generations."""
        return build_reasoning_trace_metadata(
            model=model,
            reasoning_effort=reasoning_effort,
            thought_duration_seconds=thought_duration_seconds,
            worked_seconds=worked_seconds,
            **extra,
        )


def build_reasoning_trace_metadata(
    model: str,
    reasoning_effort: str | None,
    thought_duration_seconds: float | None,
    worked_seconds: float | None = None,
    **extra: Any,
) -> dict[str, Any]:
    """Build normalized reasoning trace metadata for Langfuse spans and generations."""
    meta: dict[str, Any] = {
        "model": model,
        "reasoning_effort": reasoning_effort,
        "thought_duration_seconds": round(thought_duration_seconds, 3)
        if thought_duration_seconds is not None
        else None,
        "worked_seconds": round(worked_seconds, 3) if worked_seconds is not None else None,
    }
    for k, v in extra.items():
        if v is not None:
            meta[k] = v
    return meta


# Alias for case-insensitive import conventions
AiTracingService = AITracingService
