"""Tests for environment and `.env` settings loading and validation."""

from __future__ import annotations

import secrets
from pathlib import Path

import pytest
from pydantic import ValidationError

from agentic_commerce_platform.settings import (
    AppEnvironment,
    LogFormat,
    LogLevel,
    Settings,
)


def test_development_defaults_require_no_external_configuration(
    clean_settings_environment: None,
) -> None:
    """Defaults are usable offline and contain no secret material."""
    settings = Settings(_env_file=None)

    assert settings.app_name == "agentic-commerce-platform"
    assert settings.app_version == "0.1.0"
    assert settings.app_env is AppEnvironment.DEVELOPMENT
    assert settings.debug is False
    assert settings.api_host == "127.0.0.1"
    assert settings.api_port == 8000
    assert settings.log_level is LogLevel.INFO
    assert settings.log_format is LogFormat.CONSOLE
    assert settings.llm_provider == "mock"
    assert settings.llm_api_key.get_secret_value() == ""
    assert settings.llm_base_url is None
    assert settings.llm_model == "mock-llm-v1"
    assert settings.llm_timeout_seconds == 20.0
    assert settings.llm_max_retries == 1
    assert settings.llm_backoff_seconds == 0.2
    assert settings.llm_max_backoff_seconds == 2.0
    assert settings.llm_retry_on_rate_limit is True
    assert settings.tool_max_calls == 2
    assert settings.tool_timeout_seconds == 5.0
    assert settings.tool_max_retries == 1
    assert settings.agent_timeout_seconds == 10.0
    assert settings.workflow_timeout_seconds == 30.0
    assert settings.security_check_enabled is True
    assert settings.prompt_risk_mode == "block"
    assert settings.trace_max_items == 500
    assert settings.evaluation_enabled is True
    assert settings.evaluation_dataset_path == "tests/fixtures/evaluation_cases.json"
    assert settings.cors_origins == "http://localhost:5173,http://127.0.0.1:5173"
    assert settings.mcp_enabled is False
    assert settings.mcp_transport == "stdio"
    assert settings.mcp_host == "127.0.0.1"
    assert settings.mcp_port == 8020
    assert settings.mcp_user_id == "u-demo-001"
    assert settings.hitl_enabled is True
    assert settings.approval_ttl_seconds == 1800
    assert settings.approval_store_type == "in_memory"
    assert settings.approval_reviewer_id == "demo-reviewer"
    assert settings.explanation_enabled is True
    assert settings.risk_assessment_enabled is True
    assert settings.database_url == "sqlite:///./data/agentic_commerce.db"
    assert settings.use_real_adapters is False
    assert settings.seed_demo_data is True
    assert settings.redis_enabled is False
    assert settings.redis_key_prefix == "agentic-commerce"
    assert settings.redis_url.get_secret_value() == "redis://localhost:6379/0"
    assert "redis://localhost" not in repr(settings)
    assert settings.embedding_provider == "deterministic"
    assert settings.embedding_model == "deterministic-hash-v1"
    assert settings.embedding_dimensions == 64
    assert settings.vector_store_type == "local"
    assert settings.qdrant_url == "http://127.0.0.1:6333"
    assert settings.qdrant_api_key.get_secret_value() == ""
    assert settings.qdrant_timeout_seconds == 10.0
    assert settings.retrieval_top_k == 8
    assert settings.retrieval_score_threshold == 0.05


def test_environment_variables_are_loaded_and_secret_is_masked(
    clean_settings_environment: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Environment variables populate settings and SecretStr masks the key."""
    monkeypatch.setenv("APP_NAME", "test-ecommerce")
    monkeypatch.setenv("APP_VERSION", "9.9.9")
    monkeypatch.setenv("APP_ENV", "TEST")
    monkeypatch.setenv("DEBUG", "true")
    monkeypatch.setenv("API_HOST", "0.0.0.0")
    monkeypatch.setenv("API_PORT", "9100")
    monkeypatch.setenv("LOG_LEVEL", "debug")
    monkeypatch.setenv("LOG_FORMAT", "JSON")
    monkeypatch.setenv("LLM_PROVIDER", "MOCK")
    test_secret = secrets.token_urlsafe(24)
    monkeypatch.setenv("LLM_API_KEY", test_secret)
    monkeypatch.setenv("LLM_BASE_URL", "https://example.test/v1")
    monkeypatch.setenv("LLM_MODEL", "custom-mock")

    settings = Settings(_env_file=None)

    assert settings.app_name == "test-ecommerce"
    assert settings.app_version == "9.9.9"
    assert settings.app_env is AppEnvironment.TEST
    assert settings.debug is True
    assert settings.api_host == "0.0.0.0"
    assert settings.api_port == 9100
    assert settings.log_level is LogLevel.DEBUG
    assert settings.log_format is LogFormat.JSON
    assert settings.llm_provider == "mock"
    assert settings.llm_api_key.get_secret_value() == test_secret
    assert str(settings.llm_base_url).rstrip("/") == "https://example.test/v1"
    assert settings.llm_model == "custom-mock"
    assert test_secret not in repr(settings)
    assert test_secret not in str(settings)


def test_dotenv_file_is_supported(
    clean_settings_environment: None,
    tmp_path: Path,
) -> None:
    """Explicit `.env` files are read without requiring a real API key."""
    env_file = tmp_path / ".env"
    env_file.write_text(
        "APP_NAME=dotenv-app\n"
        "APP_ENV=test\n"
        "LLM_PROVIDER=mock\n"
        "LLM_MODEL=dotenv-mock\n"
        "LLM_API_KEY=\n",
        encoding="utf-8",
    )

    settings = Settings(_env_file=env_file)

    assert settings.app_name == "dotenv-app"
    assert settings.app_env is AppEnvironment.TEST
    assert settings.llm_provider == "mock"
    assert settings.llm_model == "dotenv-mock"
    assert settings.llm_api_key.get_secret_value() == ""
    assert settings.llm_timeout_seconds == 20.0

    compatible = Settings(
        _env_file=None,
        llm_provider="openai_compatible",
        llm_base_url="https://example.test/v1",
        llm_model="real-model",
        llm_api_key=secrets.token_urlsafe(24),
    )
    assert compatible.llm_provider == "openai_compatible"


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"app_env": "staging"}, "app_env"),
        ({"api_port": 0}, "api_port"),
        ({"api_port": 70000}, "api_port"),
        ({"llm_provider": "openai"}, "llm_provider"),
        ({"llm_timeout_seconds": 0}, "llm_timeout_seconds"),
        ({"app_env": "production", "debug": True}, "debug"),
        ({"log_level": "verbose"}, "log_level"),
        ({"log_format": "xml"}, "log_format"),
        ({"database_url": ""}, "database_url"),
        ({"database_url": "mongodb://localhost/db"}, "database_url"),
        ({"embedding_provider": "openai"}, "embedding_provider"),
        ({"embedding_dimensions": 1}, "embedding_dimensions"),
        ({"retrieval_top_k": 0}, "retrieval_top_k"),
        ({"retrieval_score_threshold": 1.1}, "retrieval_score_threshold"),
        ({"vector_store_type": "remote"}, "vector_store_type"),
        ({"tool_max_calls": 0}, "tool_max_calls"),
        ({"tool_timeout_seconds": 0}, "tool_timeout_seconds"),
        ({"agent_timeout_seconds": 0}, "agent_timeout_seconds"),
        ({"workflow_timeout_seconds": 0}, "workflow_timeout_seconds"),
        ({"prompt_risk_mode": "allow"}, "prompt_risk_mode"),
        ({"llm_max_retries": 9}, "llm_max_retries"),
        ({"llm_backoff_seconds": 3, "llm_max_backoff_seconds": 1}, "llm_max_backoff_seconds"),
        ({"trace_max_items": 1}, "trace_max_items"),
        ({"mcp_port": 0}, "mcp_port"),
        ({"mcp_transport": "websocket"}, "mcp_transport"),
        ({"approval_ttl_seconds": 1}, "approval_ttl_seconds"),
        ({"approval_store_type": "redis"}, "approval_store_type"),
        ({"cors_origins": "*"}, "cors_origins"),
        ({"cors_origins": " , "}, "cors_origins"),
    ],
)
def test_invalid_settings_are_rejected(
    clean_settings_environment: None,
    overrides: dict[str, object],
    message: str,
) -> None:
    """Important configuration values fail fast at startup."""
    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None, **overrides)

    assert message in str(exc_info.value)
