import os
from pathlib import Path
from typing import Any, Literal

from dotenv import load_dotenv
from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def find_repo_root() -> Path:
    """Dynamically locates the monorepo root directory."""
    curr = Path(__file__).resolve()
    for parent in curr.parents:
        if (parent / "pnpm-workspace.yaml").exists() or (parent / "packages" / "core").exists():
            return parent
    return curr.parents[4]


# Monorepo Root Directory
ROOT_DIR = find_repo_root()


def get_default_reload_dirs() -> list[str]:
    """Dynamically resolves watch directories for uvicorn reloader."""
    api_src = ROOT_DIR / "apps" / "api" / "src"
    core_src = ROOT_DIR / "packages" / "core" / "src"
    dirs: list[str] = []
    if api_src.exists():
        dirs.append(str(api_src))
    if core_src.exists():
        dirs.append(str(core_src))
    return dirs or ["src"]


def get_env_files() -> tuple[str, ...]:
    """Dynamically resolves environment configuration files with environment override precedence."""
    app_env = os.getenv("APP_ENV") or os.getenv("ENVIRONMENT") or "development"
    files = [
        str(ROOT_DIR / ".env"),
        str(ROOT_DIR / "apps" / "api" / ".env"),
        str(ROOT_DIR / f".env.{app_env}"),
        str(ROOT_DIR / "apps" / "api" / f".env.{app_env}"),
        ".env",
    ]
    for f in files:
        if Path(f).exists():
            load_dotenv(f, override=False)
    return tuple(files)


OPENAI_FLAGSHIP_MODELS: frozenset[str] = frozenset(
    {
        "gpt-6-luna",
        "gpt-6.1-terra",
        "gpt-6.1-sol",
        "gpt-6-astra",
    }
)

OPENAI_REASONING_FIRST_MODELS: frozenset[str] = frozenset(
    {
        "gpt-6-astra",
        "gpt-6.1-sol",
        "gpt-6.2-sol",
        "gpt-6.2-astra",
        "o1",
        "o3-mini",
        "o1-mini",
    }
)

OPENAI_DUAL_MODE_MODELS: frozenset[str] = frozenset(
    {
        "gpt-6-luna",
        "gpt-6.1-terra",
    }
)

MODEL_ALIASES: dict[str, str] = {
    "luna": "gpt-6-luna",
    "terra": "gpt-6.1-terra",
    "sol": "gpt-6.1-sol",
    "astra": "gpt-6-astra",
}

VALID_OPENAI_MODELS: frozenset[str] = frozenset(
    {
        "gpt-6-luna",
        "gpt-6.1-terra",
        "gpt-6.1-sol",
        "gpt-6-astra",
        "gpt-6.2-sol",
        "gpt-6.2-astra",
        "gpt-4o",
        "gpt-4o-mini",
        "o3-mini",
        "o1",
        "gpt-4.1",
        "gpt-4.1-mini",
        "o1-mini",
        "gpt-4-turbo",
    }
)

AZURE_OPENAI_DEFAULT_MODEL_MAP: dict[str, str] = {
    "gpt-6-luna": "gpt-6-luna",
    "gpt-6.1-terra": "gpt-6-luna",
    "gpt-6.1-sol": "gpt-6.2-sol",
    "gpt-6-astra": "gpt-6.2-astra",
    "gpt-6.2-sol": "gpt-6.2-sol",
    "gpt-6.2-astra": "gpt-6.2-astra",
}


def _normalize_openai_compatible_base_url(url: str) -> str:
    """Normalize an OpenAI-compatible base URL (strips trailing /responses or /chat/completions)."""
    cleaned = (url or "").strip().rstrip("/")
    for suffix in ("/responses", "/chat/completions"):
        if cleaned.lower().endswith(suffix):
            cleaned = cleaned[: -len(suffix)].rstrip("/")
    return cleaned


def resolve_openai_model(requested_model: str | None) -> str:
    """Resolve and normalize requested OpenAI model.

    Preserves valid requested models:
    - Flagship: gpt-6-luna (default), gpt-6.1-terra, gpt-6.1-sol, gpt-6-astra
    - Fallback: gpt-4o, gpt-4o-mini, o3-mini, o1, gpt-4.1, gpt-4.1-mini, o1-mini, gpt-4-turbo

    Maps aliases ('luna', 'terra', 'sol', 'astra') to their corresponding full model names.
    Maps invalid, empty, or unknown model names to 'gpt-6-luna'.
    """
    if not requested_model:
        return "gpt-6-luna"
    cleaned = requested_model.strip()
    if not cleaned:
        return "gpt-6-luna"
    if cleaned in VALID_OPENAI_MODELS:
        return cleaned
    cleaned_lower = cleaned.lower()
    if cleaned_lower in VALID_OPENAI_MODELS:
        return cleaned_lower
    if cleaned_lower in MODEL_ALIASES:
        return MODEL_ALIASES[cleaned_lower]
    return "gpt-6-luna"


def resolve_provider_model(requested_model: str | None, provider: str | None = None) -> str:
    """Resolve canonical model name to the active provider's deployed model identifier.

    For provider='azure', maps canonical UI model names to the configured Azure AI Foundry
    deployments (e.g. gpt-6.1-sol -> gpt-6.2-sol, gpt-6-astra -> gpt-6.2-astra).
    For all other providers, returns the canonical OpenAI model name unchanged.
    """
    canonical = resolve_openai_model(requested_model)
    active_provider = provider
    if active_provider is None:
        cfg = globals().get("settings")
        active_provider = getattr(cfg, "LLM_PROVIDER", "openai") if cfg is not None else "openai"
    if str(active_provider or "").strip().lower() != "azure":
        return canonical

    cfg = globals().get("settings")
    azure_map = {
        **AZURE_OPENAI_DEFAULT_MODEL_MAP,
        "gpt-6-luna": getattr(cfg, "AZURE_OPENAI_MODEL", None) or "gpt-6-luna",
        "gpt-6.1-terra": getattr(cfg, "AZURE_OPENAI_MODEL_TERRA", None) or "gpt-6-luna",
        "gpt-6.1-sol": getattr(cfg, "AZURE_OPENAI_MODEL_SOL", None) or "gpt-6.2-sol",
        "gpt-6-astra": getattr(cfg, "AZURE_OPENAI_MODEL_ASTRA", None) or "gpt-6.2-astra",
    }
    return azure_map.get(canonical, canonical)


def is_reasoning_first_model(model: str) -> bool:
    """Check if model requires reasoning tokens and omits temperature."""
    canonical = resolve_openai_model(model)
    m = canonical.lower()
    return m in OPENAI_REASONING_FIRST_MODELS or m.startswith(
        ("gpt-6-astra", "gpt-6.1-sol", "gpt-6.2-sol", "gpt-6.2-astra", "o1", "o3")
    )


def is_dual_mode_model(model: str) -> bool:
    """Check if model supports both reasoning and temperature depending on effort."""
    canonical = resolve_openai_model(model)
    m = canonical.lower()
    return m in OPENAI_DUAL_MODE_MODELS or m.startswith(("gpt-6-luna", "gpt-6.1-terra"))


def get_openai_dispatch_params(
    model: str,
    reasoning_effort: Any = None,
    default_temperature: float = 0.3,
) -> dict[str, Any]:
    """Calculate model-aware execution parameters for OpenAI chat completions.

    - Reasoning-first models (gpt-6-astra, gpt-6.1-sol, o1, o3):
      Always omit temperature. Pass reasoning_effort ('low', 'medium', or 'high').
      If reasoning_effort is 'off', 'none', or missing, fall back to 'medium'.
    - Dual-mode models (gpt-6-luna, gpt-6.1-terra):
      When reasoning is enabled ('low', 'medium', 'high', 'extra_high', 'xhigh', 'max'):
        Omit temperature, pass normalized reasoning_effort ('low', 'medium', 'high').
      When reasoning is disabled ('off', 'none', None, ''):
        Pass temperature 1.0 (never 0.3), omit reasoning_effort.
    - Standard/legacy models (gpt-4o, gpt-4o-mini, etc.):
      Pass default_temperature, omit reasoning_effort.
    """
    canonical_model = resolve_openai_model(model)
    m = canonical_model.lower()
    effort_raw = ""
    if reasoning_effort is not None:
        if hasattr(reasoning_effort, "value"):
            effort_raw = str(reasoning_effort.value).strip().lower()
        else:
            effort_raw = str(reasoning_effort).strip().lower()

    # Normalize effort values
    effort_norm: str | None = None
    if effort_raw in ("extra_high", "xhigh", "max", "high"):
        effort_norm = "high"
    elif effort_raw in ("low", "light"):
        effort_norm = "low"
    elif effort_raw == "medium":
        effort_norm = "medium"
    elif effort_raw in ("off", "none"):
        effort_norm = "off"

    if is_reasoning_first_model(m):
        chosen_effort = effort_norm if effort_norm in ("low", "medium", "high") else "medium"
        return {"reasoning_effort": chosen_effort}

    if is_dual_mode_model(m):
        if effort_norm in ("low", "medium", "high"):
            return {"reasoning_effort": effort_norm}
        return {"temperature": 1.0}

    return {"temperature": default_temperature}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=get_env_files(),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    PROJECT_NAME: str = "VeriScholar API"
    VERSION: str = "0.1.0"
    ENVIRONMENT: Literal["development", "production", "test"] = "development"

    # Server settings
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    DEBUG: bool = False
    RELOAD_DIRS: list[str] = Field(default_factory=get_default_reload_dirs)

    # Storage settings (CAS Physical Blobs & Rotating Logs)
    STORAGE_DIR: Path = ROOT_DIR / "storage" / "blobs"
    LOGS_DIR: Path = ROOT_DIR / "storage" / "logs"
    WRITING_WORKSPACES_DIR: str = "./storage/writing_workspaces"

    @model_validator(mode="after")
    def resolve_storage_dir_alias(self) -> "Settings":
        """Honors CAS_STORAGE_ROOT env var when STORAGE_DIR is not explicitly passed."""
        cas_root = os.getenv("CAS_STORAGE_ROOT")
        if "STORAGE_DIR" not in self.model_fields_set and cas_root:
            self.STORAGE_DIR = Path(cas_root)
        return self

    # Logging settings
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    LOG_FORMAT: Literal["console", "json"] = "console"
    SQL_ECHO: bool = False

    # Authentication & JWT settings
    JWT_SECRET_KEY: str = "verischolar-super-secure-jwt-secret-key-2026-production-grade"
    JWT_ALGORITHM: str = "HS256"
    BYOK_ENCRYPTION_KEY: str = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
    ACCESS_TOKEN_EXPIRE_SECONDS: int = 7200  # 2 hours standard
    REMEMBER_ME_ACCESS_TOKEN_EXPIRE_SECONDS: int = 2592000  # 30 days for persistent session
    REFRESH_TOKEN_EXPIRE_SECONDS: int = 7776000  # 90 days durable refresh
    GOOGLE_CLIENT_ID: str = ""
    GITHUB_CLIENT_ID: str = ""
    GITHUB_CLIENT_SECRET: str = ""

    # SMTP & Email Delivery settings
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = "onboarding@resend.dev"
    SMTP_FROM_NAME: str = "VeriScholar Academic Platform"
    RESEND_API_KEY: str = ""
    RESEND_FROM_EMAIL: str = "onboarding@resend.dev"
    APP_PUBLIC_URL: str = "http://localhost:5173"

    # Langfuse AI Observability & Tracing settings
    LANGFUSE_ENABLED: bool = False
    LANGFUSE_PUBLIC_KEY: str | None = None
    LANGFUSE_SECRET_KEY: SecretStr | None = None
    LANGFUSE_HOST: str = "https://cloud.langfuse.com"
    LANGFUSE_BASE_URL: str | None = None
    LANGFUSE_SAMPLE_RATE: float = 1.0
    LANGFUSE_MASK_INPUT_OUTPUT: bool = False
    LANGFUSE_CONTENT_MODE: Literal["full", "redacted", "metadata_only"] | None = None
    LANGFUSE_REDACTED_SNIPPET_CHARS: int = 500
    LANGFUSE_ENVIRONMENT: str | None = None

    # System Monitoring & Alerting settings
    SENTRY_DSN: str | None = None
    ALERT_WEBHOOK_URL: str | None = None
    E2B_LATEX_TEMPLATE: str = "base"

    # Reasoning Mode settings (5.6-luna)
    REASONING_EFFORT: Literal["low", "medium", "high"] = "medium"
    STREAM_REASONING_TOKENS: bool = True

    # Cohere Reranker settings
    COHERE_API_KEY: SecretStr | None = None
    COHERE_RERANK_MODEL: str = "rerank-v3.5"
    COHERE_RELEVANCE_THRESHOLD: float = 0.35

    # Azure Document Intelligence settings
    AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT: str | None = None
    AZURE_DOCUMENT_INTELLIGENCE_KEY: SecretStr | None = None

    @model_validator(mode="after")
    def resolve_langfuse_settings(self) -> "Settings":
        """Synchronize LANGFUSE_BASE_URL with LANGFUSE_HOST, auto-enable if keys exist,
        and set privacy defaults.
        """
        if self.LANGFUSE_BASE_URL:
            self.LANGFUSE_HOST = self.LANGFUSE_BASE_URL
        if self.LANGFUSE_PUBLIC_KEY and self.LANGFUSE_SECRET_KEY:
            # Auto-enable if keys exist and not explicitly set, except in test mode
            if "LANGFUSE_ENABLED" not in self.model_fields_set and self.ENVIRONMENT != "test":
                self.LANGFUSE_ENABLED = True
        if not self.LANGFUSE_ENVIRONMENT:
            if self.ENVIRONMENT == "development":
                self.LANGFUSE_ENVIRONMENT = "verischolar-dev"
            elif self.ENVIRONMENT == "production":
                self.LANGFUSE_ENVIRONMENT = "verischolar-prod"
            else:
                self.LANGFUSE_ENVIRONMENT = "test"
        if "LANGFUSE_MASK_INPUT_OUTPUT" not in self.model_fields_set:
            self.LANGFUSE_MASK_INPUT_OUTPUT = False
        if self.LANGFUSE_CONTENT_MODE is None:
            if self.LANGFUSE_MASK_INPUT_OUTPUT:
                self.LANGFUSE_CONTENT_MODE = "metadata_only"
            elif self.ENVIRONMENT == "production":
                self.LANGFUSE_CONTENT_MODE = "redacted"
            else:
                self.LANGFUSE_CONTENT_MODE = "full"
        elif "LANGFUSE_MASK_INPUT_OUTPUT" not in self.model_fields_set:
            self.LANGFUSE_MASK_INPUT_OUTPUT = self.LANGFUSE_CONTENT_MODE == "metadata_only"
        return self

    @property
    def resolved_langfuse_environment(
        self,
    ) -> Literal["verischolar-dev", "verischolar-prod", "test"]:
        if self.ENVIRONMENT == "production":
            return "verischolar-prod"
        if self.ENVIRONMENT == "test":
            return "test"
        return "verischolar-dev"

    @model_validator(mode="after")
    def validate_azure_credentials(self) -> "Settings":
        """Heuristic guard: Auto-fix if Azure endpoint and key are accidentally swapped
        in configuration.
        """
        if (
            self.AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT
            and not self.AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT.startswith(("http://", "https://"))
            and self.AZURE_DOCUMENT_INTELLIGENCE_KEY
            and self.AZURE_DOCUMENT_INTELLIGENCE_KEY.get_secret_value().startswith(
                ("http://", "https://")
            )
        ):
            swapped_endpoint = self.AZURE_DOCUMENT_INTELLIGENCE_KEY.get_secret_value()
            swapped_key = self.AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT
            self.AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT = swapped_endpoint
            self.AZURE_DOCUMENT_INTELLIGENCE_KEY = SecretStr(swapped_key)
        return self

    # Database settings (PostgreSQL + pgvector)
    DATABASE_URL: str = "postgresql+asyncpg://verischolar:verischolar@localhost:5432/verischolar"
    TEST_DATABASE_URL: str | None = None

    # Redis Cache & Background Tasks
    REDIS_URL: str = "redis://localhost:6379/0"

    @field_validator("DATABASE_URL", mode="after")
    @classmethod
    def assemble_async_db_url(cls, v: str) -> str:
        """Ensures asyncpg driver prefix is used for SQLAlchemy async engine."""
        if v.startswith("postgresql://"):
            return v.replace("postgresql://", "postgresql+asyncpg://", 1)
        if v.startswith("postgres://"):
            return v.replace("postgres://", "postgresql+asyncpg://", 1)
        return v

    # LLM Inference Providers
    LLM_PROVIDER: Literal["mock", "docker-model-runner", "openai", "azure", "gemini", "ollama"] = (
        "docker-model-runner"
    )

    @field_validator("LLM_PROVIDER", mode="before")
    @classmethod
    def normalize_llm_provider(cls, v: Any) -> Any:
        """Normalize provider aliases (e.g. 'azure-openai' -> 'azure')."""
        if isinstance(v, str):
            cleaned = v.strip().lower()
            if cleaned in ("azure-openai", "azure_openai", "azure-foundry", "azure_foundry"):
                return "azure"
            return cleaned
        return v

    @model_validator(mode="after")
    def validate_non_prod_mock_provider(self) -> "Settings":
        """Strict production guard: LLM_PROVIDER='mock' is forbidden in production environments."""
        if self.ENVIRONMENT == "production" and self.LLM_PROVIDER == "mock":
            raise ValueError("LLM_PROVIDER='mock' is forbidden when ENVIRONMENT='production'.")
        return self

    # Docker Model Runner settings
    DMR_BASE_URL: str = "http://localhost:12434/engines/llama.cpp/v1"
    DMR_MODEL: str = "ai/smollm2"

    # Cloud LLM Settings (SecretStr ensures no accidental leaks in logs/prints)
    OPENAI_API_KEY: SecretStr | None = None
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    OPENAI_MODEL: str = "gpt-6-luna"
    OPENAI_EMBEDDING_API_KEY: SecretStr | None = None
    OPENAI_EMBEDDING_BASE_URL: str | None = None
    OPENAI_EMBEDDING_MODEL: str = "text-embedding-3-small"

    # Azure AI Foundry / Azure OpenAI Settings (OpenAI Responses v1 compatible)
    AZURE_OPENAI_API_KEY: SecretStr | None = None
    AZURE_OPENAI_BASE_URL: str = ""
    AZURE_OPENAI_MODEL: str = "gpt-6-luna"
    AZURE_OPENAI_MODEL_SOL: str = "gpt-6.2-sol"
    AZURE_OPENAI_MODEL_ASTRA: str = "gpt-6.2-astra"
    AZURE_OPENAI_MODEL_TERRA: str = "gpt-6-luna"
    AZURE_OPENAI_EMBEDDING_MODEL: str | None = None
    AZURE_OPENAI_EMBEDDING_BASE_URL: str = ""

    GEMINI_API_KEY: SecretStr | None = None
    GEMINI_MODEL: str = "gemini-1.5-flash"

    # Exa AI Neural Search Settings (Module 3)
    EXA_API_KEY: SecretStr | None = None

    @field_validator(
        "OPENAI_BASE_URL", "AZURE_OPENAI_BASE_URL", "AZURE_OPENAI_EMBEDDING_BASE_URL", mode="after"
    )
    @classmethod
    def normalize_openai_base_urls(cls, v: str) -> str:
        """Normalize OpenAI-compatible base URLs so trailing /responses is stripped."""
        return _normalize_openai_compatible_base_url(v)

    @field_validator("OPENAI_MODEL", mode="after")
    @classmethod
    def normalize_openai_model(cls, v: str) -> str:
        """Normalizes legacy or invalid models from environment variables to gpt-6-luna."""
        return resolve_openai_model(v)

    @model_validator(mode="after")
    def apply_active_llm_provider(self) -> "Settings":
        """Route active OpenAI-compatible credentials according to LLM_PROVIDER.

        Preserves original OpenAI credentials on OPENAI_EMBEDDING_* before switching
        OPENAI_API_KEY/OPENAI_BASE_URL to Azure so embeddings keep working even when
        text-embedding-3-small is not deployed on Azure.
        """
        explicit_emb_key = "OPENAI_EMBEDDING_API_KEY" in self.model_fields_set
        explicit_emb_base = "OPENAI_EMBEDDING_BASE_URL" in self.model_fields_set

        if self.OPENAI_EMBEDDING_API_KEY is None and self.OPENAI_API_KEY is not None:
            self.OPENAI_EMBEDDING_API_KEY = self.OPENAI_API_KEY
        if self.OPENAI_EMBEDDING_BASE_URL is None and self.OPENAI_BASE_URL:
            self.OPENAI_EMBEDDING_BASE_URL = self.OPENAI_BASE_URL

        if self.LLM_PROVIDER == "azure":
            if self.AZURE_OPENAI_API_KEY is not None:
                self.OPENAI_API_KEY = self.AZURE_OPENAI_API_KEY
            if self.AZURE_OPENAI_BASE_URL:
                self.OPENAI_BASE_URL = self.AZURE_OPENAI_BASE_URL
            if self.AZURE_OPENAI_MODEL and "OPENAI_MODEL" not in self.model_fields_set:
                self.OPENAI_MODEL = resolve_openai_model(self.AZURE_OPENAI_MODEL)
            if self.AZURE_OPENAI_EMBEDDING_MODEL:
                if not explicit_emb_key and self.AZURE_OPENAI_API_KEY is not None:
                    self.OPENAI_EMBEDDING_API_KEY = self.AZURE_OPENAI_API_KEY
                if not explicit_emb_base:
                    emb_base = self.AZURE_OPENAI_EMBEDDING_BASE_URL or self.AZURE_OPENAI_BASE_URL
                    if emb_base:
                        if "azure.com" in emb_base.lower() and not emb_base.lower().endswith(
                            "/openai/v1"
                        ):
                            emb_base = f"{emb_base}/openai/v1"
                        self.OPENAI_EMBEDDING_BASE_URL = emb_base
                self.OPENAI_EMBEDDING_MODEL = self.AZURE_OPENAI_EMBEDDING_MODEL
        return self

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT == "production"


settings = Settings()
