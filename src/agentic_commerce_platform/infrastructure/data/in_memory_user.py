"""In-memory user identity adapter for offline mode."""

from __future__ import annotations

from collections.abc import Iterable

from agentic_commerce_platform.domain.enums import DataSource

__all__ = ["InMemoryUserRepository"]


class InMemoryUserRepository:
    """Minimal process-local identity set for demo and tool tests."""

    def __init__(self, user_ids: Iterable[str] | None = None) -> None:
        """Initialize known user IDs."""
        self._users = {user_id.strip() for user_id in (user_ids or ()) if user_id.strip()}

    @property
    def source(self) -> DataSource:
        """Return demo/in-memory provenance."""
        return DataSource.IN_MEMORY_DEMO

    def ensure_user(self, user_id: str) -> None:
        """Add a user ID after validating it."""
        normalized = user_id.strip()
        if not normalized:
            raise ValueError("user_id must not be blank")
        self._users.add(normalized)

    def exists(self, user_id: str) -> bool:
        """Return whether the user is known."""
        return user_id in self._users
