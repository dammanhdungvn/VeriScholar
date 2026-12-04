"""OpenAI Flagship reasoning parameter normalization, stream delta parsing, and tool gating."""

from typing import Any

from api.core.config import is_dual_mode_model, is_reasoning_first_model, resolve_openai_model

RESPONSES_REQUIRED_FOR_TOOLS_MODELS: set[str] = {
    "gpt-6-astra",
    "gpt-6.1-sol",
    "gpt-6.2-sol",
    "gpt-6.2-astra",
}

DUAL_MODE_WITH_NONE_MODELS: set[str] = {
    "gpt-6-luna",
    "gpt-6.1-terra",
}

REASONING_EFFORT_ORDER: list[str] = [
    "none",
    "low",
    "medium",
    "high",
    "xhigh",
    "max",
]


def requires_responses_api_for_tools(model: str) -> bool:
    """Return True if model strictly requires Responses API for tool calling."""
    canonical = resolve_openai_model(model).lower()
    return canonical in RESPONSES_REQUIRED_FOR_TOOLS_MODELS or canonical.startswith(
        ("gpt-6-astra", "gpt-6.1-sol", "gpt-6.2-sol", "gpt-6.2-astra")
    )


def supports_none_reasoning(model: str) -> bool:
    """Return True if model explicitly supports reasoning_effort='none'."""
    canonical = resolve_openai_model(model).lower()
    return canonical in DUAL_MODE_WITH_NONE_MODELS or canonical.startswith(
        ("gpt-6-luna", "gpt-6.1-terra")
    )


def normalize_reasoning_effort(model: str, effort: Any) -> str | None:
    """Normalize reasoning effort level for the given model.

    Preserves canonical levels: 'none', 'low', 'medium', 'high', 'xhigh', 'max'.
    Maps aliases: 'extra_high' -> 'xhigh', 'light' -> 'low', 'off' -> 'none'.
    Enforces per-model constraints:
    - gpt-6-astra, gpt-6.1-sol: minimum 'low', upgrades 'none'/'off' to 'low'.
      Never downgrades xhigh/max.
    - gpt-6-luna, gpt-6.1-terra: preserves 'none', 'low', 'medium', 'high', 'xhigh', 'max'.
    - standard non-reasoning models (gpt-4o, gpt-4o-mini, etc.): returns None.
    """
    canonical = resolve_openai_model(model).lower()

    # Determine if model supports reasoning at all
    is_reasoning_first = is_reasoning_first_model(canonical)
    is_dual = is_dual_mode_model(canonical)

    if not is_reasoning_first and not is_dual:
        return None

    effort_raw = ""
    if effort is not None:
        if hasattr(effort, "value"):
            effort_raw = str(effort.value).strip().lower()
        else:
            effort_raw = str(effort).strip().lower()

    if effort_raw in ("extra_high", "xhigh"):
        effort_norm = "xhigh"
    elif effort_raw == "max":
        effort_norm = "max"
    elif effort_raw == "high":
        effort_norm = "high"
    elif effort_raw == "medium":
        effort_norm = "medium"
    elif effort_raw in ("low", "light"):
        effort_norm = "low"
    elif effort_raw in ("none", "off"):
        effort_norm = "none"
    elif not effort_raw:
        effort_norm = None
    else:
        effort_norm = effort_raw

    # Flagship / reasoning-first models (gpt-6-astra, gpt-6.1-sol, o1, o3)
    if is_reasoning_first:
        if effort_norm in ("none", "off"):
            return "low"
        if effort_norm in ("low", "medium", "high", "xhigh", "max"):
            return effort_norm
        return "medium"

    # Dual-mode models (gpt-6-luna, gpt-6.1-terra)
    if is_dual:
        if effort_norm in ("none", "low", "medium", "high", "xhigh", "max"):
            return effort_norm
        if not effort_raw:
            return None
        return "medium"

    return None


def build_responses_reasoning_param(
    model: str,
    effort: Any,
    summary: str = "auto",
) -> dict[str, Any] | None:
    """Build the 'reasoning' parameter dictionary for OpenAI Responses API.

    Returns:
    - None for non-reasoning models.
    - {'effort': 'none'} when effort is 'none'.
    - {'effort': normalized_effort, 'summary': summary} when effort != 'none'.
    """
    normalized = normalize_reasoning_effort(model, effort)
    if normalized is None:
        return None
    if normalized == "none":
        return {"effort": "none"}
    return {"effort": normalized, "summary": summary}


def _extract_chunk_delta_text(chunk: Any) -> str:
    """Extract string text from a streaming chunk delta."""
    delta = getattr(chunk, "delta", None)
    if delta is None and isinstance(chunk, dict):
        delta = chunk.get("delta")

    if isinstance(delta, str):
        return delta
    if hasattr(delta, "text") and isinstance(delta.text, str):
        return delta.text
    if hasattr(delta, "content") and isinstance(delta.content, str):
        return delta.content
    if isinstance(delta, dict):
        return str(delta.get("text") or delta.get("content") or "")
    return str(delta) if delta is not None else ""


def iter_responses_reasoning_and_text_deltas(
    chunk: Any,
    has_prior_summary_text: bool,
) -> list[dict[str, Any]]:
    """Parse a single Responses API chunk into reasoning or output delta events.

    Recognizes:
    - response.reasoning_summary_part.added: emits a clean paragraph separator ("\n\n")
      only if prior summary text exists and doesn't already end with "\n\n".
    - response.reasoning_summary_text.delta, response.reasoning_text.delta,
      response.reasoning.delta: yields {'type': 'reasoning', 'text': delta}.
    - response.output_text.delta, response.text.delta: yields {'type': 'delta', 'text': delta}.
    """
    chunk_type = getattr(chunk, "type", None) or (
        chunk.get("type") if isinstance(chunk, dict) else None
    )
    if not chunk_type:
        return []

    if chunk_type == "response.reasoning_summary_part.added":
        if has_prior_summary_text:
            return [{"type": "reasoning", "text": "\n\n"}]
        return []

    if chunk_type in (
        "response.reasoning_summary_text.delta",
        "response.reasoning_text.delta",
        "response.reasoning.delta",
    ):
        text = _extract_chunk_delta_text(chunk)
        if text:
            return [{"type": "reasoning", "text": text}]
        return []

    if chunk_type in ("response.output_text.delta", "response.text.delta"):
        text = _extract_chunk_delta_text(chunk)
        if text:
            return [{"type": "delta", "text": text}]
        return []

    return []


def extract_chat_completion_delta_parts(delta: Any) -> list[dict[str, str]]:
    """Extract reasoning content and output text from Chat Completions delta."""
    parts: list[dict[str, str]] = []

    r_text = getattr(delta, "reasoning_content", None)
    if r_text is None and isinstance(delta, dict):
        r_text = delta.get("reasoning_content")
    if r_text is None:
        r_text = getattr(delta, "reasoning", None)
        if r_text is None and isinstance(delta, dict):
            r_text = delta.get("reasoning")

    if isinstance(r_text, str) and r_text:
        parts.append({"type": "reasoning", "text": r_text})

    c_text = getattr(delta, "content", None)
    if c_text is None and isinstance(delta, dict):
        c_text = delta.get("content")

    if isinstance(c_text, str) and c_text:
        parts.append({"type": "delta", "text": c_text})

    return parts
