"""Static contracts for the full demonstration Compose stack."""

from __future__ import annotations

from pathlib import Path


def test_full_compose_defines_demo_stack() -> None:
    """Compose has API/frontend/Qdrant/Redis with health-based dependencies."""
    compose = Path("docker-compose.yml").read_text(encoding="utf-8")

    for service in ("api:", "frontend:", "qdrant:", "redis:"):
        assert service in compose
    for expected in (
        "VECTOR_STORE_TYPE: qdrant",
        "QDRANT_URL: http://qdrant:6333",
        "REDIS_ENABLED: \"true\"",
        "REDIS_URL: redis://redis:6379/0",
        "USE_REAL_ADAPTERS: \"true\"",
        "DATABASE_URL: sqlite:////data/agentic_commerce.db",
        "depends_on:",
        "condition: service_healthy",
        "healthcheck:",
        "QDRANT_HTTP_PORT",
        "FRONTEND_PORT",
    ):
        assert expected in compose
    assert '- "6333:6333"' not in compose
    assert '- "5173:80"' not in compose


def test_api_image_installs_qdrant_adapter() -> None:
    """The full stack uses Qdrant, so the API image must include its client."""
    dockerfile = Path("Dockerfile").read_text(encoding="utf-8")
    assert 'pip install --no-cache-dir ".[qdrant]"' in dockerfile


def test_frontend_image_builds_spa_and_proxies_api() -> None:
    """The frontend image is a multi-stage build behind Nginx."""
    dockerfile = Path("frontend/Dockerfile").read_text(encoding="utf-8")
    nginx = Path("frontend/nginx.conf").read_text(encoding="utf-8")

    assert "FROM node:22-alpine AS build" in dockerfile
    assert "RUN npm ci" in dockerfile
    assert "RUN npm run build" in dockerfile
    assert "FROM nginx:" in dockerfile
    assert "proxy_pass http://api:8000" in nginx
    assert "try_files $uri $uri/ /index.html" in nginx
    assert (Path("frontend/.dockerignore")).exists()
