"""Tool adapter for persisted/profile-service user facts."""

from __future__ import annotations

from agentic_commerce_platform.domain.ports import ProfileQueryPort, UserRepository
from agentic_commerce_platform.tools.models import (
    BaseTool,
    GetUserProfileInput,
    GetUserProfileOutput,
    ToolDefinition,
)

__all__ = ["UserProfileQueryTool"]


class UserProfileQueryTool(BaseTool):
    """Read a real profile without allowing the LLM to invent user facts."""

    definition = ToolDefinition(
        name="get_user_profile",
        description=(
            "Read a user's profile from the existing profile service, memory, "
            "or persistence. Unknown users return found=false."
        ),
        input_model=GetUserProfileInput,
        output_model=GetUserProfileOutput,
        allowed_agents=frozenset({"recommendation_agent", "mcp_client"}),
        required_capabilities=frozenset({"profile:read"}),
        read_only=True,
        data_scope="current_user",
        max_calls=1,
        timeout_seconds=5.0,
        max_retries=0,
    )

    def __init__(
        self,
        profile_service: ProfileQueryPort,
        *,
        user_repository: UserRepository | None = None,
    ) -> None:
        """Inject the profile query port and optional identity repository."""
        self._profile_service = profile_service
        self._user_repository = user_repository

    async def run(self, payload: GetUserProfileInput) -> GetUserProfileOutput:
        """Return explicit not-found instead of fabricating a default profile."""
        known = (
            self._user_repository.exists(payload.user_id)
            if self._user_repository is not None
            else False
        )
        if not known and not await self._profile_service.has_known_user_data(
            payload.user_id
        ):
            return GetUserProfileOutput(
                user_id=payload.user_id,
                found=False,
                warnings=["user_not_found"],
            )

        profile = await self._profile_service.get_or_build_profile(payload.user_id)
        return GetUserProfileOutput(
            user_id=payload.user_id,
            found=True,
            profile=profile,
            source=profile.data_source.value,
            warnings=profile.warnings,
        )
