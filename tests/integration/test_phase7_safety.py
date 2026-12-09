"""Phase-seven static delivery safety checks."""

from __future__ import annotations

import re
from pathlib import Path

_ROOT = Path(".")

_SECRET_PATTERNS = (
    re.compile(r"sk-[A-Za-z0-9]{16,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9._-]{20,}"),
)


def test_env_example_has_empty_key() -> None:
    """The distributed environment template must not contain a real key."""
    body = (_ROOT / ".env.example").read_text(encoding="utf-8")
    assert "LLM_API_KEY=" in body
    assert not any(pattern.search(body) for pattern in _SECRET_PATTERNS)


def test_dockerfile_has_no_secret() -> None:
    """The image definition must not bake in credentials."""
    body = (_ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "LLM_API_KEY=" not in body
    assert "HEALTHCHECK" in body
    assert "EXPOSE 8000 8020" in body
    assert "MCP_ENABLED=false" in body
    assert "COPY .env.example" in body
    dockerignore = (_ROOT / ".dockerignore").read_text(encoding="utf-8")
    assert "!.env.example" in dockerignore


def test_gitignore_excludes_local_state() -> None:
    """Virtualenv, environment, wheelhouse, and local DB are not deliverables."""
    body = (_ROOT / ".gitignore").read_text(encoding="utf-8")
    for required in (".venv/", ".env", "wheelhouse/", "*.db"):
        assert required in body


def test_docs_do_not_contain_machine_specific_absolute_paths() -> None:
    """Project documentation must be portable across machines."""
    paths = [_ROOT / "README.md", *_ROOT.glob("docs/*.md")]
    for path in paths:
        body = path.read_text(encoding="utf-8")
        assert "E:\\Documents" not in body
        assert "C:\\Users" not in body
