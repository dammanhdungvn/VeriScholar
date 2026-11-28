"""Unified session and thread title formatting and LLM auto-naming service."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

import structlog
from api.agents.openai_reasoning import build_responses_reasoning_param

if TYPE_CHECKING:
    from openai import AsyncOpenAI

logger = structlog.get_logger("api.services.thread_title")

DEFAULT_THREAD_TITLES: dict[str, str] = {
    "reading_sub": "New Chat",
    "graph": "New Graph Chat",
    "notes": "New Study Chat",
}

_PLACEHOLDER_THREAD_TITLES: frozenset[str] = frozenset(
    {
        *(title.lower() for title in DEFAULT_THREAD_TITLES.values()),
        "main discussion",
        "knowledge graph inquiry",
        "graph chat thread",
        "untitled",
        "untitled chat",
        "new thread",
    }
)

_GENERIC_READING_SESSION_TITLES: frozenset[str] = frozenset(
    {
        "new reading session",
        "phiên nghiên cứu",
        "untitled",
        "untitled reading",
    }
)

_AUTO_CHAT_RE = re.compile(r"^chat\s+\d+$", re.IGNORECASE)
_LEGACY_VI_SESSION_RE = re.compile(r"^phiên\s+(?:nghiên cứu|đồ thị|viết)\b", re.IGNORECASE)
_SURROUNDING_QUOTES = "\"'`“”‘’"
_TRAILING_PUNCT = ".,!?;:—–-"


def format_reading_session_title(document_titles: list[str]) -> str:
    """Format top-level Reading session title from attached document titles."""
    cleaned = [t.strip() for t in document_titles if isinstance(t, str) and t.strip()]
    if not cleaned:
        return "Untitled Reading"
    if len(cleaned) == 1:
        return cleaned[0][:255]
    return f"{cleaned[0]} + {len(cleaned) - 1} papers"[:255]


def is_generic_reading_session_title(title: str | None) -> bool:
    """Return True if a Reading session title is still a generic placeholder."""
    if not title or not title.strip():
        return True
    normalized = re.sub(r"\s+", " ", title.strip()).lower()
    if normalized in _GENERIC_READING_SESSION_TITLES:
        return True
    return normalized.startswith("phiên nghiên cứu ")


def is_placeholder_thread_title(title: str | None) -> bool:
    """Return True if a conversation thread title should be auto-named after turn 1."""
    if not title or not title.strip():
        return True
    normalized = re.sub(r"\s+", " ", title.strip()).lower()
    if normalized in _PLACEHOLDER_THREAD_TITLES:
        return True
    if _AUTO_CHAT_RE.match(normalized):
        return True
    if _LEGACY_VI_SESSION_RE.match(normalized):
        return True
    return False


def _sanitize_title_text(raw: str) -> str:
    """Normalize LLM or prompt text into a clean single-line title."""
    first_line = next((ln.strip() for ln in raw.splitlines() if ln.strip()), "")
    if not first_line:
        return ""
    cleaned = re.sub(r"^(?:#+\s*|[-*•]\s*)", "", first_line)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    cleaned = cleaned.strip(_SURROUNDING_QUOTES).strip()
    cleaned = cleaned.rstrip(_TRAILING_PUNCT).strip()
    cleaned = cleaned.strip(_SURROUNDING_QUOTES).strip()
    return cleaned[:255]


def _fallback_title_from_prompt(user_prompt: str, max_words: int = 6) -> str:
    """Deterministically build a concise fallback title from the first words of user_prompt."""
    cleaned = _sanitize_title_text(user_prompt or "")
    if not cleaned:
        return DEFAULT_THREAD_TITLES["reading_sub"]
    words = cleaned.split()[:max_words]
    candidate = " ".join(words).rstrip(_TRAILING_PUNCT).strip(_SURROUNDING_QUOTES).strip()
    return candidate[:255] if candidate else DEFAULT_THREAD_TITLES["reading_sub"]


async def generate_concise_thread_title(
    user_prompt: str,
    assistant_excerpt: str,
    *,
    client: AsyncOpenAI | None,
    model: str = "gpt-6-luna",
) -> str:
    """Generate a 3-6 word thread title via OpenAI Responses API with deterministic fallback."""
    fallback = _fallback_title_from_prompt(user_prompt)
    if client is None or not (user_prompt and user_prompt.strip()):
        return fallback

    developer_prompt = (
        "Generate a concise 3 to 6 word title summarizing the user's research question. "
        "Match the exact language of the user prompt. "
        "Return ONLY the title text with no quotation marks, no trailing period, and no preamble."
    )
    user_content = f"User question:\n{user_prompt.strip()[:400]}"
    if assistant_excerpt and assistant_excerpt.strip():
        user_content += f"\n\nAssistant excerpt:\n{assistant_excerpt.strip()[:300]}"

    try:
        resp_kwargs: dict[str, Any] = {
            "model": model,
            "max_output_tokens": 24,
            "input": [
                {"role": "developer", "content": developer_prompt},
                {"role": "user", "content": user_content},
            ],
        }
        reasoning_param = build_responses_reasoning_param(model, "none")
        if reasoning_param is not None:
            resp_kwargs["reasoning"] = reasoning_param

        resp = await client.responses.create(**resp_kwargs)
        raw_output = getattr(resp, "output_text", None)
        if not raw_output and isinstance(resp, dict):
            raw_output = resp.get("output_text")
        sanitized = _sanitize_title_text(str(raw_output or ""))
        if sanitized and not is_placeholder_thread_title(sanitized):
            return sanitized
    except Exception as exc:
        logger.warning("thread_title_llm_fallback", error=str(exc), model=model)

    return fallback
