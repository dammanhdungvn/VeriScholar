"""Core PromptManager Service with Dynamic Langfuse Sync & Offline Fallback.

Provides a unified prompt management interface for VeriScholar:
- Loads git-backed YAML prompts from `apps/api/src/api/prompts/`
- Performs safe Mustache variable interpolation preserving LaTeX backslashes
- Dynamically synchronizes prompts from Langfuse when configured
- Falls back gracefully to local YAML definitions on network or configuration errors
- Caches compiled prompts in-memory with TTL (< 0.5ms lookup)
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import yaml
from api.core.config import settings

logger = logging.getLogger(__name__)


@dataclass
class CompiledPrompt:
    """Compiled prompt object returned by PromptManager."""

    name: str
    version: str
    system_prompt: str
    user_prompt: str | None
    model_params: dict[str, Any]
    source: Literal["langfuse", "local_yaml"]
    prompt_obj: Any = None


class PromptManager:
    """Manages prompt templates with dynamic Langfuse sync and offline YAML fallback."""

    def __init__(
        self,
        cache_ttl_seconds: int = 60,
        prompts_dir: Path | str | None = None,
        langfuse_client: Any = None,
    ) -> None:
        """Initialize PromptManager with cache TTL and prompts directory.

        Args:
            cache_ttl_seconds: Time-to-live for cached prompts in seconds (default: 60).
            prompts_dir: Path to directory containing local prompt YAML files.
            langfuse_client: Optional Langfuse client instance (injected for testing).
        """
        self.cache_ttl_seconds = cache_ttl_seconds

        if prompts_dir is not None:
            self.prompts_dir = Path(prompts_dir)
        else:
            self.prompts_dir = Path(__file__).resolve().parent.parent / "prompts"

        self._cache: dict[tuple[str, str, Any], tuple[CompiledPrompt, float]] = {}
        self._langfuse_prompt_cache: dict[tuple[str, str], tuple[Any, float]] = {}
        self._langfuse_miss_cache: dict[tuple[str, str], float] = {}

        if langfuse_client is not None:
            self._langfuse_client: Any = langfuse_client
        else:
            self._langfuse_client = self._init_langfuse_client()

    def _init_langfuse_client(self) -> Any:
        """Reuse the shared singleton Langfuse client from AITracingService."""
        has_credentials = bool(settings.LANGFUSE_PUBLIC_KEY and settings.LANGFUSE_SECRET_KEY)
        is_not_test = settings.ENVIRONMENT != "test"

        if not (has_credentials and is_not_test):
            return None

        try:
            from api.services.ai_tracing_service import get_ai_tracing_service

            return get_ai_tracing_service().client
        except Exception as exc:
            logger.warning("Failed to resolve shared Langfuse client: %s", exc)
            return None

    def _langfuse_available(self) -> bool:
        """Return True if Langfuse client is initialized and available."""
        return self._langfuse_client is not None

    @staticmethod
    def _interpolate(template: str, variables: dict[str, Any] | None) -> str:
        """Interpolate mustache variables {{ var }} preserving LaTeX backslashes."""
        if not template:
            return template
        vars_dict = variables or {}

        def replace_fn(match: re.Match[str]) -> str:
            var_name = match.group(1)
            if var_name in vars_dict:
                val = vars_dict[var_name]
                return str(val) if val is not None else ""
            return match.group(0)

        # Callable replace_fn ensures backslashes in replacement and template are not corrupted
        return re.sub(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}", replace_fn, template)

    @staticmethod
    def _make_cache_key(obj: Any) -> Any:
        """Convert arbitrary variables dictionary or structure into a hashable cache key."""
        if obj is None:
            return None
        if isinstance(obj, dict):
            return tuple(sorted((k, PromptManager._make_cache_key(v)) for k, v in obj.items()))
        if isinstance(obj, (list, tuple)):
            return tuple(PromptManager._make_cache_key(item) for item in obj)
        return obj

    def _compile_langfuse_prompt(
        self,
        prompt: Any,
        prompt_name: str,
        variables: dict[str, Any] | None,
    ) -> CompiledPrompt:
        """Compile a prompt fetched from Langfuse SDK."""
        vars_dict = variables or {}
        compiled_res = prompt.compile(**vars_dict)

        name = getattr(prompt, "name", prompt_name)
        version = str(getattr(prompt, "version", "1"))
        config = getattr(prompt, "config", None)
        if not isinstance(config, dict):
            config = getattr(prompt, "model_params", {})
        model_params = config if isinstance(config, dict) else {}

        if isinstance(compiled_res, list):
            # Langfuse ChatPromptClient returns list of chat message dicts / objects
            system_parts: list[str] = []
            user_parts: list[str] = []
            for msg in compiled_res:
                role = msg.get("role") if isinstance(msg, dict) else getattr(msg, "role", "")
                content = (
                    msg.get("content") if isinstance(msg, dict) else getattr(msg, "content", "")
                )
                if role == "system":
                    system_parts.append(str(content))
                elif role == "user":
                    user_parts.append(str(content))
            system_prompt = "\n\n".join(system_parts) if system_parts else ""
            user_prompt = "\n\n".join(user_parts) if user_parts else None
        elif isinstance(compiled_res, str):
            system_prompt = compiled_res
            user_prompt = None
        else:
            system_prompt = str(compiled_res)
            user_prompt = None

        return CompiledPrompt(
            name=name,
            version=version,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            model_params=model_params,
            source="langfuse",
            prompt_obj=prompt,
        )

    def _load_from_local_yaml(
        self,
        clean_name: str,
        variables: dict[str, Any] | None,
    ) -> CompiledPrompt:
        """Load and compile prompt template from local YAML file."""
        yaml_file = self.prompts_dir / f"{clean_name}.yaml"
        if not yaml_file.is_file():
            raise FileNotFoundError(
                f"Local prompt YAML not found for '{clean_name}' at {yaml_file}"
            )

        with open(yaml_file, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)

        if not isinstance(data, dict):
            raise ValueError(f"Invalid YAML content in {yaml_file}: expected dictionary")

        name = str(data.get("name", clean_name))
        version = str(data.get("version", "1.0.0"))
        model_params = data.get("model_params", {})
        if not isinstance(model_params, dict):
            model_params = {}

        raw_system = data.get("system_template", "")
        system_prompt = self._interpolate(raw_system, variables)

        raw_user = data.get("user_template")
        if raw_user is not None and isinstance(raw_user, str):
            user_prompt: str | None = self._interpolate(raw_user, variables)
        else:
            user_prompt = None

        return CompiledPrompt(
            name=name,
            version=version,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            model_params=model_params,
            source="local_yaml",
        )

    def get_prompt(
        self,
        prompt_name: str,
        label: str = "production",
        variables: dict[str, Any] | None = None,
        fallback_to_local: bool = True,
    ) -> CompiledPrompt:
        """Retrieve and compile a prompt by name.

        Attempts to fetch from Langfuse first if configured. Falls back to local
        git-backed YAML prompt definitions on error or offline mode.

        Args:
            prompt_name: Name of the prompt (e.g. 'synthesis/cluster_dossier').
            label: Langfuse deployment label (default: 'production').
            variables: Optional substitution variables for Mustache templating.
            fallback_to_local: Whether to fallback to local YAML if Langfuse fetch fails.

        Returns:
            CompiledPrompt dataclass containing rendered system/user prompts and metadata.

        Raises:
            FileNotFoundError: If prompt is not found locally and Langfuse is unavailable.
            RuntimeError: If Langfuse is unavailable and fallback_to_local is False.
        """
        clean_name = prompt_name[:-5] if prompt_name.endswith(".yaml") else prompt_name
        cache_key = (clean_name, label, self._make_cache_key(variables))

        if self.cache_ttl_seconds > 0 and cache_key in self._cache:
            entry, cached_at = self._cache[cache_key]
            if time.monotonic() - cached_at < self.cache_ttl_seconds:
                return entry

        if self._langfuse_available():
            lf_key = (clean_name, label)
            now_mono = time.monotonic()

            # 1. Reuse cached raw Langfuse prompt template even when per-request `variables` differ
            if self.cache_ttl_seconds > 0 and lf_key in self._langfuse_prompt_cache:
                cached_prompt, cached_at = self._langfuse_prompt_cache[lf_key]
                if now_mono - cached_at < self.cache_ttl_seconds:
                    compiled = self._compile_langfuse_prompt(cached_prompt, clean_name, variables)
                    self._cache[cache_key] = (compiled, now_mono)
                    return compiled

            # 2. Skip remote Langfuse fetch while negative-cache cooldown is active
            # (e.g. 404 or transient DNS/network failure)
            miss_until = self._langfuse_miss_cache.get(lf_key)
            if miss_until is not None and now_mono < miss_until and fallback_to_local:
                compiled = self._load_from_local_yaml(clean_name, variables)
                if self.cache_ttl_seconds > 0:
                    self._cache[cache_key] = (compiled, now_mono)
                return compiled

            try:
                langfuse_prompt = self._langfuse_client.get_prompt(
                    name=clean_name,
                    label=label,
                    cache_ttl_seconds=self.cache_ttl_seconds,
                )
                if langfuse_prompt is not None:
                    self._langfuse_miss_cache.pop(lf_key, None)
                    if self.cache_ttl_seconds > 0:
                        self._langfuse_prompt_cache[lf_key] = (langfuse_prompt, time.monotonic())
                    compiled = self._compile_langfuse_prompt(langfuse_prompt, clean_name, variables)
                    if self.cache_ttl_seconds > 0:
                        self._cache[cache_key] = (compiled, time.monotonic())
                    return compiled
            except Exception as exc:
                err_str = str(exc)
                cooldown = 300.0 if ("NotFound" in err_str or "404" in err_str) else 60.0
                if self.cache_ttl_seconds > 0:
                    self._langfuse_miss_cache[lf_key] = time.monotonic() + cooldown
                logger.warning(
                    "langfuse_prompt_fetch_failed: prompt=%s label=%s error=%s",
                    clean_name,
                    label,
                    exc,
                )
                if not fallback_to_local:
                    raise
        else:
            if not fallback_to_local:
                raise RuntimeError(
                    f"Langfuse is not configured and fallback_to_local is False for '{clean_name}'"
                )

        compiled = self._load_from_local_yaml(clean_name, variables)
        if self.cache_ttl_seconds > 0:
            self._cache[cache_key] = (compiled, time.monotonic())
        return compiled

    def clear_cache(self) -> None:
        """Clear the in-memory prompt cache."""
        self._cache.clear()
        self._langfuse_prompt_cache.clear()
        self._langfuse_miss_cache.clear()


_prompt_manager: PromptManager | None = None


def get_prompt_manager() -> PromptManager:
    """Singleton getter for global PromptManager."""
    global _prompt_manager
    if _prompt_manager is None:
        _prompt_manager = PromptManager()
    return _prompt_manager
