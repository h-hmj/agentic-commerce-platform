"""In-memory user profile repository for offline mode tests."""

from __future__ import annotations

from datetime import UTC, datetime

from agentic_commerce_platform.domain.agent_models import UserProfileOutput
from agentic_commerce_platform.domain.data_models import PersistedUserProfile
from agentic_commerce_platform.domain.enums import DataSource

__all__ = ["InMemoryUserProfileRepository"]


class InMemoryUserProfileRepository:
    """Process-local profile persistence implementing UserProfileRepository."""

    def __init__(self) -> None:
        """Create an empty profile store."""
        self._profiles: dict[str, PersistedUserProfile] = {}

    @property
    def source(self) -> DataSource:
        """Return in-memory provenance."""
        return DataSource.IN_MEMORY

    def get_profile(self, user_id: str) -> PersistedUserProfile | None:
        """Return a stored profile copy or ``None``."""
        stored = self._profiles.get(user_id)
        return (
            stored.model_copy(deep=True) if stored is not None else None
        )

    def save_profile(self, profile: UserProfileOutput) -> PersistedUserProfile:
        """Insert or update a profile snapshot."""
        stored = PersistedUserProfile(
            profile=profile.model_copy(deep=True),
            updated_at=datetime.now(UTC),
        )
        self._profiles[profile.user_id] = stored
        return stored.model_copy(deep=True)

    def invalidate(self, user_id: str) -> bool:
        """Delete a profile and report whether one existed."""
        return self._profiles.pop(user_id, None) is not None
