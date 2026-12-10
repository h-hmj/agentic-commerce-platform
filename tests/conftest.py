"""Shared pytest fixtures for phase-one tests."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from agentic_commerce_platform.api.app import create_app
from agentic_commerce_platform.settings import Settings

SETTINGS_ENVIRONMENT_KEYS = (
    "APP_NAME",
    "APP_VERSION",
    "APP_ENV",
    "DEBUG",
    "API_HOST",
    "API_PORT",
    "LOG_LEVEL",
    "LOG_FORMAT",
    "LLM_PROVIDER",
    "LLM_API_KEY",
    "LLM_BASE_URL",
    "LLM_MODEL",
    "LLM_TIMEOUT_SECONDS",
    "LLM_MAX_RETRIES",
    "LLM_BACKOFF_SECONDS",
    "LLM_MAX_BACKOFF_SECONDS",
    "LLM_RETRY_ON_RATE_LIMIT",
    "TOOL_MAX_CALLS",
    "TOOL_TIMEOUT_SECONDS",
    "TOOL_MAX_RETRIES",
    "AGENT_TIMEOUT_SECONDS",
    "WORKFLOW_TIMEOUT_SECONDS",
    "SECURITY_CHECK_ENABLED",
    "PROMPT_RISK_MODE",
    "TRACE_MAX_ITEMS",
    "EVALUATION_ENABLED",
    "EVALUATION_DATASET_PATH",
    "CORS_ORIGINS",
    "MCP_ENABLED",
    "MCP_TRANSPORT",
    "MCP_HOST",
    "MCP_PORT",
    "MCP_USER_ID",
    "HITL_ENABLED",
    "APPROVAL_TTL_SECONDS",
    "APPROVAL_STORE_TYPE",
    "APPROVAL_REVIEWER_ID",
    "EXPLANATION_ENABLED",
    "RISK_ASSESSMENT_ENABLED",
)


@pytest.fixture
def clean_settings_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove ambient configuration so settings tests are deterministic."""
    for key in SETTINGS_ENVIRONMENT_KEYS:
        monkeypatch.delenv(key, raising=False)


@pytest.fixture
def test_settings() -> Settings:
    """Return explicit test settings that require no external services."""
    return Settings(
        _env_file=None,
        app_name="agentic-commerce-platform",
        app_version="0.1.0",
        app_env="test",
        debug=False,
        api_host="127.0.0.1",
        api_port=8000,
        log_level="WARNING",
        log_format="console",
        llm_provider="mock",
        llm_api_key="",
        llm_base_url=None,
        llm_model="mock-llm-v1",
        # Keep phase-one..five regression suites on the original graph. Phase-six
        # HITL tests opt in explicitly and exercise the real interrupt path.
        hitl_enabled=False,
    )


@pytest.fixture
def app(test_settings: Settings) -> FastAPI:
    """Build an isolated application with explicit test configuration."""
    return create_app(test_settings)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    """Return a synchronous HTTP client for API integration tests."""
    with TestClient(app) as test_client:
        yield test_client
