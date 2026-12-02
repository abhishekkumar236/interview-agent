from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from ai_agent.core.errors import AppError
from ai_agent.modules.profiles.models import Profile
from ai_agent.modules.profiles.repository import ProfileRepository
from ai_agent.modules.profiles.schemas import ProfileRequest


class ProfileNotFoundError(AppError):
    status = 404
    code = "profile_not_found"
    title = "You have not created a profile yet."


class ProfileService:
    def __init__(self, session: AsyncSession, profiles: ProfileRepository) -> None:
        self._session = session
        self._profiles = profiles

    async def find(self, user_id: UUID) -> Profile | None:
        """For other modules: the profile, or None if the user hasn't made one."""
        return await self._profiles.get(user_id)

    async def get(self, user_id: UUID) -> Profile:
        profile = await self._profiles.get(user_id)
        if profile is None:
            raise ProfileNotFoundError("no profile row")
        return profile

    async def save(self, user_id: UUID, data: ProfileRequest) -> Profile:
        profile = await self._profiles.upsert(user_id, data)
        await self._session.commit()
        return profile
