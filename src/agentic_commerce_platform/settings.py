"""Environment-driven application configuration."""

from __future__ import annotations

from enum import StrEnum
from functools import lru_cache
from typing import Literal

from pydantic import Field, HttpUrl, SecretStr, ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from agentic_commerce_platform.domain.errors import ConfigurationError

__all__ = [
    "AppEnvironment",
    "LogFormat",
    "LogLevel",
    "Settings",
    "get_settings",
]


class AppEnvironment(StrEnum):
    """Supported runtime environments."""

    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


class LogLevel(StrEnum):
    """Standard library logging levels exposed through configuration."""

    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


class LogFormat(StrEnum):
    """Supported observability output formats."""

    CONSOLE = "console"
    JSON = "json"


class Settings(BaseSettings):
    """Typed application settings loaded from environment variables and `.env`.

    Configuration is validated at process startup. Secrets use :class:`SecretStr`
    so accidental string formatting or logging of a settings object does not
    reveal the API key.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        validate_default=True,
        str_strip_whitespace=True,
    )

    app_name: str = Field(
        default="agentic-commerce-platform",
        min_length=1,
        max_length=100,
        description="Human-readable application name.",
    )
    app_version: str = Field(
        default="0.1.0",
        min_length=1,
        max_length=32,
        description="Application version exposed by the health endpoint.",
    )
    app_env: AppEnvironment = Field(
        default=AppEnvironment.DEVELOPMENT,
        description="Runtime environment: development, test, or production.",
    )
    debug: bool = Field(
        default=False,
        description="Enable development-only debug behavior.",
    )
    api_host: str = Field(
        default="127.0.0.1",
        min_length=1,
        max_length=255,
        description="Host used by the Uvicorn command.",
    )
    api_port: int = Field(
        default=8000,
        ge=1,
        le=65535,
        description="Port used by the Uvicorn command.",
    )
    log_level: LogLevel = Field(
        default=LogLevel.INFO,
        description="Minimum log level.",
    )
    log_format: LogFormat = Field(
        default=LogFormat.CONSOLE,
        description="Console text or JSON log rendering.",
    )
    llm_provider: str = Field(
        default="mock",
        min_length=1,
        max_length=32,
        description="LLM provider identifier. Phase two supports only mock.",
    )
    llm_api_key: SecretStr = Field(
        default_factory=lambda: SecretStr(""),
        description="Optional LLM API key. Empty by default and never logged.",
    )
    llm_base_url: HttpUrl | None = Field(
        default=None,
        description="Optional provider base URL. Empty in phase two.",
    )
    llm_model: str = Field(
        default="mock-llm-v1",
        min_length=1,
        max_length=100,
        description="Provider model identifier. Set explicitly for real providers.",
    )
    llm_timeout_seconds: float = Field(
        default=20.0,
        gt=0,
        le=120.0,
        description="Timeout for a single real LLM request.",
    )
    llm_max_retries: int = Field(
        default=1,
        ge=0,
        le=5,
        description="Retries for retryable real LLM failures.",
    )
    llm_backoff_seconds: float = Field(
        default=0.2,
        ge=0.0,
        le=10.0,
        description="Initial exponential backoff for LLM retries.",
    )
    llm_max_backoff_seconds: float = Field(
        default=2.0,
        ge=0.0,
        le=60.0,
        description="Maximum backoff between LLM attempts.",
    )
    llm_retry_on_rate_limit: bool = Field(
        default=True,
        description="Allow bounded retries for HTTP 429.",
    )

    # Phase-five reliability, security, trace, and evaluation configuration.
    tool_max_calls: int = Field(
        default=2,
        ge=1,
        le=10,
        description="Maximum logical tool calls per agent run.",
    )
    tool_timeout_seconds: float = Field(
        default=5.0,
        gt=0,
        le=60.0,
        description="Global cap for a single tool attempt.",
    )
    tool_max_retries: int = Field(
        default=1,
        ge=0,
        le=3,
        description="Retries for read-only tools; side-effecting tools never retry.",
    )
    agent_timeout_seconds: float = Field(
        default=10.0,
        gt=0,
        le=120.0,
        description="Default timeout for one agent execution.",
    )
    workflow_timeout_seconds: float = Field(
        default=30.0,
        gt=0,
        le=300.0,
        description="Overall LangGraph workflow timeout.",
    )
    security_check_enabled: bool = Field(
        default=True,
        description="Enable baseline prompt-risk checks.",
    )
    prompt_risk_mode: Literal["block", "warn"] = Field(
        default="block",
        description="High-risk text always blocks tool calls; low-risk mode controls visibility.",
    )
    trace_max_items: int = Field(
        default=500,
        ge=10,
        le=10000,
        description="Maximum in-memory execution traces.",
    )
    evaluation_enabled: bool = Field(
        default=True,
        description="Expose that the offline evaluation module is available.",
    )
    evaluation_dataset_path: str = Field(
        default="tests/fixtures/evaluation_cases.json",
        min_length=1,
        max_length=500,
        description="Default offline evaluation dataset path.",
    )

    # Phase-six MCP, HITL, explanation, and risk configuration.
    mcp_enabled: bool = Field(
        default=False,
        description="Expose the optional MCP server. Disabled by default.",
    )
    mcp_transport: Literal["stdio", "streamable-http"] = Field(
        default="stdio",
        description="MCP transport for the standalone MCP server.",
    )
    mcp_host: str = Field(
        default="127.0.0.1",
        min_length=1,
        max_length=128,
        description="Bind host for MCP streamable HTTP.",
    )
    mcp_port: int = Field(
        default=8020,
        ge=1,
        le=65535,
        description="Bind port for MCP streamable HTTP.",
    )
    mcp_user_id: str = Field(
        default="u-demo-001",
        min_length=1,
        max_length=128,
        description="Current demo user scope for MCP profile tools.",
    )
    hitl_enabled: bool = Field(
        default=True,
        description="Enable the minimal human-in-the-loop approval gate.",
    )
    approval_ttl_seconds: int = Field(
        default=1800,
        ge=30,
        le=86400,
        description="Approval request time-to-live in seconds.",
    )
    approval_store_type: Literal["in_memory"] = Field(
        default="in_memory",
        description="Approval storage. Phase six uses an in-memory demo store.",
    )
    approval_reviewer_id: str = Field(
        default="demo-reviewer",
        min_length=1,
        max_length=128,
        description="Demo reviewer identity allowed to decide approvals.",
    )
    explanation_enabled: bool = Field(
        default=True,
        description="Attach rule-grounded recommendation explanations.",
    )
    risk_assessment_enabled: bool = Field(
        default=True,
        description="Attach structured risk assessment to workflow results.",
    )

    cors_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173",
        min_length=1,
        max_length=1000,
        description="Comma-separated frontend origins allowed by CORS; wildcards are rejected.",
    )

    # Phase-four persistence, memory, and retrieval configuration.
    database_url: str = Field(
        default="sqlite:///./data/agentic_commerce.db",
        min_length=1,
        max_length=500,
        description="SQLAlchemy database URL. SQLite is the local default.",
    )
    database_echo: bool = Field(
        default=False,
        description="Echo SQL statements for local debugging.",
    )
    redis_url: SecretStr = Field(
        default_factory=lambda: SecretStr("redis://localhost:6379/0"),
        description="Redis URL, protected because it may contain credentials.",
    )
    redis_enabled: bool = Field(
        default=False,
        description="Enable Redis memory; false uses InMemoryMemoryStore.",
    )
    redis_key_prefix: str = Field(
        default="agentic-commerce",
        min_length=1,
        max_length=80,
        description="Prefix applied to every Redis key.",
    )
    vector_store_type: Literal["local", "qdrant"] = Field(
        default="local",
        description="Vector store implementation: local SQLite/in-memory or Qdrant.",
    )
    qdrant_url: str = Field(
        default="http://127.0.0.1:6333",
        min_length=1,
        max_length=500,
        description="Qdrant HTTP endpoint used when vector_store_type=qdrant.",
    )
    qdrant_api_key: SecretStr = Field(
        default_factory=lambda: SecretStr(""),
        description="Optional Qdrant API key; empty for local development.",
    )
    qdrant_timeout_seconds: float = Field(
        default=10.0,
        gt=0,
        le=120.0,
        description="Qdrant client timeout in seconds.",
    )
    vector_collection_name: str = Field(
        default="products",
        min_length=1,
        max_length=80,
        description="Embedding collection name.",
    )
    embedding_provider: Literal["deterministic", "mock"] = Field(
        default="deterministic",
        description="Embedding provider. Phase four runs fully offline.",
    )
    embedding_model: str = Field(
        default="deterministic-hash-v1",
        min_length=1,
        max_length=100,
        description="Stable embedding model identifier.",
    )
    embedding_dimensions: int = Field(
        default=64,
        ge=8,
        le=1024,
        description="Dimensions for the deterministic embedding provider.",
    )
    retrieval_top_k: int = Field(
        default=8,
        ge=1,
        le=50,
        description="Maximum semantic candidates before filtering.",
    )
    retrieval_score_threshold: float = Field(
        default=0.05,
        ge=0.0,
        le=1.0,
        description="Minimum cosine similarity for vector candidates.",
    )
    use_real_adapters: bool = Field(
        default=False,
        description="Use SQLite/Redis/vector adapters instead of in-memory adapters.",
    )
    seed_demo_data: bool = Field(
        default=True,
        description="Seed clearly marked demonstration data into a new SQLite database.",
    )
    profile_cache_ttl_seconds: int = Field(
        default=300,
        ge=1,
        le=86400,
        description="TTL for cached profiles.",
    )
    session_context_ttl_seconds: int = Field(
        default=1800,
        ge=1,
        le=86400,
        description="TTL for short-term session context.",
    )

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: str) -> str:
        """Reject unsupported or empty database URLs early."""
        normalized = value.strip()
        if not normalized:
            raise ValueError("database_url must not be blank")
        if not normalized.startswith(("sqlite:", "postgresql:", "mysql:")):
            raise ValueError(
                "database_url must start with sqlite:, postgresql:, or mysql:"
            )
        return normalized

    @field_validator("app_name", "app_version", "api_host", "llm_model", mode="before")
    @classmethod
    def validate_non_blank_text(cls, value: object) -> object:
        """Reject blank string settings before type validation."""
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                raise ValueError("value must not be blank")
            return stripped
        return value

    @field_validator("app_env", mode="before")
    @classmethod
    def normalize_environment(cls, value: object) -> object:
        """Accept environment names in any case."""
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("log_level", mode="before")
    @classmethod
    def normalize_log_level(cls, value: object) -> object:
        """Accept log levels in any case."""
        if isinstance(value, str):
            return value.strip().upper()
        return value

    @field_validator("log_format", mode="before")
    @classmethod
    def normalize_log_format(cls, value: object) -> object:
        """Accept log formats in any case."""
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("cors_origins")
    @classmethod
    def validate_cors_origins(cls, value: str) -> str:
        """Normalize an explicit origin allowlist and reject wildcards."""
        origins = [item.strip().rstrip("/") for item in value.split(",") if item.strip()]
        if not origins:
            raise ValueError("cors_origins must contain at least one origin")
        if any("*" in origin for origin in origins):
            raise ValueError("cors_origins must not contain wildcards")
        return ",".join(dict.fromkeys(origins))

    @field_validator("llm_provider")
    @classmethod
    def validate_llm_provider(cls, value: str) -> str:
        """Allow the offline mock and the OpenAI-compatible adapter."""
        normalized = value.strip().lower()
        if normalized not in {"mock", "openai_compatible"}:
            raise ValueError(
                "llm_provider must be 'mock' or 'openai_compatible'; "
                f"got {normalized!r}"
            )
        return normalized

    @field_validator("llm_base_url", mode="before")
    @classmethod
    def normalize_base_url(cls, value: object) -> object:
        """Treat an empty environment variable as an unset URL."""
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        """Return the validated CORS origins for middleware wiring."""
        return [item for item in self.cors_origins.split(",") if item]

    @model_validator(mode="after")
    def validate_environment_consistency(self) -> Settings:
        """Prevent debug mode from being enabled in production."""
        if self.app_env is AppEnvironment.PRODUCTION and self.debug:
            raise ValueError("debug must be false when app_env is production")
        if self.llm_max_backoff_seconds < self.llm_backoff_seconds:
            raise ValueError(
                "llm_max_backoff_seconds must be greater than or equal to "
                "llm_backoff_seconds"
            )
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load and cache process-wide settings.

    Raises:
        ConfigurationError: If environment configuration fails validation.
    """
    try:
        return Settings()
    except ValidationError as exc:
        raise ConfigurationError(
            "Application configuration is invalid. Check the environment variables."
        ) from exc
